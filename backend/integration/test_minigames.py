"""The mini-game framework through the real API, including requests that overlap on the room lock."""

from uuid import uuid4

import pytest

from .test_concurrency import room_lock

pytestmark = pytest.mark.integration


@pytest.fixture
def new_game(home):
    def create(*, kind="score", higher_is_better=True) -> str:
        key = f"itest_{uuid4().hex[:12]}"
        home.stack.sql(
            "insert into public.games (key, name, kind, higher_is_better) values (%s, %s, %s, %s)",
            (key, "Integration game", kind, higher_is_better),
        )
        return key

    return create


def start(home, actor, key):
    return home.rpc(actor, "start_game", {"p_room": home.room["id"], "p_game": key})


def submit(home, actor, session_id, score):
    return home.rpc(actor, "submit_score", {"p_session": session_id, "p_score": score})


def coins(home) -> int:
    return home.current_room()["coins"]


def test_a_round_is_played_scored_and_paid_through_the_api(home, new_game):
    key = new_game()
    before = coins(home)
    first = start(home, home.owner, key)
    assert first.status_code == 200
    session = first.json()
    assert (
        start(home, home.partner, key).json()["id"] == session["id"]
    )  # one shared round
    assert session["seed"] > 0 and session["status"] == "active"

    mine = submit(home, home.owner, session["id"], 12)
    assert mine.status_code == 200
    assert mine.json()["awarded"] == 5 and mine.json()["finished"] is False
    repeat = submit(home, home.owner, session["id"], 99)
    assert (
        repeat.status_code == 400
        and repeat.json()["message"] == "already played this round"
    )

    theirs = submit(home, home.partner, session["id"], 20).json()
    assert theirs["finished"] is True and theirs["winner"] == home.partner.id
    assert coins(home) == before + 10  # flat reward for both, no winner bonus

    # The partner and the owner can read both scores; an outsider can read nothing and cannot play.
    scores = home.stack.request(
        "GET", f"/rest/v1/game_scores?session_id=eq.{session['id']}", actor=home.partner
    )
    assert sorted(row["score"] for row in scores.json()) == [12, 20]
    seen = home.stack.request("GET", "/rest/v1/game_sessions", actor=home.outsider)
    assert seen.json() == []
    assert start(home, home.outsider, key).status_code == 400
    assert submit(home, home.outsider, session["id"], 1).status_code == 400


def test_clients_cannot_write_scores_rounds_or_rewards_directly(home, new_game):
    key = new_game()
    session = start(home, home.owner, key).json()
    attempts = [
        (
            "POST",
            "/rest/v1/game_scores",
            {
                "session_id": session["id"],
                "room_id": home.room["id"],
                "user_id": home.owner.id,
                "score": 5,
            },
        ),
        (
            "POST",
            "/rest/v1/game_sessions",
            {"room_id": home.room["id"], "game_key": key, "started_by": home.owner.id},
        ),
        (
            "POST",
            "/rest/v1/game_rewards",
            {
                "user_id": home.owner.id,
                "room_id": home.room["id"],
                "reward_date": "2099-01-01",
            },
        ),
    ]
    for method, path, body in attempts:
        response = home.stack.request(method, path, actor=home.owner, json=body)
        assert response.status_code in (401, 403), (path, response.text)
    internal = home.rpc(
        home.owner,
        "award_game_coins",
        {"p_room": home.room["id"], "p_user": home.owner.id},
    )
    assert internal.status_code in (401, 403, 404)


def test_both_members_submitting_at_once_finish_the_round_once_and_pay_each_once(
    home, new_game
):
    key = new_game()
    before = coins(home)
    session = start(home, home.owner, key).json()
    results = room_lock(
        home,
        [
            lambda: submit(home, home.owner, session["id"], 10),
            lambda: submit(home, home.partner, session["id"], 30),
        ],
    )
    assert [r.status_code for r in results] == [200, 200]
    assert sorted(r.json()["finished"] for r in results) == [False, True]
    assert coins(home) == before + 10
    assert home.stack.sql(
        "select status, winner::text from public.game_sessions where id=%s",
        (session["id"],),
    ) == [("finished", home.partner.id)]
    assert home.stack.sql(
        "select count(*) from public.game_scores where session_id=%s", (session["id"],)
    ) == [(2,)]


def test_the_same_person_submitting_twice_at_once_scores_and_is_paid_once(
    home, new_game
):
    key = new_game()
    before = coins(home)
    session = start(home, home.owner, key).json()
    results = room_lock(
        home,
        [
            lambda: submit(home, home.owner, session["id"], 5),
            lambda: submit(home, home.owner, session["id"], 6),
        ],
    )
    assert sorted(r.status_code for r in results) == [200, 400]
    assert coins(home) == before + 5
    assert home.stack.sql(
        "select count(*) from public.game_scores where session_id=%s", (session["id"],)
    ) == [(1,)]


def test_two_members_starting_a_game_at_once_share_one_round(home, new_game):
    key = new_game()
    results = room_lock(
        home,
        [lambda: start(home, home.owner, key), lambda: start(home, home.partner, key)],
    )
    assert [r.status_code for r in results] == [200, 200]
    assert len({r.json()["id"] for r in results}) == 1
    assert home.stack.sql(
        "select count(*) from public.game_sessions where game_key=%s", (key,)
    ) == [(1,)]


def test_the_daily_cap_holds_when_rounds_in_different_games_pay_at_once(home, new_game):
    first, second = new_game(), new_game()
    sessions = [start(home, home.owner, key).json() for key in (first, second)]
    reward_date = home.today()
    home.stack.sql(
        "insert into public.game_rewards (user_id, reward_date, room_id, coins) values (%s, %s, %s, 15)",
        (home.owner.id, reward_date, home.room["id"]),
    )
    before = coins(home)
    results = room_lock(
        home,
        [
            lambda: submit(home, home.owner, sessions[0]["id"], 1),
            lambda: submit(home, home.owner, sessions[1]["id"], 1),
        ],
    )
    assert [r.status_code for r in results] == [200, 200]
    assert sorted(r.json()["awarded"] for r in results) == [0, 5]
    assert coins(home) == before + 5
    assert home.stack.sql(
        "select coins from public.game_rewards where user_id=%s and reward_date=%s",
        (home.owner.id, reward_date),
    ) == [(20,)]
