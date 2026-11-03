import json

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.services import games, push
from pocket_home.services.supabase_admin import Admin

SECRET = {"x-webhook-secret": "test-webhook-secret"}
ROOM = "room-1"


def handler(*, session_status="active", subscriptions=True):
    def handle(request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        rows = {
            "game_sessions": [{"game_key": "memory", "status": session_status}],
            "games": [{"name": "Memory match"}],
            "room_members": [{"user_id": "ada"}, {"user_id": "ben"}],
            "profiles": [{"display_name": "Ada"}],
            "push_subscriptions": [
                {
                    "id": "s1",
                    "endpoint": "https://push.example.test/1",
                    "p256dh": "k",
                    "auth": "a",
                }
            ]
            if subscriptions
            else [],
        }[table]
        return httpx.Response(200, json=rows, request=request)

    return handle


@pytest.fixture
def pushes(configured_settings: Settings, monkeypatch):
    configured_settings.vapid_private_key = "test-vapid-key"
    sent: list[dict] = []
    monkeypatch.setattr(
        push, "webpush", lambda **kw: sent.append(json.loads(kw["data"]))
    )
    return sent


def run(settings, table, event, record, old=None):
    return games.notify_game_event(settings, Admin(settings), table, event, record, old)


def test_a_first_score_tells_the_partner_it_is_their_turn_to_beat_it(
    configured_settings, intercept_http, pushes
):
    requests = intercept_http(handler())
    score = {"session_id": "s1", "room_id": ROOM, "user_id": "ada", "score": 12}
    assert run(configured_settings, "game_scores", "INSERT", score) == 1
    assert pushes == [
        {
            "title": "Memory match",
            "body": "Ada played. Your turn to beat it.",
            "url": "/",
            "tag": "game-turn",
        }
    ]
    query = next(r for r in requests if r.url.path.endswith("/push_subscriptions"))
    assert query.url.params["user_id"] == "in.(ben)"


def test_a_finishing_score_tells_the_first_player_the_round_is_done(
    configured_settings, intercept_http, pushes
):
    intercept_http(handler(session_status="finished"))
    score = {"session_id": "s1", "room_id": ROOM, "user_id": "ada", "score": 12}
    assert run(configured_settings, "game_scores", "INSERT", score) == 1
    assert pushes[0]["body"] == "Ada finished the round. See who won."


def test_a_passed_turn_notifies_only_the_player_whose_turn_it_is(
    configured_settings, intercept_http, pushes
):
    requests = intercept_http(handler())
    session = {
        "room_id": ROOM,
        "game_key": "tictactoe",
        "status": "active",
        "turn_user": "ben",
    }
    assert (
        run(
            configured_settings,
            "game_sessions",
            "UPDATE",
            session,
            {"turn_user": "ada"},
        )
        == 1
    )
    assert pushes[0]["body"] == "Ada made a move. Your turn."
    query = next(r for r in requests if r.url.path.endswith("/push_subscriptions"))
    assert query.url.params["user_id"] == "in.(ben)"


@pytest.mark.parametrize(
    ("record", "old"),
    [
        (
            {"room_id": ROOM, "game_key": "g", "status": "active", "turn_user": "ben"},
            {"turn_user": "ben"},
        ),
        (
            {
                "room_id": ROOM,
                "game_key": "g",
                "status": "finished",
                "turn_user": "ben",
            },
            {"turn_user": "ada"},
        ),
        (
            {"room_id": ROOM, "game_key": "g", "status": "active", "turn_user": None},
            {"turn_user": "ada"},
        ),
    ],
    ids=["turn unchanged", "round already over", "no one to move"],
)
def test_other_session_updates_stay_quiet(
    configured_settings, intercept_http, pushes, record, old
):
    intercept_http(handler())
    assert run(configured_settings, "game_sessions", "UPDATE", record, old) == 0
    assert pushes == []


def test_unrelated_events_and_missing_sessions_send_nothing(
    configured_settings, intercept_http, pushes
):
    intercept_http(handler())
    assert run(configured_settings, "game_scores", "DELETE", {"user_id": "ada"}) == 0
    assert run(configured_settings, "pets", "INSERT", {"room_id": ROOM}) == 0
    intercept_http(lambda r: httpx.Response(200, json=[], request=r))
    score = {"session_id": "gone", "room_id": ROOM, "user_id": "ada", "score": 1}
    assert run(configured_settings, "game_scores", "INSERT", score) == 0


def test_a_partner_without_a_subscription_is_a_quiet_no_op(
    configured_settings, intercept_http, pushes
):
    intercept_http(handler(subscriptions=False))
    score = {"session_id": "s1", "room_id": ROOM, "user_id": "ada", "score": 12}
    assert run(configured_settings, "game_scores", "INSERT", score) == 0
    assert pushes == []


def test_the_webhook_needs_the_secret_and_survives_bad_payloads_and_failures(
    client: TestClient, configured_settings, intercept_http, pushes
):
    assert client.post("/v1/hooks/game-turn", json={}).status_code == 401
    for bad in ({}, {"record": ["x"]}, {"record": {}, "table": 3, "type": "INSERT"}):
        response = client.post("/v1/hooks/game-turn", json=bad, headers=SECRET)
        assert (response.status_code, response.json()) == (200, {"sent": 0})
    intercept_http(lambda r: httpx.Response(500, request=r))
    body = {
        "type": "INSERT",
        "table": "game_scores",
        "record": {"session_id": "s1", "room_id": ROOM, "user_id": "ada"},
    }
    response = client.post("/v1/hooks/game-turn", json=body, headers=SECRET)
    assert (response.status_code, response.json()) == (200, {"sent": 0})


def test_the_webhook_reaches_the_partner(
    client: TestClient, configured_settings, intercept_http, pushes
):
    intercept_http(handler())
    body = {
        "type": "INSERT",
        "table": "game_scores",
        "record": {"session_id": "s1", "room_id": ROOM, "user_id": "ada", "score": 4},
    }
    response = client.post("/v1/hooks/game-turn", json=body, headers=SECRET)
    assert response.json() == {"sent": 1}


def finished(winner, last_by="ada"):
    return {
        "room_id": ROOM,
        "game_key": "tictactoe",
        "status": "finished",
        "turn_user": None,
        "winner": winner,
        "state": {"last_by": last_by},
    }


def test_the_other_player_is_told_when_a_turn_game_is_won(
    configured_settings, intercept_http, pushes
):
    requests = intercept_http(handler())
    sent = run(
        configured_settings,
        "game_sessions",
        "UPDATE",
        finished("ada"),
        {"status": "active", "turn_user": "ada"},
    )
    assert sent == 1
    assert pushes == [
        {
            "title": "Memory match",
            "body": "Ada won. Good game!",
            "url": "/",
            "tag": "game-turn",
        }
    ]
    query = next(r for r in requests if r.url.path.endswith("/push_subscriptions"))
    assert (
        query.url.params["user_id"] == "in.(ben)"
    )  # not the person who just made the winning move


def test_a_drawn_turn_game_says_so(configured_settings, intercept_http, pushes):
    intercept_http(handler())
    run(
        configured_settings,
        "game_sessions",
        "UPDATE",
        finished(None),
        {"status": "active", "turn_user": "ada"},
    )
    assert pushes[0]["body"] == "It's a draw. Good game!"


def test_a_finished_round_without_a_last_mover_sends_nothing(
    configured_settings, intercept_http, pushes
):
    intercept_http(handler())
    record = finished("ada")
    record["state"] = {}
    assert (
        run(
            configured_settings,
            "game_sessions",
            "UPDATE",
            record,
            {"status": "active", "turn_user": "ada"},
        )
        == 0
    )
    assert pushes == []


def test_an_update_to_a_round_that_was_already_over_is_ignored(
    configured_settings, intercept_http, pushes
):
    intercept_http(handler())
    assert (
        run(
            configured_settings,
            "game_sessions",
            "UPDATE",
            finished("ada"),
            {"status": "finished", "turn_user": None},
        )
        == 0
    )
    assert pushes == []
