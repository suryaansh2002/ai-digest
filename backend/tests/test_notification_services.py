import json
from datetime import UTC, datetime

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pocket_home.config import Settings
from pocket_home.services import notify, push
from pocket_home.services.supabase_admin import Admin


def test_first_photo_notifies_only_the_partner_without_photo_data(
    configured_settings: Settings, intercept_http, monkeypatch
):
    def handle(request):
        table = request.url.path.rsplit("/", 1)[-1]
        if request.method == "POST":
            return httpx.Response(201, request=request)  # the notification log
        # The poster's own posts, then (filtered by user_id in.(...)) whether the partner has posted: not yet.
        posts = (
            []
            if request.url.params.get("user_id", "").startswith("in.")
            else [{"id": "post-1"}]
        )
        rows = {
            "quest_posts": posts,
            "room_members": [{"user_id": "poster"}, {"user_id": "partner"}],
            "profiles": [{"display_name": "Ada"}],
            "push_subscriptions": [
                {
                    "id": "sub-1",
                    "user_id": "partner",
                    "endpoint": "https://push.example.test/1",
                    "p256dh": "key",
                    "auth": "auth",
                }
            ],
        }
        return httpx.Response(200, json=rows[table], request=request)

    requests = intercept_http(handle)
    sent = []
    configured_settings.vapid_private_key = "test-vapid-key"
    monkeypatch.setattr(push, "webpush", lambda **kw: sent.append(kw))
    result = notify.notify_quest_posted(
        configured_settings,
        Admin(configured_settings),
        "room-1",
        "poster",
        "2026-10-31",
    )
    assert result == 1
    subscription_query = next(
        r for r in requests if r.url.path.endswith("/push_subscriptions")
    )
    assert subscription_query.url.params["user_id"] == "in.(partner)"
    # The partner has not posted yet: the Feed would hide Ada's photo, so they are sent to Quests.
    assert json.loads(sent[0]["data"]) == {
        "title": "Ada posted today's photo",
        "body": "Post yours to see it.",
        "url": "/?tab=quests",
        "tag": "quest-posted",
    }
    assert sent[0]["ttl"] == 21600
    assert sent[0]["timeout"] == 8
    logged = next(r for r in requests if r.method == "POST")
    assert logged.url.path.endswith("/notification_log")
    assert json.loads(logged.content) == [
        {"kind": "quest-posted", "user_id": "partner", "status": "sent", "attempts": 1}
    ]


def test_a_room_without_a_partner_sends_nothing(
    configured_settings: Settings, intercept_http
):
    def handle(request):
        rows = (
            [{"user_id": "poster"}]
            if request.url.path.endswith("/room_members")
            else []
        )
        return httpx.Response(200, json=rows, request=request)

    requests = intercept_http(handle)
    assert (
        notify.notify_quest_posted(
            configured_settings, Admin(configured_settings), "room-1", "poster"
        )
        == 0
    )
    assert not any(r.url.path.endswith("/push_subscriptions") for r in requests)


def test_daily_reminders_follow_each_rooms_date_and_only_target_missing_posters(
    configured_settings: Settings, intercept_http, monkeypatch
):
    rooms = [
        {"id": "sg", "timezone": "Asia/Singapore", "last_reminder_date": None},
        {"id": "la", "timezone": "America/Los_Angeles", "last_reminder_date": None},
    ]
    patches = []

    def handle(request):
        table = request.url.path.rsplit("/", 1)[-1]
        if table == "rooms":
            if request.method == "PATCH":
                values = json.loads(request.content)
                rid = request.url.params["id"].removeprefix("eq.")
                room = next(r for r in rooms if r["id"] == rid)
                # PostgREST applies the claim filter and returns only the rows it changed.
                assert request.headers["prefer"] == "return=representation"
                assert request.url.params["or"] == (
                    f"(last_reminder_date.is.null,last_reminder_date.neq.{values['last_reminder_date']})"
                )
                if room["last_reminder_date"] == values["last_reminder_date"]:
                    return httpx.Response(200, json=[], request=request)
                room.update(values)
                patches.append((rid, values))
                return httpx.Response(200, json=[room], request=request)
            return httpx.Response(200, json=rooms, request=request)
        rid = request.url.params["room_id"].removeprefix("eq.")
        if table == "room_members":
            data = [{"user_id": u} for u in (["a", "b"] if rid == "sg" else ["c", "d"])]
        else:
            # Both houses are at their own 23:30 on 31 October, although it is already 1 November in UTC.
            assert request.url.params["quest_date"] == "eq.2026-10-31"
            data = [{"user_id": u} for u in (["a"] if rid == "sg" else ["c", "d"])]
        return httpx.Response(200, json=data, request=request)

    intercept_http(handle)
    targets = []
    monkeypatch.setattr(
        notify,
        "push_to_users",
        lambda _settings, _admin, ids, _payload: targets.append(ids) or len(ids),
    )
    # 15:30 UTC is 23:30 in Singapore (UTC+8) and 08:30 in Los Angeles: only Singapore is due.
    sg_time = datetime(2026, 10, 31, 15, 30, tzinfo=UTC)
    assert notify.run_daily_reminder(
        configured_settings, Admin(configured_settings), sg_time
    ) == {"rooms": 1, "sent": 1}
    assert targets == [["b"]]
    assert patches == [("sg", {"last_reminder_date": "2026-10-31"})]
    # 06:30 UTC on 1 November is 23:30 on 31 October in Los Angeles (UTC-7): now only Los Angeles is due,
    # and it uses its own date, not UTC's.
    la_time = datetime(2026, 11, 1, 6, 30, tzinfo=UTC)
    assert notify.run_daily_reminder(
        configured_settings, Admin(configured_settings), la_time
    ) == {"rooms": 1, "sent": 0}
    assert targets == [["b"], []]
    assert patches == [
        ("sg", {"last_reminder_date": "2026-10-31"}),
        ("la", {"last_reminder_date": "2026-10-31"}),
    ]
    # Calling again in the same hour sends nothing more.
    assert notify.run_daily_reminder(
        configured_settings, Admin(configured_settings), sg_time
    ) == {"rooms": 0, "sent": 0}
    assert targets == [["b"], []]


def test_a_job_that_loses_the_daily_claim_sends_nothing(
    configured_settings: Settings, intercept_http, monkeypatch
):
    # Another job claimed the room-day between our read (unclaimed) and our claim attempt.
    def handle(request):
        table = request.url.path.rsplit("/", 1)[-1]
        if table == "rooms" and request.method == "GET":
            return httpx.Response(
                200,
                json=[{"id": "r", "timezone": "UTC", "last_reminder_date": None}],
                request=request,
            )
        assert table == "rooms" and request.method == "PATCH", f"unexpected {table}"
        return httpx.Response(200, json=[], request=request)

    requests_seen = intercept_http(handle)
    monkeypatch.setattr(
        notify,
        "push_to_users",
        lambda *_: pytest.fail("a job that lost the claim must not send"),
    )
    now = datetime(2026, 10, 30, 23, 0, tzinfo=UTC)
    assert notify.run_daily_reminder(
        configured_settings, Admin(configured_settings), now
    ) == {"rooms": 0, "sent": 0}
    # It never even looked up members or posts.
    assert [r.method for r in requests_seen] == ["GET", "PATCH"]


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "UPDATE", "record": {"room_id": "room-1", "user_id": "poster"}},
        {"type": "INSERT", "record": {}},
    ],
)
def test_irrelevant_or_incomplete_webhooks_are_ignored(
    client: TestClient, configured_settings: Settings, payload
):
    response = client.post(
        "/v1/hooks/quest-posted",
        json=payload,
        headers={"x-webhook-secret": configured_settings.webhook_secret},
    )
    assert response.status_code == 200
    assert response.json() == {"queued": False}


def test_webhook_forwards_the_post_identity_and_date(
    client: TestClient, configured_settings: Settings, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        "pocket_home.routers.hooks.notify_quest_posted",
        lambda *args: calls.append(args) or 2,
    )
    response = client.post(
        "/v1/hooks/quest-posted",
        json={
            "type": "INSERT",
            "record": {
                "room_id": "room-1",
                "user_id": "poster",
                "quest_date": "2026-10-31",
            },
        },
        headers={"x-webhook-secret": configured_settings.webhook_secret},
    )
    assert response.json() == {"queued": True}
    assert calls[0][2:] == ("room-1", "poster", "2026-10-31")


def test_daily_job_contains_failures_without_logging_private_details(
    client: TestClient, configured_settings: Settings, monkeypatch, caplog
):
    def fail(*args):
        raise RuntimeError("private database or credential detail")

    monkeypatch.setattr("pocket_home.routers.jobs.run_daily_reminder", fail)
    response = client.post(
        "/v1/jobs/daily-reminder",
        headers={"x-webhook-secret": configured_settings.webhook_secret},
    )
    assert response.status_code == 200
    assert response.json() == {"rooms": 0, "sent": 0}
    assert "private database or credential detail" not in caplog.text


@pytest.mark.parametrize("record", [["invalid"], "invalid", 1, True, None])
def test_malformed_webhook_records_are_ignored_without_a_server_error(
    app: FastAPI, configured_settings: Settings, record
):
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/v1/hooks/quest-posted",
            json={"type": "INSERT", "record": record},
            headers={"x-webhook-secret": configured_settings.webhook_secret},
        )
    assert response.status_code == 200
    assert response.json() == {"queued": False}
