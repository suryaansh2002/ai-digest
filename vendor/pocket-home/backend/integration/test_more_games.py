"""Tic-tac-toe and word guess through the real API, including the guarantees that matter most."""

import pytest

from .game_visibility import assert_answer_hidden
from .test_concurrency import room_lock

pytestmark = pytest.mark.integration


def start(home, actor, key):
    response = home.rpc(actor, "start_game", {"p_room": home.room["id"], "p_game": key})
    assert response.status_code == 200, response.text
    return response.json()


def move(home, actor, session_id, cell):
    return home.rpc(actor, "ttt_move", {"p_session": session_id, "p_cell": cell})


def coins(home) -> int:
    return home.current_room()["coins"]


# ---- tic-tac-toe


def test_a_whole_game_is_played_validated_and_paid_through_the_api(home):
    before = coins(home)
    session = start(home, home.owner, "tictactoe")
    assert session["turn_user"] == home.owner.id  # the starter moves first

    assert (
        move(home, home.partner, session["id"], 4).json()["message"] == "not your turn"
    )
    assert move(home, home.owner, session["id"], 9).json()["message"] == "invalid cell"
    assert move(home, home.owner, session["id"], 4).status_code == 200
    assert move(home, home.partner, session["id"], 4).json()["message"] == "cell taken"
    # X: 4, 0, 8 (the diagonal) while O plays 1 and 2.
    for actor, cell in [
        (home.partner, 1),
        (home.owner, 0),
        (home.partner, 2),
        (home.owner, 8),
    ]:
        assert move(home, actor, session["id"], cell).status_code == 200
    final = home.stack.request(
        "GET", f"/rest/v1/game_sessions?id=eq.{session['id']}", actor=home.partner
    ).json()[0]
    assert (
        final["status"] == "finished"
        and final["winner"] == home.owner.id
        and final["turn_user"] is None
    )
    assert final["state"]["line"] == [0, 4, 8]
    assert coins(home) == before + 10  # both players, flat
    assert (
        move(home, home.owner, session["id"], 3).json()["message"]
        == "this round is over"
    )


def test_an_outsider_cannot_play_and_clients_cannot_write_the_board(home):
    session = start(home, home.owner, "tictactoe")
    assert move(home, home.outsider, session["id"], 0).status_code == 400
    direct = home.stack.request(
        "PATCH",
        f"/rest/v1/game_sessions?id=eq.{session['id']}",
        actor=home.owner,
        json={"state": {"cells": ["X"] * 9}, "winner": home.owner.id},
    )
    assert direct.status_code in (401, 403), direct.text


def test_two_moves_sent_at_once_by_the_same_player_play_only_one(home):
    session = start(home, home.owner, "tictactoe")
    results = room_lock(
        home,
        [
            lambda: move(home, home.owner, session["id"], 0),
            lambda: move(home, home.owner, session["id"], 1),
        ],
    )
    assert sorted(r.status_code for r in results) == [200, 400]
    assert (
        next(r for r in results if r.status_code == 400).json()["message"]
        == "not your turn"
    )
    cells = home.stack.sql(
        "select state->'cells' from public.game_sessions where id=%s", (session["id"],)
    )[0][0]
    assert sum(1 for c in cells if c) == 1


def test_a_move_in_a_round_of_another_game_is_refused(home):
    other = start(home, home.owner, "memory_match")
    assert (
        move(home, home.owner, other["id"], 0).json()["message"]
        == "not a tic-tac-toe round"
    )


# ---- word guess


def guess(home, actor, session_id, word):
    return home.rpc(actor, "word_guess", {"p_session": session_id, "p_guess": word})


def answer_of(home, session_id) -> str:
    seed = home.stack.sql(
        "select seed from public.game_sessions where id=%s", (session_id,)
    )[0][0]
    return home.stack.sql("select public.word_answer_for(%s)", (seed,))[0][0]


def wrong_words(home, answer, n):
    rows = home.stack.sql(
        "select word from public.word_answers where word <> %s order by id limit %s",
        (answer, n),
    )
    return [r[0] for r in rows]


def test_a_round_is_scored_on_the_server_and_the_answer_stays_secret(home):
    before = coins(home)
    session = start(home, home.owner, "word_guess")
    # Regress the answer/schema-name collision deterministically rather than
    # waiting for the random seed to choose the word `state` again.
    home.stack.sql(
        "update public.game_sessions set seed=(select count(*) from public.word_answers "
        "where id < (select id from public.word_answers where word='state')) where id=%s",
        (session["id"],),
    )
    answer = answer_of(home, session["id"])
    assert answer == "state"
    wrong = wrong_words(home, answer, 7)

    # Nothing a signed-in client can read gives the word away.
    visible = home.stack.request(
        "GET", f"/rest/v1/game_sessions?id=eq.{session['id']}", actor=home.partner
    )
    assert visible.status_code == 200, visible.text
    rows = visible.json()
    assert len(rows) == 1 and rows[0]["state"] == {}
    assert_answer_hidden(rows, answer)
    for path in ("/rest/v1/word_answers", "/rest/v1/word_guesses"):
        denied = home.stack.request("GET", path, actor=home.owner)
        assert denied.status_code in (401, 403), (path, denied.text)
    for name, body in (
        ("word_answer_for", {"p_seed": 1}),
        ("word_pattern", {"p_answer": "crane", "p_guess": "slate"}),
    ):
        assert home.rpc(home.owner, name, body).status_code in (401, 403, 404), name

    first = guess(home, home.owner, session["id"], wrong[0])
    assert first.json()["answer"] is None and first.json()["over"] is False
    # The partner sees none of the owner's guesses, only their own progress.
    assert (
        home.rpc(home.partner, "word_state", {"p_session": session["id"]}).json()[
            "guesses"
        ]
        == []
    )
    assert (
        guess(home, home.owner, session["id"], "abc").json()["message"]
        == "invalid guess"
    )

    solved = guess(home, home.owner, session["id"], answer).json()
    assert (
        solved["solved"]
        and solved["score"] == 2
        and solved["answer"] == answer
        and solved["awarded"] == 5
    )
    assert solved["round_finished"] is False
    assert (
        guess(home, home.owner, session["id"], wrong[1]).json()["message"]
        == "already finished"
    )

    # The partner misses six times, so the owner wins on fewer guesses; both are paid the flat amount.
    results = [guess(home, home.partner, session["id"], w).json() for w in wrong[1:7]]
    assert (
        results[-1]["over"] and not results[-1]["solved"] and results[-1]["score"] == 7
    )
    assert (
        results[-1]["answer"] == answer
        and results[-1]["round_finished"]
        and results[-1]["winner"] == home.owner.id
    )
    assert coins(home) == before + 10
    done = home.stack.request(
        "GET", f"/rest/v1/game_sessions?id=eq.{session['id']}", actor=home.owner
    ).json()[0]
    assert done["status"] == "finished" and done["winner"] == home.owner.id


def test_an_outsider_cannot_guess_or_read_a_round(home):
    session = start(home, home.owner, "word_guess")
    assert guess(home, home.outsider, session["id"], "about").status_code == 400
    assert (
        home.rpc(home.outsider, "word_state", {"p_session": session["id"]}).status_code
        == 400
    )


def test_both_players_get_the_same_word_for_the_round(home):
    session = start(home, home.owner, "word_guess")
    same = start(home, home.partner, "word_guess")
    assert same["id"] == session["id"] and same["seed"] == session["seed"]
    answer = answer_of(home, session["id"])
    assert guess(home, home.owner, session["id"], answer).json()["solved"]
    assert guess(home, home.partner, session["id"], answer).json()["solved"]
    done = home.stack.request(
        "GET", f"/rest/v1/game_sessions?id=eq.{session['id']}", actor=home.owner
    ).json()[0]
    assert (
        done["status"] == "finished" and done["winner"] is None
    )  # both solved on the first guess: a tie
