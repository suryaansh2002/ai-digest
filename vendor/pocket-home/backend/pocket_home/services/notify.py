"""The notifications Pocket Home sends, built on push.py + supabase_admin.py."""
import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from ..config import Settings
from .push import Subscription, send_one
from .supabase_admin import Admin

log = logging.getLogger("pocket.push")

# A push service that fails once is usually fine a moment later; one retry, then give up.
RETRY_DELAY_SECONDS = 1.0


def local_date(tz: str, now: datetime | None = None) -> str:
    return (now or datetime.now(ZoneInfo("UTC"))).astimezone(ZoneInfo(tz)).date().isoformat()


def who_needs_reminder(member_ids: list[str], posted_ids: set[str]) -> list[str]:
    return [m for m in member_ids if m not in posted_ids]


def _in(ids: list[str]) -> str:
    return "in.(" + ",".join(ids) + ")"


def _record(admin: Admin, rows: list[dict]) -> None:
    """Writes the outcome of each send. Best effort: a notification must never fail because logging did."""
    if not rows:
        return
    try:
        admin.insert("notification_log", rows)
    except Exception:  # noqa: BLE001
        log.warning("could not write the notification log")


def _history_status(results: list[str]) -> str:
    """One status for a person from the outcome of each of their devices."""
    if not results:
        return "no_subscription"
    return "sent" if "sent" in results else "failed"


def _record_history(admin: Admin, user_ids: list[str], payload: dict, kind: str, sender_id: str | None, key: str | None, outcomes: list[dict]) -> None:
    """Writes what each person was sent, in words, for the in-app history. Best effort, like the log."""
    rows = []
    for uid in user_ids:
        results = [o["status"] for o in outcomes if o["user_id"] == uid and o["status"] != "no_subscription"]
        rows.append(
            {
                "recipient_id": uid,
                "sender_id": sender_id,
                "kind": kind,
                "key": key,
                "title": str(payload.get("title", "Pocket Home")),
                "body": str(payload.get("body", "")),
                "status": _history_status(results),
            }
        )
    try:
        admin.insert("notification_history", rows)
    except Exception:  # noqa: BLE001
        log.warning("could not write the notification history")


def push_to_users(
    settings: Settings,
    admin: Admin,
    user_ids: list[str],
    payload: dict,
    kind: str | None = None,
    sender_id: str | None = None,
    key: str | None = None,
) -> int:
    """Sends to every subscription of the given users, pruning dead ones, and records each outcome.

    A send that fails is retried once. Returns how many were sent.
    """
    if not user_ids:
        return 0
    kind = kind or str(payload.get("tag", "push"))
    rows = admin.get("push_subscriptions", select="id,user_id,endpoint,p256dh,auth", user_id=_in(user_ids))
    sent = 0
    outcomes: list[dict] = []
    for row in rows:
        sub = Subscription(row["id"], row["endpoint"], row["p256dh"], row["auth"])
        result = send_one(settings, sub, payload)
        attempts = 1
        if result == "failed":
            time.sleep(RETRY_DELAY_SECONDS)
            result = send_one(settings, sub, payload)
            attempts = 2
        if result == "sent":
            sent += 1
        elif result == "gone":
            admin.delete("push_subscriptions", id=f"eq.{row['id']}")
        if row.get("user_id"):
            outcomes.append({"kind": kind, "user_id": row["user_id"], "status": result, "attempts": attempts})
    subscribed = {row.get("user_id") for row in rows}
    outcomes += [{"kind": kind, "user_id": uid, "status": "no_subscription", "attempts": 0} for uid in user_ids if uid not in subscribed]
    _record(admin, outcomes)
    _record_history(admin, user_ids, payload, kind, sender_id, key, outcomes)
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
    title = f"{name} posted today's photo"
    if not quest_date or not partner_ids:
        # Without the day we can't tell who has posted: keep the original wording.
        payload = {"title": title, "body": "Come and see, and add yours.", "url": "/?tab=feed", "tag": "quest-posted"}
        return push_to_users(settings, admin, partner_ids, payload, sender_id=poster_id)
    # The Feed hides today's photo from someone who hasn't posted yet, so they are sent to the Quests tab
    # (where they can post) with wording that says so; people who have posted go to the Feed.
    posted = {
        p["user_id"]
        for p in admin.get("quest_posts", select="user_id", room_id=f"eq.{room_id}", quest_date=f"eq.{quest_date}", user_id=_in(partner_ids))
    }
    sent = 0
    seen = [uid for uid in partner_ids if uid in posted]
    waiting = [uid for uid in partner_ids if uid not in posted]
    if seen:
        sent += push_to_users(settings, admin, seen, {"title": title, "body": "Come and see.", "url": "/?tab=feed", "tag": "quest-posted"}, sender_id=poster_id)
    if waiting:
        sent += push_to_users(settings, admin, waiting, {"title": title, "body": "Post yours to see it.", "url": "/?tab=quests", "tag": "quest-posted"}, sender_id=poster_id)
    return sent


# Preset nudges: the client sends only a key, so it can never choose the wording or the recipient.
NUDGES: dict[str, str] = {
    "thinking": "{name} is thinking of you.",
    "miss": "{name} misses you.",
    "hug": "{name} sent you a hug.",
    "kiss": "{name} sent you a kiss.",
    "love": "{name} loves you.",
    "cheer": "{name} says you've got this.",
    "water": "{name} says drink some water.",
    "photo": "{name} is waiting for your photo today.",
    "morning": "{name} says good morning.",
    "night": "{name} says goodnight.",
}
# Where tapping the notification lands. Anything not listed opens the room.
NUDGE_URLS: dict[str, str] = {"photo": "/?tab=quests"}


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
        "url": NUDGE_URLS.get(kind, "/"),
        "tag": "nudge",
    }
    return push_to_users(settings, admin, partner_ids, payload, sender_id=sender_id, key=kind)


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


def is_reminder_hour(tz: str, hour: int, now: datetime | None = None) -> bool:
    """True during the given local hour (for example 23:00 to 23:59) in a house's own time zone."""
    return (now or datetime.now(ZoneInfo("UTC"))).astimezone(ZoneInfo(tz)).hour == hour


def run_daily_reminder(settings: Settings, admin: Admin, now: datetime | None = None) -> dict:
    """Reminds everyone who has not posted today, once per house per local day.

    The scheduler calls this every few minutes. A house is only acted on during its own reminder hour
    (default 23:00 to 23:59 local time), so several attempts fall inside that hour: if one call fails
    before the claim (a cold start, a timeout), a later one still sends it, and the claim below keeps it
    to a single reminder.
    """
    sent = rooms_done = 0
    for room in admin.get("rooms", select="id,timezone,last_reminder_date"):
        if not is_reminder_hour(room["timezone"], settings.reminder_hour, now):
            continue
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
            "body": "Take a photo before the day ends and keep your streak going.",
            "url": "/?tab=quests",
            "tag": "daily-reminder",
        }
        sent += push_to_users(settings, admin, todo, payload)
        rooms_done += 1
    return {"rooms": rooms_done, "sent": sent}
