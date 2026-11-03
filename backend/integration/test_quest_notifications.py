"""The photo notification against a real database: who is told what, and that every outcome is logged."""

from uuid import uuid4

import pytest

from pocket_home.config import Settings
from pocket_home.services import notify
from pocket_home.services.supabase_admin import Admin

pytestmark = pytest.mark.integration


@pytest.fixture
def both_subscribed(home, monkeypatch):
    settings = Settings(
        _env_file=None,
        supabase_url=home.stack.api_url,
        supabase_anon_key=home.stack.anon_key,
        supabase_service_role_key=home.stack.secret_key,
    )
    for actor in (home.owner, home.partner):
        response = home.stack.request(
            "POST",
            "/rest/v1/push_subscriptions",
            actor=actor,
            json={
                "user_id": actor.id,
                "endpoint": f"https://push.example.test/{uuid4().hex}",
                "p256dh": "local-key",
                "auth": "local-auth",
            },
        )
        assert response.status_code == 201
    sent: list[dict] = []
    monkeypatch.setattr(
        notify, "send_one", lambda _s, _sub, payload: sent.append(payload) or "sent"
    )
    return settings, sent


def logged(home):
    return home.stack.sql(
        "select kind, user_id::text, status, attempts from public.notification_log order by created_at"
    )


def test_a_partner_who_has_not_posted_is_sent_to_quests_and_the_send_is_logged(
    home, both_subscribed
):
    settings, sent = both_subscribed
    assert home.post(home.owner).status_code == 201
    assert (
        notify.notify_quest_posted(
            settings, Admin(settings), home.room["id"], home.owner.id, home.today()
        )
        == 1
    )
    assert (
        sent[0]["url"] == "/?tab=quests" and sent[0]["body"] == "Post yours to see it."
    )
    assert logged(home) == [("quest-posted", home.partner.id, "sent", 1)]


def test_a_partner_who_has_posted_is_sent_to_the_feed(home, both_subscribed):
    settings, sent = both_subscribed
    assert home.post(home.partner).status_code == 201
    assert home.post(home.owner).status_code == 201
    notify.notify_quest_posted(
        settings, Admin(settings), home.room["id"], home.owner.id, home.today()
    )
    assert sent[0]["url"] == "/?tab=feed" and sent[0]["body"] == "Come and see."


def test_a_second_photo_the_same_day_sends_nothing(home, both_subscribed):
    settings, sent = both_subscribed
    assert home.post(home.owner).status_code == 201
    assert home.post(home.owner).status_code == 201
    assert (
        notify.notify_quest_posted(
            settings, Admin(settings), home.room["id"], home.owner.id, home.today()
        )
        == 0
    )
    assert sent == [] and logged(home) == []


def test_someone_without_a_subscription_is_logged(home, both_subscribed):
    settings, _ = both_subscribed
    home.stack.sql(
        "delete from public.push_subscriptions where user_id=%s", (home.partner.id,)
    )
    assert home.post(home.owner).status_code == 201
    assert (
        notify.notify_quest_posted(
            settings, Admin(settings), home.room["id"], home.owner.id, home.today()
        )
        == 0
    )
    assert logged(home) == [("quest-posted", home.partner.id, "no_subscription", 0)]


def test_signed_in_people_cannot_read_or_write_the_log(home, both_subscribed):
    for actor in (home.owner, home.partner):
        read = home.stack.request("GET", "/rest/v1/notification_log", actor=actor)
        assert read.status_code in (401, 403), read.text
        write = home.stack.request(
            "POST",
            "/rest/v1/notification_log",
            actor=actor,
            json={"kind": "x", "user_id": actor.id, "status": "sent"},
        )
        assert write.status_code in (401, 403), write.text


def test_a_new_post_can_carry_a_feed_image_through_the_real_api(home):
    day = home.today()
    base = f"{home.room['id']}/{home.owner.id}/{day}-{uuid4()}"
    response = home.stack.request(
        "POST",
        "/rest/v1/quest_posts",
        actor=home.owner,
        json={
            "room_id": home.room["id"],
            "user_id": home.owner.id,
            "quest_date": day,
            "photo_path": f"{base}.jpg",
            "feed_path": f"{base}-feed.jpg",
            "thumb_path": f"{base}-thumb.jpg",
        },
    )
    assert response.status_code == 201, response.text
    row = home.stack.request(
        "GET",
        f"/rest/v1/quest_posts?id=eq.{home.stack.sql('select id from public.quest_posts')[0][0]}",
        actor=home.partner,
    )
    assert row.json()[0]["feed_path"] == f"{base}-feed.jpg"
