import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.services import notify

SECRET = "test-webhook-secret"


class FakeAdmin:
    """Records what the service writes; answers the few reads it makes."""

    def __init__(self, subscriptions=None, members=None, posted=None, fail_log=False):
        self.subscriptions = (
            [
                {
                    "id": "s1",
                    "user_id": "partner",
                    "endpoint": "https://p.example.test/1",
                    "p256dh": "k",
                    "auth": "a",
                }
            ]
            if subscriptions is None
            else subscriptions
        )
        self.members = members or [{"user_id": "poster"}, {"user_id": "partner"}]
        self.posted = posted or []  # user ids that have posted today
        self.fail_log = fail_log
        self.logged: list[dict] = []
        self.history: list[dict] = []
        self.deleted: list[str] = []

    def get(self, table, **params):
        if table == "push_subscriptions":
            wanted = (
                params.get("user_id", "")
                .removeprefix("in.(")
                .removesuffix(")")
                .split(",")
            )
            return [sub for sub in self.subscriptions if sub["user_id"] in wanted]
        if table == "room_members":
            return self.members
        if table == "profiles":
            return [{"display_name": "Ada"}]
        if table == "quest_posts":
            if params.get("user_id", "").startswith("in."):
                return [{"user_id": u} for u in self.posted]
            return [{"id": "p1"}]
        return []

    def insert(self, table, rows):
        if self.fail_log:
            raise RuntimeError("log table unavailable")
        if table == "notification_history":
            self.history += rows
            return
        assert table == "notification_log"
        self.logged += rows

    def delete(self, table, **params):
        self.deleted.append(params["id"])


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(notify, "RETRY_DELAY_SECONDS", 0)


@pytest.fixture
def sends(monkeypatch):
    """Scripts the push service: each call pops the next result."""
    results: list[str] = []
    calls: list[dict] = []

    def send_one(settings, sub, payload):
        calls.append(payload)
        return results.pop(0) if results else "sent"

    monkeypatch.setattr(notify, "send_one", send_one)
    return results, calls


def push(admin, *, user_ids=("partner",), payload=None):
    return notify.push_to_users(
        Settings(), admin, list(user_ids), payload or {"tag": "t", "body": "b"}
    )


def test_a_failed_send_is_retried_once_and_logged_with_both_attempts(sends):
    results, calls = sends
    results[:] = ["failed", "sent"]
    admin = FakeAdmin()
    assert push(admin) == 1
    assert len(calls) == 2
    assert admin.logged == [
        {"kind": "t", "user_id": "partner", "status": "sent", "attempts": 2}
    ]


def test_two_failures_give_up_and_say_so(sends):
    results, calls = sends
    results[:] = ["failed", "failed"]
    admin = FakeAdmin()
    assert push(admin) == 0
    assert len(calls) == 2
    assert admin.logged[0]["status"] == "failed" and admin.logged[0]["attempts"] == 2


def test_a_dropped_subscription_is_removed_without_a_retry(sends):
    results, calls = sends
    results[:] = ["gone"]
    admin = FakeAdmin()
    assert push(admin) == 0
    assert len(calls) == 1
    assert admin.deleted == ["eq.s1"]
    assert admin.logged[0]["status"] == "gone"


def test_a_person_with_no_subscription_is_logged_not_ignored(sends):
    _, calls = sends
    admin = FakeAdmin(subscriptions=[])
    assert push(admin) == 0
    assert calls == []
    assert admin.logged == [
        {"kind": "t", "user_id": "partner", "status": "no_subscription", "attempts": 0}
    ]


def test_the_kind_comes_from_the_tag_unless_given(sends):
    admin = FakeAdmin()
    notify.push_to_users(
        Settings(), admin, ["partner"], {"tag": "nudge"}, kind="custom"
    )
    assert admin.logged[0]["kind"] == "custom"


def test_a_log_failure_never_breaks_the_notification(sends):
    admin = FakeAdmin(fail_log=True)
    assert push(admin) == 1


def test_someone_who_has_not_posted_is_sent_to_quests_with_wording_that_says_so(sends):
    _, calls = sends
    admin = FakeAdmin(posted=[])
    assert (
        notify.notify_quest_posted(Settings(), admin, "room", "poster", "2026-11-03")
        == 1
    )
    assert calls == [
        {
            "title": "Ada posted today's photo",
            "body": "Post yours to see it.",
            "url": "/?tab=quests",
            "tag": "quest-posted",
        }
    ]


def test_someone_who_has_posted_is_sent_to_the_feed(sends):
    _, calls = sends
    admin = FakeAdmin(posted=["partner"])
    assert (
        notify.notify_quest_posted(Settings(), admin, "room", "poster", "2026-11-03")
        == 1
    )
    assert calls == [
        {
            "title": "Ada posted today's photo",
            "body": "Come and see.",
            "url": "/?tab=feed",
            "tag": "quest-posted",
        }
    ]


def test_each_person_gets_the_wording_that_fits_them(sends):
    _, calls = sends
    admin = FakeAdmin(
        members=[{"user_id": "poster"}, {"user_id": "a"}, {"user_id": "b"}],
        subscriptions=[
            {
                "id": "s1",
                "user_id": "a",
                "endpoint": "https://p.example.test/1",
                "p256dh": "k",
                "auth": "x",
            },
            {
                "id": "s2",
                "user_id": "b",
                "endpoint": "https://p.example.test/2",
                "p256dh": "k",
                "auth": "x",
            },
        ],
        posted=["a"],
    )
    assert (
        notify.notify_quest_posted(Settings(), admin, "room", "poster", "2026-11-03")
        == 2
    )
    assert {c["body"] for c in calls} == {"Come and see.", "Post yours to see it."}


def test_without_a_date_the_original_wording_is_kept(sends):
    _, calls = sends
    admin = FakeAdmin()
    notify.notify_quest_posted(Settings(), admin, "room", "poster", None)
    assert (
        calls[0]["body"] == "Come and see, and add yours."
        and calls[0]["url"] == "/?tab=feed"
    )


def test_the_webhook_answers_before_the_slow_work_and_the_work_still_runs(
    app, client: TestClient, configured_settings, monkeypatch
):
    ran = []
    monkeypatch.setattr(
        "pocket_home.routers.hooks.notify_quest_posted", lambda *a: ran.append(a) or 1
    )
    body = {
        "type": "INSERT",
        "record": {"room_id": "room", "user_id": "poster", "quest_date": "2026-11-03"},
    }
    response = client.post(
        "/v1/hooks/quest-posted", json=body, headers={"x-webhook-secret": SECRET}
    )
    assert (response.status_code, response.json()) == (200, {"queued": True})
    assert ran and ran[0][2:] == ("room", "poster", "2026-11-03")


def test_a_failing_background_send_is_logged_without_private_detail(
    client: TestClient, configured_settings, monkeypatch, caplog
):
    def boom(*a):
        raise RuntimeError("secret database detail")

    monkeypatch.setattr("pocket_home.routers.hooks.notify_quest_posted", boom)
    body = {"type": "INSERT", "record": {"room_id": "room", "user_id": "poster"}}
    response = client.post(
        "/v1/hooks/quest-posted", json=body, headers={"x-webhook-secret": SECRET}
    )
    assert response.json() == {"queued": True}
    assert "secret database detail" not in caplog.text
    assert "quest-posted notification failed" in caplog.text


def test_history_keeps_the_words_the_sender_and_the_outcome_for_each_person(sends):
    results, _ = sends
    results[:] = ["sent"]
    admin = FakeAdmin()
    notify.push_to_users(
        Settings(),
        admin,
        ["partner"],
        {"title": "Pocket Home", "body": "Ada misses you.", "tag": "nudge"},
        sender_id="poster",
        key="miss",
    )
    assert admin.history == [
        {
            "recipient_id": "partner",
            "sender_id": "poster",
            "kind": "nudge",
            "key": "miss",
            "title": "Pocket Home",
            "body": "Ada misses you.",
            "status": "sent",
        }
    ]


def test_history_says_when_nothing_could_be_delivered(sends):
    results, _ = sends
    results[:] = ["failed", "failed"]
    failed = FakeAdmin()
    push(failed)
    assert failed.history[0]["status"] == "failed"
    nobody = FakeAdmin(subscriptions=[])
    push(nobody)
    assert nobody.history[0]["status"] == "no_subscription"
    assert nobody.history[0]["sender_id"] is None  # a message from the app itself


def test_one_working_device_is_enough_to_call_it_sent(sends):
    results, _ = sends
    results[:] = ["gone", "sent"]
    two = [
        {
            "id": f"s{i}",
            "user_id": "partner",
            "endpoint": "e",
            "p256dh": "k",
            "auth": "a",
        }
        for i in (1, 2)
    ]
    admin = FakeAdmin(subscriptions=two)
    push(admin)
    assert [row["status"] for row in admin.history] == ["sent"]


def test_a_history_failure_never_breaks_the_notification(sends):
    admin = FakeAdmin()
    original = admin.insert

    def insert(table, rows):
        if table == "notification_history":
            raise RuntimeError("history table unavailable")
        original(table, rows)

    admin.insert = insert
    assert push(admin) == 1
    assert admin.logged  # the delivery log is still written
