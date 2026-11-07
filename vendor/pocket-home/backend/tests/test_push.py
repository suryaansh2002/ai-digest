from datetime import UTC, datetime

import pytest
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
    now = datetime(
        2026, 10, 30, 23, 10, tzinfo=UTC
    )  # inside the room's reminder hour (23:00 UTC)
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
        notify,
        "push_to_users",
        lambda s, a, ids, payload, **kw: sent.append(ids) or len(ids),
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


def test_reminder_only_goes_out_during_the_reminder_hour_in_the_rooms_own_zone():
    hour = notify.is_reminder_hour
    # 23:00 to 23:59 local time, nothing either side of it.
    assert not hour("UTC", 23, datetime(2026, 10, 30, 22, 59, tzinfo=UTC))
    assert hour("UTC", 23, datetime(2026, 10, 30, 23, 0, tzinfo=UTC))
    assert hour("UTC", 23, datetime(2026, 10, 30, 23, 59, tzinfo=UTC))
    assert not hour("UTC", 23, datetime(2026, 10, 31, 0, 0, tzinfo=UTC))
    # Singapore is UTC+8: 15:30 UTC is 23:30 there, and 23:30 UTC is already the next morning.
    assert hour("Asia/Singapore", 23, datetime(2026, 10, 30, 15, 30, tzinfo=UTC))
    assert not hour("Asia/Singapore", 23, datetime(2026, 10, 30, 23, 30, tzinfo=UTC))
    # The hour is a setting.
    assert hour("UTC", 21, datetime(2026, 10, 30, 21, 5, tzinfo=UTC))


def test_reminder_hour_follows_daylight_saving():
    # New York springs forward on 8 March 2026: 23:30 local is 03:30 UTC the next day (EDT, UTC-4), not 04:30.
    assert notify.is_reminder_hour(
        "America/New_York", 23, datetime(2026, 3, 9, 3, 30, tzinfo=UTC)
    )
    assert not notify.is_reminder_hour(
        "America/New_York", 23, datetime(2026, 3, 9, 4, 30, tzinfo=UTC)
    )
    # ...and falls back on 1 November 2026: 23:30 local is then 04:30 UTC (EST, UTC-5).
    assert notify.is_reminder_hour(
        "America/New_York", 23, datetime(2026, 11, 2, 4, 30, tzinfo=UTC)
    )
    assert not notify.is_reminder_hour(
        "America/New_York", 23, datetime(2026, 11, 2, 3, 30, tzinfo=UTC)
    )


def test_nothing_is_read_or_sent_outside_the_reminder_hour(monkeypatch):
    monkeypatch.setattr(
        notify,
        "push_to_users",
        lambda *a: (_ for _ in ()).throw(AssertionError("must not send")),
    )
    admin = FakeAdmin(last="2026-10-29")
    for hour in (0, 12, 19, 22):
        now = datetime(2026, 10, 30, hour, 30, tzinfo=UTC)
        assert notify.run_daily_reminder(Settings(), admin, now) == {
            "rooms": 0,
            "sent": 0,
        }
    assert (
        admin.patched == []
    )  # not even a claim, so the day is still available at 23:00


def test_repeated_runs_inside_the_hour_remind_once(monkeypatch):
    sent_to = []
    monkeypatch.setattr(
        notify,
        "push_to_users",
        lambda s, a, ids, payload: sent_to.append(ids) or len(ids),
    )

    class Stateful(FakeAdmin):
        def patch_returning(self, table, body, **p):
            self.patched.append((table, body))
            self.last = body["last_reminder_date"]
            return [{"id": "r1"}]

    admin = Stateful(last="2026-10-29")
    results = [
        notify.run_daily_reminder(
            Settings(), admin, datetime(2026, 10, 30, 23, minute, tzinfo=UTC)
        )
        for minute in (0, 15, 30, 45)
    ]
    assert results == [{"rooms": 1, "sent": 1}] + [{"rooms": 0, "sent": 0}] * 3
    assert sent_to == [["b"]]
    # The next evening is a new day.
    admin.last = "2026-10-30"
    assert notify.run_daily_reminder(
        Settings(), admin, datetime(2026, 10, 31, 23, 0, tzinfo=UTC)
    ) == {"rooms": 1, "sent": 1}


def test_a_custom_reminder_hour_is_used_and_validated(monkeypatch):
    sent_to = []
    monkeypatch.setattr(
        notify,
        "push_to_users",
        lambda s, a, ids, payload: sent_to.append(ids) or len(ids),
    )
    assert Settings().reminder_hour == 23
    monkeypatch.setenv("POCKET_REMINDER_HOUR", "21")
    settings = Settings()
    assert settings.reminder_hour == 21
    admin = FakeAdmin(last="2026-10-29")
    assert notify.run_daily_reminder(
        settings, admin, datetime(2026, 10, 30, 23, 0, tzinfo=UTC)
    ) == {
        "rooms": 0,
        "sent": 0,
    }
    assert notify.run_daily_reminder(
        settings, admin, datetime(2026, 10, 30, 21, 0, tzinfo=UTC)
    ) == {
        "rooms": 1,
        "sent": 1,
    }
    for bad in ("24", "-1", "noon"):
        monkeypatch.setenv("POCKET_REMINDER_HOUR", bad)
        with pytest.raises(ValueError):
            Settings()
