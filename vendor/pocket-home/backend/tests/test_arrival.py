import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.services import arrival, notify, push
from pocket_home.services.arrival import arrival_body, notify_arrival

AUTH = {"Authorization": "Bearer test-token"}
T0 = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


class FakeAdmin:
    """A tiny stand-in for the database: memberships with a cooldown column, profiles, areas, subscriptions."""

    def __init__(self, partner=True, area_name="Living room"):
        self.members = [{"room_id": "r1", "user_id": "me", "last": None}]
        if partner:
            self.members.append({"room_id": "r1", "user_id": "partner", "last": None})
        self.area_name = area_name
        self.claims: list[dict] = []
        self.history: list[dict] = []
        self.logged: list[dict] = []

    def get(self, table, **params):
        if table == "room_members":
            if "user_id" in params:
                wanted = params["user_id"].removeprefix("eq.")
                return [m for m in self.members if m["user_id"] == wanted]
            wanted = params["room_id"].removeprefix("eq.")
            return [m for m in self.members if m["room_id"] == wanted]
        if table == "profiles":
            return [{"display_name": "Suryaansh"}]
        if table == "areas":
            ok = params.get("room_id") == "eq.r1" and params.get("id") == "eq.area-1"
            return [{"name": self.area_name}] if ok else []
        if table == "push_subscriptions":
            wanted = params["user_id"].removeprefix("in.(").removesuffix(")").split(",")
            return [
                {
                    "id": "s1",
                    "user_id": u,
                    "endpoint": "https://p.example.test/1",
                    "p256dh": "k",
                    "auth": "a",
                }
                for u in wanted
            ]
        return []

    def patch_returning(self, table, body, **params):
        assert table == "room_members"
        self.claims.append({"body": body, **params})
        mine = [
            m
            for m in self.members
            if m["user_id"] == params["user_id"].removeprefix("eq.")
        ]
        cutoff = params["or"].split("lt.")[1].removesuffix(")")
        out = []
        for m in mine:
            if m["last"] is None or m["last"] < cutoff:
                m["last"] = body["last_arrival_notified_at"]
                out.append(m)
        return out

    def insert(self, table, rows):
        (self.history if table == "notification_history" else self.logged).extend(rows)

    def delete(self, table, **params):
        pass


@pytest.fixture
def sends(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(
        notify,
        "send_one",
        lambda settings, sub, payload: calls.append(payload) or "sent",
    )
    return calls


def test_the_partner_hears_who_arrived_and_where(sends):
    admin = FakeAdmin()
    result = notify_arrival(Settings(), admin, "me", "area-1", T0)
    assert result == {"sent": 1, "reason": "sent"}
    assert sends == [
        {
            "title": "Pocket Home",
            "body": "Suryaansh is in the Living room. Come and say hi.",
            "url": "/",
            "tag": "arrival",
        }
    ]
    # Recorded for the notification history, with the sender and the kind.
    assert admin.history[0]["recipient_id"] == "partner"
    assert admin.history[0]["sender_id"] == "me"
    assert admin.history[0]["kind"] == "arrival"


def test_reopening_inside_the_cooldown_sends_nothing_and_after_it_sends_again(sends):
    admin = FakeAdmin()
    assert notify_arrival(Settings(), admin, "me", None, T0)["sent"] == 1
    for minutes in (1, 5, 59):
        again = notify_arrival(
            Settings(), admin, "me", None, T0 + timedelta(minutes=minutes)
        )
        assert again == {"sent": 0, "reason": "cooldown"}
    assert len(sends) == 1
    later = notify_arrival(Settings(), admin, "me", None, T0 + timedelta(minutes=61))
    assert later["sent"] == 1
    assert len(sends) == 2


def test_the_cooldown_comes_from_the_setting(sends):
    admin = FakeAdmin()
    settings = Settings(arrival_cooldown_minutes=10)
    assert notify_arrival(settings, admin, "me", None, T0)["sent"] == 1
    assert (
        notify_arrival(settings, admin, "me", None, T0 + timedelta(minutes=9))["reason"]
        == "cooldown"
    )
    assert (
        notify_arrival(settings, admin, "me", None, T0 + timedelta(minutes=11))["sent"]
        == 1
    )


def test_the_claim_is_one_conditional_update_so_a_second_caller_loses(sends):
    admin = FakeAdmin()
    notify_arrival(Settings(), admin, "me", None, T0)
    claim = admin.claims[0]
    assert claim["user_id"] == "eq.me" and claim["room_id"] == "eq.r1"
    assert claim["or"].startswith(
        "(last_arrival_notified_at.is.null,last_arrival_notified_at.lt."
    )
    assert "2026-11-11T11:00:00" in claim["or"]  # a 60 minute window before "now"
    # A second caller racing the first matches nothing: exactly one notification goes.
    assert notify_arrival(Settings(), admin, "me", None, T0)["reason"] == "cooldown"
    assert len(sends) == 1


def test_each_person_has_their_own_cooldown(sends):
    admin = FakeAdmin()
    assert notify_arrival(Settings(), admin, "me", None, T0)["sent"] == 1
    assert (
        notify_arrival(Settings(), admin, "partner", None, T0)["sent"] == 1
    )  # tells me
    assert len(sends) == 2


def test_without_a_partner_nothing_is_sent_and_no_cooldown_is_spent(sends):
    admin = FakeAdmin(partner=False)
    assert notify_arrival(Settings(), admin, "me", None, T0) == {
        "sent": 0,
        "reason": "no_partner",
    }
    assert admin.claims == [] and sends == []
    assert notify_arrival(Settings(), admin, "stranger", None, T0) == {
        "sent": 0,
        "reason": "no_house",
    }


def test_an_unknown_or_foreign_area_falls_back_to_home(sends):
    admin = FakeAdmin()
    notify_arrival(Settings(), admin, "me", "someone-elses-area", T0)
    assert sends[0]["body"] == "Suryaansh is home. Come and say hi."
    assert arrival_body("Ada", None) == "Ada is home. Come and say hi."
    assert (
        arrival_body("Ada", "Kitchen 1") == "Ada is in the Kitchen 1. Come and say hi."
    )


def test_a_failed_send_still_uses_up_the_hour(monkeypatch):
    monkeypatch.setattr(notify, "send_one", lambda settings, sub, payload: "failed")
    monkeypatch.setattr(notify, "RETRY_DELAY_SECONDS", 0)
    admin = FakeAdmin()
    assert notify_arrival(Settings(), admin, "me", None, T0)["sent"] == 0
    five = T0 + timedelta(minutes=5)
    assert notify_arrival(Settings(), admin, "me", None, five)["reason"] == "cooldown"
    assert arrival._stamp(T0) == "2026-11-11T12:00:00.000000Z"


def _handler(*, claim_wins=True):
    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/auth/v1/user"):
            return httpx.Response(200, json={"id": "me"}, request=request)
        table = path.rsplit("/", 1)[-1]
        if request.method == "PATCH":
            body = [{"user_id": "me"}] if claim_wins else []
            return httpx.Response(200, json=body, request=request)
        if table == "room_members":
            if "user_id" in request.url.params:
                rows = [{"room_id": "r1"}]
            else:
                rows = [{"user_id": "me"}, {"user_id": "partner"}]
        else:
            rows = {
                "profiles": [{"display_name": "Ada"}],
                "areas": [{"name": "Kitchen 1"}],
                "push_subscriptions": [
                    {
                        "id": "s1",
                        "user_id": "partner",
                        "endpoint": "https://p.example.test/1",
                        "p256dh": "k",
                        "auth": "a",
                    }
                ],
                "notification_log": [],
                "notification_history": [],
            }[table]
        return httpx.Response(200, json=rows, request=request)

    return handle


@pytest.fixture
def pushes(configured_settings: Settings, monkeypatch):
    configured_settings.vapid_private_key = "test-vapid-key"
    sent: list[dict] = []
    monkeypatch.setattr(push, "webpush", lambda **kw: sent.append(kw))
    return sent


def test_the_endpoint_sends_to_the_partner_only(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    area = "3f2b8a9e-7c1d-4e5a-9b6f-0a1b2c3d4e5f"
    response = client.post("/v1/presence/arrived", json={"area_id": area}, headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {"sent": 1, "reason": "sent"}
    assert (
        json.loads(pushes[0]["data"])["body"]
        == "Ada is in the Kitchen 1. Come and say hi."
    )
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"


def test_the_endpoint_reports_a_cooldown_without_sending(
    client: TestClient, intercept_http, pushes
):
    intercept_http(_handler(claim_wins=False))
    response = client.post("/v1/presence/arrived", json={}, headers=AUTH)
    assert response.json() == {"sent": 0, "reason": "cooldown"}
    assert pushes == []


def test_the_client_cannot_choose_the_recipient_or_the_wording(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    body = {"to": "stranger", "body": "hello", "area_id": None}
    assert (
        client.post("/v1/presence/arrived", json=body, headers=AUTH).status_code == 200
    )
    assert "hello" not in pushes[0]["data"]
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"


def test_a_bad_area_id_is_rejected_before_any_lookup(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    response = client.post(
        "/v1/presence/arrived", json={"area_id": "eq.1&or=(1=1)"}, headers=AUTH
    )
    assert response.status_code == 422
    assert not any(r.url.path.endswith("/room_members") for r in requests)


def test_signing_in_is_required(client: TestClient, intercept_http):
    intercept_http(_handler())
    assert client.post("/v1/presence/arrived", json={}).status_code in (401, 403)
