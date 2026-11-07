import json

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.routers.nudge import NudgeBody
from pocket_home.services import notify, push

AUTH = {"Authorization": "Bearer test-token"}


def _handler(*, memberships=None, members=None, subscriptions=None, push_status=None):
    """Fake Supabase: auth check, room lookup, profile and subscriptions."""
    memberships = [{"room_id": "room-1"}] if memberships is None else memberships
    members = (
        [{"user_id": "me"}, {"user_id": "partner"}] if members is None else members
    )
    subscriptions = (
        [
            {
                "id": "sub-1",
                "user_id": "partner",
                "endpoint": "https://push.example.test/1",
                "p256dh": "k",
                "auth": "a",
            }
        ]
        if subscriptions is None
        else subscriptions
    )

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/auth/v1/user"):
            return httpx.Response(200, json={"id": "me"}, request=request)
        table = path.rsplit("/", 1)[-1]
        if table == "room_members":
            rows = memberships if "user_id" in request.url.params else members
        else:
            rows = {
                "profiles": [{"display_name": "Ada"}],
                "push_subscriptions": subscriptions,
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


def test_every_preset_has_wording_and_the_api_accepts_exactly_those_kinds():
    assert set(NudgeBody.model_fields["kind"].annotation.__args__) == set(notify.NUDGES)
    assert all("{name}" in text for text in notify.NUDGES.values())


def test_a_nudge_reaches_only_the_partner_with_the_preset_wording(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    response = client.post("/v1/nudge", json={"kind": "hug"}, headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {"sent": 1}
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"
    assert json.loads(pushes[0]["data"]) == {
        "title": "Pocket Home",
        "body": "Ada sent you a hug.",
        "url": "/",
        "tag": "nudge",
    }


def test_a_sent_nudge_is_kept_in_the_history_of_both_people(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    assert (
        client.post("/v1/nudge", json={"kind": "miss"}, headers=AUTH).status_code == 200
    )
    write = next(r for r in requests if r.url.path.endswith("/notification_history"))
    assert json.loads(write.content) == [
        {
            "recipient_id": "partner",
            "sender_id": "me",
            "kind": "nudge",
            "key": "miss",
            "title": "Pocket Home",
            "body": "Ada misses you.",
            "status": "sent",
        }
    ]


def test_the_client_cannot_choose_the_recipient_or_the_wording(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    response = client.post(
        "/v1/nudge", json={"kind": "hug", "to": "stranger", "body": "hi"}, headers=AUTH
    )
    assert response.status_code == 200
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"
    assert "hi" not in pushes[0]["data"]


def test_an_unknown_kind_is_rejected_before_any_lookup(
    client: TestClient, intercept_http, pushes
):
    requests = intercept_http(_handler())
    response = client.post("/v1/nudge", json={"kind": "free text"}, headers=AUTH)
    assert response.status_code == 422
    assert not any(r.url.path.endswith("/room_members") for r in requests)


def test_a_nudge_requires_a_signed_in_user(client: TestClient, intercept_http):
    requests = intercept_http(lambda r: pytest.fail("Unexpected upstream request"))
    assert client.post("/v1/nudge", json={"kind": "hug"}).status_code == 401
    assert requests == []


def test_a_partner_without_a_subscription_is_a_quiet_no_op(
    client: TestClient, intercept_http, pushes
):
    intercept_http(_handler(subscriptions=[]))
    response = client.post("/v1/nudge", json={"kind": "miss"}, headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {"sent": 0}
    assert pushes == []


def test_a_user_without_a_room_or_partner_sends_nothing(
    client: TestClient, intercept_http, pushes
):
    intercept_http(_handler(memberships=[]))
    assert client.post("/v1/nudge", json={"kind": "miss"}, headers=AUTH).json() == {
        "sent": 0
    }
    intercept_http(_handler(members=[{"user_id": "me"}]))
    assert client.post("/v1/nudge", json={"kind": "miss"}, headers=AUTH).json() == {
        "sent": 0
    }
    assert pushes == []


def test_dead_subscriptions_are_pruned(
    client: TestClient, intercept_http, monkeypatch, configured_settings
):
    configured_settings.vapid_private_key = "test-vapid-key"

    class Gone(push.WebPushException):
        def __init__(self):
            self.response = httpx.Response(410)

    def gone(**_kw):
        raise Gone()

    monkeypatch.setattr(push, "webpush", gone)
    base = _handler()
    deleted: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE":
            deleted.append(request)
            return httpx.Response(204, request=request)
        return base(request)

    intercept_http(handle)
    assert client.post("/v1/nudge", json={"kind": "hug"}, headers=AUTH).json() == {
        "sent": 0
    }
    assert deleted[0].url.params["id"] == "eq.sub-1"


def test_a_backend_failure_is_a_502_not_a_crash(
    client: TestClient, configured_settings: Settings, intercept_http
):
    base = _handler()
    intercept_http(
        lambda r: (
            base(r)
            if r.url.path.endswith("/auth/v1/user")
            else httpx.Response(500, request=r)
        )
    )
    response = client.post("/v1/nudge", json={"kind": "hug"}, headers=AUTH)
    assert response.status_code == 502


@pytest.mark.parametrize(
    ("kind", "body", "url"),
    [
        ("kiss", "Ada sent you a kiss.", "/"),
        ("love", "Ada loves you.", "/"),
        ("water", "Ada says drink some water.", "/"),
        ("photo", "Ada is waiting for your photo today.", "/?tab=quests"),
        ("morning", "Ada says good morning.", "/"),
        ("night", "Ada says goodnight.", "/"),
    ],
)
def test_the_newer_presets_send_their_wording_and_open_the_right_screen(
    client: TestClient, intercept_http, pushes, kind, body, url
):
    intercept_http(_handler())
    assert (
        client.post("/v1/nudge", json={"kind": kind}, headers=AUTH).status_code == 200
    )
    data = json.loads(pushes[0]["data"])
    assert (data["body"], data["url"]) == (body, url)
