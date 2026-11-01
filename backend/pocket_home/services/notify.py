"""The two notifications Pocket Home sends, built on push.py + supabase_admin.py."""
from datetime import datetime
from zoneinfo import ZoneInfo

from ..config import Settings
from .push import Subscription, send_one
from .supabase_admin import Admin


def local_date(tz: str, now: datetime | None = None) -> str:
    return (now or datetime.now(ZoneInfo("UTC"))).astimezone(ZoneInfo(tz)).date().isoformat()


def who_needs_reminder(member_ids: list[str], posted_ids: set[str]) -> list[str]:
    return [m for m in member_ids if m not in posted_ids]


def _in(ids: list[str]) -> str:
    return "in.(" + ",".join(ids) + ")"


def push_to_users(settings: Settings, admin: Admin, user_ids: list[str], payload: dict) -> int:
    """Sends to every subscription of the given users, pruning dead ones. Returns how many were sent."""
    if not user_ids:
        return 0
    rows = admin.get("push_subscriptions", select="id,endpoint,p256dh,auth", user_id=_in(user_ids))
    sent = 0
    for row in rows:
        result = send_one(settings, Subscription(row["id"], row["endpoint"], row["p256dh"], row["auth"]), payload)
        if result == "sent":
            sent += 1
        elif result == "gone":
            admin.delete("push_subscriptions", id=f"eq.{row['id']}")
    return sent


def notify_quest_posted(settings: Settings, admin: Admin, room_id: str, poster_id: str, quest_date: str | None = None) -> int:
    # Only the first photo of the day notifies; extras would be spam.
    if quest_date:
        today = admin.get("quest_posts", select="id", room_id=f"eq.{room_id}", user_id=f"eq.{poster_id}", quest_date=f"eq.{quest_date}")
        if len(today) > 1:
            return 0
    members = [m["user_id"] for m in admin.get("room_members", select="user_id", room_id=f"eq.{room_id}")]
    partner_ids = [m for m in members if m != poster_id]
    names = admin.get("profiles", select="display_name", id=f"eq.{poster_id}")
    name = names[0]["display_name"] if names else "Your partner"
    payload = {
        "title": f"{name} posted today's photo",
        "body": "Come and see, and add yours.",
        "url": "/?tab=feed",
        "tag": "quest-posted",
    }
    return push_to_users(settings, admin, partner_ids, payload)


# Preset nudges: the client sends only a key, so it can never choose the wording or the recipient.
NUDGES: dict[str, str] = {
    "thinking": "{name} is thinking of you.",
    "miss": "{name} misses you.",
    "hug": "{name} sent you a hug.",
    "cheer": "{name} says you've got this.",
}


def notify_nudge(settings: Settings, admin: Admin, sender_id: str, kind: str) -> int:
    """Pushes a preset nudge from `sender_id` to the other member(s) of their room. Returns how many were sent."""
    memberships = admin.get("room_members", select="room_id", user_id=f"eq.{sender_id}")
    if not memberships:
        return 0
    room_id = memberships[0]["room_id"]
    members = [m["user_id"] for m in admin.get("room_members", select="user_id", room_id=f"eq.{room_id}")]
    partner_ids = [m for m in members if m != sender_id]
    names = admin.get("profiles", select="display_name", id=f"eq.{sender_id}")
    name = names[0]["display_name"] if names else "Your partner"
    payload = {
        "title": "Pocket Home",
        "body": NUDGES[kind].format(name=name),
        "url": "/",
        "tag": "nudge",
    }
    return push_to_users(settings, admin, partner_ids, payload)


def claim_reminder_day(admin: Admin, room_id: str, today: str) -> bool:
    """Atomically marks today's reminder as taken. Only one concurrent job gets True for a room-day.

    The date is claimed before sending, so a crash after the claim loses that day's reminder rather
    than sending it twice; for a daily nudge, missing one is the better failure.
    """
    changed = admin.patch_returning(
        "rooms",
        {"last_reminder_date": today},
        id=f"eq.{room_id}",
        **{"or": f"(last_reminder_date.is.null,last_reminder_date.neq.{today})"},
    )
    return bool(changed)


def run_daily_reminder(settings: Settings, admin: Admin, now: datetime | None = None) -> dict:
    sent = rooms_done = 0
    for room in admin.get("rooms", select="id,timezone,last_reminder_date"):
        today = local_date(room["timezone"], now)
        if room["last_reminder_date"] == today:
            continue
        if not claim_reminder_day(admin, room["id"], today):
            continue  # another job claimed this room-day between our read and now
        members = [m["user_id"] for m in admin.get("room_members", select="user_id", room_id=f"eq.{room['id']}")]
        posts = admin.get("quest_posts", select="user_id", room_id=f"eq.{room['id']}", quest_date=f"eq.{today}")
        todo = who_needs_reminder(members, {p["user_id"] for p in posts})
        payload = {
            "title": "Today's quest is waiting",
            "body": "Take a photo and keep your streak going.",
            "url": "/?tab=quests",
            "tag": "daily-reminder",
        }
        sent += push_to_users(settings, admin, todo, payload)
        rooms_done += 1
    return {"rooms": rooms_done, "sent": sent}
