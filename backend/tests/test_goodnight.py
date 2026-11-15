import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.services import goodnight, notify, push
from pocket_home.services.goodnight import goodnight_body, notify_goodnight

AUTH = {"Authorization": "Bearer test-token"}
T0 = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


class FakeAdmin:
    """A tiny stand-in for the database: memberships with a cooldown column, profiles, subscriptions."""

    def __init__(self, partner=True):
        self.members = [{"room_id": "r1", "user_id": "me", "last": None}]
        if partner:
            self.members.append({"room_id": "r1", "user_id": "partner", "last": None})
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
                m["last"] = body["last_goodnight_notified_at"]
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


def test_the_partner_hears_who_went_to_bed(sends):
    admin = FakeAdmin()
    result = notify_goodnight(Settings(), admin, "me", T0)
    assert result == {"sent": 1, "reason": "sent"}
    assert sends == [
        {
            "title": "Pocket Home",
            "body": "Suryaansh went to bed.",
            "url": "/",
            "tag": "goodnight",
        }
    ]
    # Recorded for the notification history, with the sender and the kind.
    assert admin.history[0]["recipient_id"] == "partner"
    assert admin.history[0]["sender_id"] == "me"
    assert admin.history[0]["kind"] == "goodnight"
    assert goodnight_body("Ada") == "Ada went to bed."


def test_going_back_to_bed_inside_the_cooldown_sends_nothing_and_after_it_sends_again(
    sends,
):
    admin = FakeAdmin()
    assert notify_goodnight(Settings(), admin, "me", T0)["sent"] == 1
    for minutes in (1, 60, 359):
        again = notify_goodnight(
            Settings(), admin, "me", T0 + timedelta(minutes=minutes)
        )
        assert again == {"sent": 0, "reason": "cooldown"}
    assert len(sends) == 1
    later = notify_goodnight(Settings(), admin, "me", T0 + timedelta(minutes=361))
    assert later["sent"] == 1
    assert len(sends) == 2


def test_the_cooldown_comes_from_the_setting(sends):
    admin = FakeAdmin()
    settings = Settings(goodnight_cooldown_minutes=10)
    assert notify_goodnight(settings, admin, "me", T0)["sent"] == 1
    assert (
        notify_goodnight(settings, admin, "me", T0 + timedelta(minutes=9))["reason"]
        == "cooldown"
    )
    assert (
        notify_goodnight(settings, admin, "me", T0 + timedelta(minutes=11))["sent"] == 1
    )


def test_the_claim_is_one_conditional_update_so_a_second_caller_loses(sends):
    admin = FakeAdmin()
    notify_goodnight(Settings(), admin, "me", T0)
    claim = admin.claims[0]
    assert claim["user_id"] == "eq.me" and claim["room_id"] == "eq.r1"
    assert claim["or"].startswith(
        "(last_goodnight_notified_at.is.null,last_goodnight_notified_at.lt."
    )
    assert "2026-11-11T06:00:00" in claim["or"]  # a 360 minute window before "now"
    # A second caller racing the first matches nothing: exactly one notification goes.
    assert notify_goodnight(Settings(), admin, "me", T0)["reason"] == "cooldown"
    assert len(sends) == 1


def test_each_person_has_their_own_cooldown(sends):
    admin = FakeAdmin()
    assert notify_goodnight(Settings(), admin, "me", T0)["sent"] == 1
    assert notify_goodnight(Settings(), admin, "partner", T0)["sent"] == 1
    assert len(sends) == 2


def test_goodnight_and_arrival_do_not_share_a_cooldown(sends):
    admin = FakeAdmin()
    notify_goodnight(Settings(), admin, "me", T0)
    assert "last_arrival_notified_at" not in admin.claims[0]["body"]


def test_without_a_partner_nothing_is_sent_and_no_cooldown_is_spent(sends):
    admin = FakeAdmin(partner=False)
    assert notify_goodnight(Settings(), admin, "me", T0) == {
        "sent": 0,
        "reason": "no_partner",
    }
    assert admin.claims == [] and sends == []
    assert notify_goodnight(Settings(), admin, "stranger", T0) == {
        "sent": 0,
        "reason": "no_house",
    }


def test_a_failed_send_still_uses_up_the_cooldown(monkeypatch):
    monkeypatch.setattr(notify, "send_one", lambda settings, sub, payload: "failed")
    monkeypatch.setattr(notify, "RETRY_DELAY_SECONDS", 0)
    admin = FakeAdmin()
    assert notify_goodnight(Settings(), admin, "me", T0)["sent"] == 0
    five = T0 + timedelta(minutes=5)
    assert notify_goodnight(Settings(), admin, "me", five)["reason"] == "cooldown"
    assert goodnight._stamp(T0) == "2026-11-11T12:00:00.000000Z"


def test_a_partner_with_no_subscription_is_skipped_and_recorded(monkeypatch):
    class NoSubscriptions(FakeAdmin):
        def get(self, table, **params):
            return [] if table == "push_subscriptions" else super().get(table, **params)

    admin = NoSubscriptions()
    sent = []
    monkeypatch.setattr(
        notify,
        "send_one",
        lambda settings, sub, payload: sent.append(payload) or "sent",
    )
    assert notify_goodnight(Settings(), admin, "me", T0) == {
        "sent": 0,
        "reason": "sent",
    }
    assert sent == []
    assert admin.history[0]["status"] == "no_subscription"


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
    response = client.post("/v1/presence/asleep", headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {"sent": 1, "reason": "sent"}
    assert json.loads(pushes[0]["data"])["body"] == "Ada went to bed."
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"


def test_the_endpoint_reports_a_cooldown_without_sending(
    client: TestClient, intercept_http, pushes
):
    intercept_http(_handler(claim_wins=False))
    response = client.post("/v1/presence/asleep", headers=AUTH)
    assert response.json() == {"sent": 0, "reason": "cooldown"}
    assert pushes == []


def test_the_client_cannot_choose_the_recipient_or_the_wording(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    body = {"to": "stranger", "body": "hello"}
    assert (
        client.post("/v1/presence/asleep", json=body, headers=AUTH).status_code == 200
    )
    assert "hello" not in pushes[0]["data"]
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"


def test_signing_in_is_required(client: TestClient, intercept_http):
    intercept_http(_handler())
    assert client.post("/v1/presence/asleep").status_code in (401, 403)


def test_a_database_failure_is_reported_as_a_bad_gateway(
    client: TestClient, intercept_http, pushes
):
    def broken(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/v1/user"):
            return httpx.Response(200, json={"id": "me"}, request=request)
        return httpx.Response(500, json={"message": "down"}, request=request)

    intercept_http(broken)
    response = client.post("/v1/presence/asleep", headers=AUTH)
    assert response.status_code == 502
    assert pushes == []
