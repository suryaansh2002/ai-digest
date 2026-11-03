from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pocket_home.config import Settings, get_settings
from pocket_home.services import notify
from pocket_home.services.push import is_gone

SECRET = "s3cret"


def override(app: FastAPI, **kw):
    app.dependency_overrides[get_settings] = lambda: Settings(
        webhook_secret=SECRET, **kw
    )


def test_hooks_and_jobs_need_the_secret(app: FastAPI, client: TestClient):
    override(app)
    assert client.post("/v1/hooks/quest-posted", json={}).status_code == 401
    assert (
        client.post(
            "/v1/hooks/quest-posted", json={}, headers={"x-webhook-secret": "nope"}
        ).status_code
        == 401
    )
    assert client.post("/v1/jobs/daily-reminder").status_code == 401


def test_secret_unset_means_locked(app: FastAPI, client: TestClient):
    app.dependency_overrides[get_settings] = lambda: Settings(webhook_secret="")
    assert (
        client.post(
            "/v1/jobs/daily-reminder", headers={"x-webhook-secret": ""}
        ).status_code
        == 401
    )


def test_webhook_ignores_non_insert_and_never_errors(
    app: FastAPI, client: TestClient, monkeypatch
):
    override(app)
    h = {"x-webhook-secret": SECRET}
    assert client.post(
        "/v1/hooks/quest-posted", json={"type": "UPDATE"}, headers=h
    ).json() == {"queued": False}

    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr("pocket_home.routers.hooks.notify_quest_posted", boom)
    body = {"type": "INSERT", "record": {"room_id": "r", "user_id": "u"}}
    r = client.post("/v1/hooks/quest-posted", json=body, headers=h)
    assert r.status_code == 200 and r.json() == {
        "queued": True
    }  # a failing send never reaches the caller


def test_subscribe_requires_token(client: TestClient):
    assert (
        client.post(
            "/v1/push/subscribe",
            json={
                "endpoint": "https://x.example/abc",
                "keys": {"p256dh": "a", "auth": "b"},
            },
        ).status_code
        == 401
    )
    assert (
        client.request(
            "DELETE", "/v1/push/subscribe", json={"endpoint": "https://x.example/abc"}
        ).status_code
        == 401
    )


def test_reminder_only_for_people_who_have_not_posted():
    assert notify.who_needs_reminder(["a", "b"], {"a"}) == ["b"]
    assert notify.who_needs_reminder(["a", "b"], {"a", "b"}) == []
    assert notify.who_needs_reminder(["a", "b"], set()) == ["a", "b"]


def test_local_date_uses_room_timezone():
    t = datetime(2026, 10, 30, 20, 0, tzinfo=UTC)  # 04:00 next day in Singapore
    assert notify.local_date("Asia/Singapore", t) == "2026-10-31"
    assert notify.local_date("UTC", t) == "2026-10-30"


class FakeAdmin:
    def __init__(self, last="2026-10-30"):
        self.patched, self.deleted, self.last = [], [], last

    def get(self, table, **p):
        if table == "rooms":
            return [{"id": "r1", "timezone": "UTC", "last_reminder_date": self.last}]
        if table == "room_members":
            return [{"user_id": "a"}, {"user_id": "b"}]
        if table == "quest_posts":
            return [{"user_id": "a"}]
        if table == "push_subscriptions":
            return [{"id": "s1", "endpoint": "https://x/1", "p256dh": "p", "auth": "a"}]
        return []

    def delete(self, table, **p):
        self.deleted.append((table, p))

    def patch_returning(self, table, body, **p):
        self.patched.append((table, body))
        return [{"id": "r1"}]  # the claim succeeded: this job changed the row


def test_daily_reminder_is_once_per_local_day(monkeypatch):
    sent_to = []
    monkeypatch.setattr(
        notify,
        "push_to_users",
        lambda s, a, ids, payload: sent_to.append(ids) or len(ids),
    )
    now = datetime(2026, 10, 30, 12, 0, tzinfo=UTC)
    already = FakeAdmin(last="2026-10-30")
    assert notify.run_daily_reminder(Settings(), already, now) == {
        "rooms": 0,
        "sent": 0,
    }
    fresh = FakeAdmin(last="2026-10-29")
    assert notify.run_daily_reminder(Settings(), fresh, now) == {"rooms": 1, "sent": 1}
    assert sent_to == [["b"]] and fresh.patched == [
        ("rooms", {"last_reminder_date": "2026-10-30"})
    ]


def test_dead_subscriptions_are_pruned(monkeypatch):
    monkeypatch.setattr(notify, "send_one", lambda s, sub, p: "gone")
    admin = FakeAdmin()
    assert notify.push_to_users(Settings(), admin, ["b"], {}) == 0
    assert admin.deleted == [("push_subscriptions", {"id": "eq.s1"})]


def test_failed_send_keeps_subscription(monkeypatch):
    monkeypatch.setattr(notify, "send_one", lambda s, sub, p: "failed")
    admin = FakeAdmin()
    assert (
        notify.push_to_users(Settings(), admin, ["b"], {}) == 0 and admin.deleted == []
    )


def test_gone_status_codes():
    assert is_gone(404) and is_gone(410) and not is_gone(500) and not is_gone(None)


def test_send_one_classifies_results(monkeypatch):
    from pywebpush import WebPushException

    from pocket_home.services import push

    class Resp:
        def __init__(self, code):
            self.status_code = code

    sub = push.Subscription("s", "https://x/1", "p", "a")
    cfg = Settings(vapid_private_key="k")
    monkeypatch.setattr(push, "webpush", lambda **kw: None)
    assert push.send_one(cfg, sub, {"title": "t"}) == "sent"

    def gone(**kw):
        raise WebPushException("gone", response=Resp(410))

    monkeypatch.setattr(push, "webpush", gone)
    assert push.send_one(cfg, sub, {}) == "gone"

    def flaky(**kw):
        raise WebPushException("err", response=Resp(500))

    monkeypatch.setattr(push, "webpush", flaky)
    assert push.send_one(cfg, sub, {}) == "failed"
    monkeypatch.setattr(
        push, "webpush", lambda **kw: (_ for _ in ()).throw(OSError("offline"))
    )
    assert push.send_one(cfg, sub, {}) == "failed"
    assert push.send_one(Settings(), sub, {}) == "failed"  # no private key configured


def test_generated_vapid_private_key_loads():
    import base64

    from py_vapid import Vapid

    vapid = Vapid()
    vapid.generate_keys()
    raw = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    key = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    assert Vapid.from_string(key).public_key is not None


def test_only_the_first_photo_of_the_day_notifies(monkeypatch):
    sent = []
    monkeypatch.setattr(
        notify, "push_to_users", lambda s, a, ids, payload: sent.append(ids) or len(ids)
    )

    class Posts(FakeAdmin):
        def __init__(self, n):
            super().__init__()
            self.n = n

        def get(self, table, **p):
            if table == "quest_posts":
                return [{"id": str(i), "user_id": "a"} for i in range(self.n)]
            if table == "room_members":
                return [{"user_id": "a"}, {"user_id": "b"}]
            return []

    assert notify.notify_quest_posted(Settings(), Posts(1), "r", "a", "2026-10-30") == 1
    assert notify.notify_quest_posted(Settings(), Posts(2), "r", "a", "2026-10-30") == 0
    assert sent == [["b"]]
