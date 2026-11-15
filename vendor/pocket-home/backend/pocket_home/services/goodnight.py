"""Tells a person's partner that they have just gone to bed, at most once per cooldown (issue #23)."""
import logging
from datetime import UTC, datetime, timedelta

from ..config import Settings
from .arrival import _stamp
from .notify import push_to_users
from .supabase_admin import Admin

log = logging.getLogger("pocket.push")


def claim_goodnight(admin: Admin, room_id: str, user_id: str, now: datetime, cooldown_minutes: int) -> bool:
    """Atomically takes this person's goodnight slot. Only one concurrent caller gets True inside the cooldown.

    The slot is claimed before sending, so a crash afterwards loses one notification rather than sending two.
    """
    cutoff = _stamp(now - timedelta(minutes=cooldown_minutes))
    changed = admin.patch_returning(
        "room_members",
        {"last_goodnight_notified_at": _stamp(now)},
        room_id=f"eq.{room_id}",
        user_id=f"eq.{user_id}",
        **{"or": f"(last_goodnight_notified_at.is.null,last_goodnight_notified_at.lt.{cutoff})"},
    )
    return bool(changed)


def goodnight_body(name: str) -> str:
    return f"{name} went to bed."


def notify_goodnight(settings: Settings, admin: Admin, user_id: str, now: datetime | None = None) -> dict:
    """Pushes "<name> went to bed" to the other member(s) of the caller's house, unless the caller has already
    sent one within the cooldown. The recipient and the wording are decided here, never by the client; the client
    only says that it went to sleep. A partner with no subscription is skipped (and recorded as such)."""
    now = now or datetime.now(UTC)
    memberships = admin.get("room_members", select="room_id", user_id=f"eq.{user_id}")
    if not memberships:
        return {"sent": 0, "reason": "no_house"}
    room_id = memberships[0]["room_id"]
    members = [m["user_id"] for m in admin.get("room_members", select="user_id", room_id=f"eq.{room_id}")]
    partner_ids = [m for m in members if m != user_id]
    if not partner_ids:
        return {"sent": 0, "reason": "no_partner"}  # checked before claiming, so it costs no cooldown
    if not claim_goodnight(admin, room_id, user_id, now, settings.goodnight_cooldown_minutes):
        return {"sent": 0, "reason": "cooldown"}
    names = admin.get("profiles", select="display_name", id=f"eq.{user_id}")
    name = names[0]["display_name"] if names else "Your partner"
    payload = {"title": "Pocket Home", "body": goodnight_body(name), "url": "/", "tag": "goodnight"}
    sent = push_to_users(settings, admin, partner_ids, payload, kind="goodnight", sender_id=user_id)
    return {"sent": sent, "reason": "sent"}
