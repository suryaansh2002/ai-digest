import itertools
import json
import random
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.services import fun, push
from pocket_home.services.supabase_admin import Admin

T0 = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
SECRET = {"x-webhook-secret": "test-webhook-secret"}


class FakeSupabase:
    """Just enough PostgREST for the jobs: stateful pets and room members, canned everything else."""

    def __init__(self, pets=None, members=None, subscriptions=True):
        self.pets = pets or []
        self.members = members or [
            {"room_id": "room-1", "user_id": "ada", "last_fun_message": None},
            {"room_id": "room-1", "user_id": "ben", "last_fun_message": None},
        ]
        self.subscriptions = subscriptions
        self.requests: list[httpx.Request] = []

    def _pets_matching(self, params):
        rows = self.pets
        if "id" in params:
            ids = re.fullmatch(r"in\.\((.*)\)", params["id"]).group(1).split(",")
            rows = [p for p in rows if p["id"] in ids]
        if params.get("hungry_notified_at") == "is.null":
            rows = [p for p in rows if p["hungry_notified_at"] is None]
        if "room_id" in params:
            rows = [
                p for p in rows if p["room_id"] == params["room_id"].removeprefix("eq.")
            ]
        return rows

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        table = request.url.path.rsplit("/", 1)[-1]
        params = dict(request.url.params)
        if table == "pets":
            rows = self._pets_matching(params)
            if request.method == "PATCH":
                body = json.loads(request.content)
                for row in rows:
                    row.update(body)
            return httpx.Response(200, json=[dict(r) for r in rows], request=request)
        if table == "room_members":
            rows = [
                m
                for m in self.members
                if m["room_id"]
                == params.get("room_id", "eq.room-1").removeprefix("eq.")
            ]
            if request.method == "PATCH":
                body = json.loads(request.content)
                for row in rows:
                    if row["user_id"] == params["user_id"].removeprefix("eq."):
                        row.update(body)
            return httpx.Response(200, json=[dict(r) for r in rows], request=request)
        canned = {
            "rooms": [{"id": "room-1"}],
            "profiles": [{"display_name": "Ben"}],
            "push_subscriptions": [
                {
                    "id": "s1",
                    "endpoint": "https://push.example.test/1",
                    "p256dh": "k",
                    "auth": "a",
                }
            ]
            if self.subscriptions
            else [],
        }
        return httpx.Response(200, json=canned[table], request=request)

    def pushed_to(self) -> list[str]:
        return [
            r.url.params["user_id"]
            for r in self.requests
            if r.url.path.endswith("/push_subscriptions")
        ]


def pet(pid, name, fullness, hours_ago, notified=None, room="room-1"):
    return {
        "id": pid,
        "room_id": room,
        "name": name,
        "fullness": fullness,
        "last_fed_at": (T0 - timedelta(hours=hours_ago)).isoformat(),
        "hungry_notified_at": notified,
    }


@pytest.fixture
def pushes(configured_settings: Settings, monkeypatch):
    configured_settings.vapid_private_key = "test-vapid-key"
    sent: list[dict] = []
    monkeypatch.setattr(
        push, "webpush", lambda **kw: sent.append(json.loads(kw["data"]))
    )
    return sent


def run_hungry(settings, now=T0):
    return fun.run_hungry_pets(settings, Admin(settings), now)


# ---- the decay must match the client -------------------------------------------------------------


def test_decay_constants_match_the_client():
    source = (Path(__file__).parents[2] / "frontend/src/game/pets.ts").read_text()
    assert (
        int(re.search(r"DECAY_PER_HOUR = (\d+)", source).group(1)) == fun.DECAY_PER_HOUR
    )
    mood = re.search(
        r"fullness >= 60 \? 'happy' : fullness >= (\d+) \? 'ok' : 'hungry'", source
    )
    assert int(mood.group(1)) == fun.HUNGRY_BELOW


@pytest.mark.parametrize(
    ("fullness", "hours", "expected"),
    [
        (100, 0, 100),
        (100, 1, 96),
        (100, 0.99, 97),
        (100, 17.5, 30),
        (100, 18, 28),
        (10, 100, 0),
        (50, -3, 50),
    ],
)
def test_current_fullness_matches_the_client_formula(fullness, hours, expected):
    fed = (T0 - timedelta(hours=hours)).isoformat().replace("+00:00", "Z")
    assert fun.current_fullness(fullness, fed, T0) == expected


def test_hungry_is_strictly_below_thirty():
    assert not fun.is_hungry(30, T0.isoformat(), T0)
    assert fun.is_hungry(29, T0.isoformat(), T0)


# ---- hungry pets ---------------------------------------------------------------------------------


def test_a_pet_crossing_into_hungry_notifies_both_players_once_and_opens_pets(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 18)])
    intercept_http(db)
    assert run_hungry(configured_settings) == {"rooms": 1, "sent": 1}
    assert db.pushed_to() == ["in.(ada,ben)"]
    assert pushes == [
        {
            "title": "A little hungry",
            "body": "Mochi is getting a little hungry. A snack would be lovely.",
            "url": "/?tab=pets",
            "tag": "pet-hungry",
        }
    ]
    assert db.pets[0]["hungry_notified_at"] is not None


def test_a_pet_that_stays_hungry_is_announced_once_across_many_runs(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 18)])
    intercept_http(db)
    for hours in range(0, 72, 6):
        run_hungry(configured_settings, T0 + timedelta(hours=hours))
    assert len(pushes) == 1


def test_a_fed_pet_is_cleared_and_announced_again_when_it_gets_hungry_again(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 18)])
    intercept_http(db)
    run_hungry(configured_settings)
    assert len(pushes) == 1
    db.pets[0].update(
        fullness=100, last_fed_at=(T0 + timedelta(hours=1)).isoformat()
    )  # fed
    run_hungry(configured_settings, T0 + timedelta(hours=2))
    assert db.pets[0]["hungry_notified_at"] is None
    assert len(pushes) == 1
    run_hungry(configured_settings, T0 + timedelta(hours=1 + 18))  # hungry again
    assert len(pushes) == 2


def test_a_pet_that_is_fed_but_still_hungry_does_not_ping_again(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 18)])
    intercept_http(db)
    run_hungry(configured_settings)
    db.pets[0].update(fullness=20, last_fed_at=(T0 + timedelta(hours=1)).isoformat())
    run_hungry(configured_settings, T0 + timedelta(hours=1))
    assert db.pets[0]["hungry_notified_at"] is not None
    assert len(pushes) == 1


def test_several_hungry_pets_in_a_room_send_one_combined_notification(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(
        pets=[
            pet("p1", "Mochi", 100, 20),
            pet("p2", "Bean", 100, 20),
            pet("p3", "Fine", 100, 1),
        ]
    )
    intercept_http(db)
    assert run_hungry(configured_settings) == {"rooms": 1, "sent": 1}
    assert (
        pushes[0]["body"]
        == "Two of your pets are getting hungry. A snack would be lovely."
    )
    assert pushes[0]["url"] == "/?tab=pets"
    assert db.pets[2]["hungry_notified_at"] is None


def test_overlapping_runs_cannot_double_announce(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 18)])

    class RacingDb(FakeSupabase):
        """Another run claims the pet between our read and our claim."""

        def __call__(self, request):
            if request.method == "PATCH" and request.url.path.endswith("/pets"):
                for p in self.pets:
                    p["hungry_notified_at"] = "already-claimed"
            return super().__call__(request)

    db = RacingDb(pets=db.pets)
    intercept_http(db)
    assert run_hungry(configured_settings) == {"rooms": 0, "sent": 0}
    assert pushes == []


def test_nothing_hungry_sends_nothing(configured_settings, intercept_http, pushes):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 1)])
    intercept_http(db)
    assert run_hungry(configured_settings) == {"rooms": 0, "sent": 0}
    assert db.pushed_to() == []


# ---- random fun messages -------------------------------------------------------------------------


def test_every_message_uses_only_known_placeholders():
    for text in fun.FUN_MESSAGES.values():
        assert fun._fields(text) <= {"pet", "partner"}


def test_a_message_never_repeats_back_to_back_and_needs_a_pet_only_when_it_mentions_one():
    rng = random.Random(1)
    last = None
    for _ in range(200):
        key = fun.pick_message(last, True, True, rng)
        assert key != last
        last = key
    for _ in range(200):
        assert "pet" not in fun._fields(
            fun.FUN_MESSAGES[fun.pick_message(None, False, True, rng)]
        )


def test_a_fun_nudge_goes_to_one_member_with_placeholders_filled(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[pet("p1", "Mochi", 100, 1)])
    intercept_http(db)
    result = fun.run_fun_nudges(
        configured_settings, Admin(configured_settings), random.Random(3), chance=1.0
    )
    assert result == {"rooms": 1, "sent": 1}
    assert db.pushed_to() in (["in.(ada)"], ["in.(ben)"])
    body = pushes[0]["body"]
    assert "{" not in body
    recorded = [m["last_fun_message"] for m in db.members if m["last_fun_message"]]
    assert (
        recorded
        and fun.FUN_MESSAGES[recorded[0]].format(pet="Mochi", partner="Ben") == body
    )
    assert (pushes[0]["title"], pushes[0]["url"]) == ("Pocket Home", "/")


def test_back_to_back_fun_nudges_to_the_same_person_differ(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(
        pets=[pet("p1", "Mochi", 100, 1)],
        members=[{"room_id": "room-1", "user_id": "ada", "last_fun_message": None}],
    )
    intercept_http(db)
    rng = random.Random(7)
    for _ in range(30):
        fun.run_fun_nudges(
            configured_settings, Admin(configured_settings), rng, chance=1.0
        )
    keys = [
        next(
            k
            for k, v in fun.FUN_MESSAGES.items()
            if v.format(pet="Mochi", partner="") == p["body"]
        )
        for p in pushes
    ]
    assert all(a != b for a, b in itertools.pairwise(keys))


def test_a_room_without_pets_only_gets_messages_that_do_not_mention_one(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(pets=[])
    intercept_http(db)
    rng = random.Random(5)
    for _ in range(40):
        fun.run_fun_nudges(
            configured_settings, Admin(configured_settings), rng, chance=1.0
        )
    assert pushes and all(
        "Mochi" not in p["body"] and "{" not in p["body"] for p in pushes
    )


def test_a_member_with_no_partner_never_gets_a_partner_message(
    configured_settings, intercept_http, pushes
):
    db = FakeSupabase(
        members=[{"room_id": "room-1", "user_id": "ada", "last_fun_message": None}]
    )
    intercept_http(db)
    rng = random.Random(9)
    for _ in range(40):
        fun.run_fun_nudges(
            configured_settings, Admin(configured_settings), rng, chance=1.0
        )
    assert pushes and all(
        "Ben" not in p["body"] and "partner" not in p["body"].lower() for p in pushes
    )


def test_the_chance_gate_can_skip_a_room(configured_settings, intercept_http, pushes):
    db = FakeSupabase()
    intercept_http(db)
    assert fun.run_fun_nudges(
        configured_settings, Admin(configured_settings), random.Random(1), chance=0.0
    ) == {
        "rooms": 0,
        "sent": 0,
    }
    assert pushes == []


# ---- endpoints -----------------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/v1/jobs/fun-nudge", "/v1/jobs/hungry-pets"])
def test_the_new_jobs_need_the_secret(client: TestClient, configured_settings, path):
    assert client.post(path).status_code == 401


def test_the_hungry_job_endpoint_runs_and_survives_a_backend_failure(
    client: TestClient, configured_settings, intercept_http, pushes
):
    intercept_http(lambda r: httpx.Response(500, request=r))
    response = client.post("/v1/jobs/hungry-pets", headers=SECRET)
    assert response.status_code == 200
    assert response.json() == {"rooms": 0, "sent": 0}
    response = client.post("/v1/jobs/fun-nudge", headers=SECRET)
    assert response.status_code == 200
    assert response.json() == {"rooms": 0, "sent": 0}
