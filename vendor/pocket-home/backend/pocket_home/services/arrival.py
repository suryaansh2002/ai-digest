"""Tells a person's partner that they have just come home, at most once per cooldown (issue #98)."""
import logging
from datetime import UTC, datetime, timedelta

from ..config import Settings
from .notify import push_to_users
from .supabase_admin import Admin

log = logging.getLogger("pocket.push")


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def claim_arrival(admin: Admin, room_id: str, user_id: str, now: datetime, cooldown_minutes: int) -> bool:
    """Atomically takes this person's arrival slot. Only one concurrent caller gets True inside the cooldown.

    The slot is claimed before sending, so a crash afterwards loses one notification rather than sending two.
    """
    cutoff = _stamp(now - timedelta(minutes=cooldown_minutes))
    changed = admin.patch_returning(
        "room_members",
        {"last_arrival_notified_at": _stamp(now)},
        room_id=f"eq.{room_id}",
        user_id=f"eq.{user_id}",
        **{"or": f"(last_arrival_notified_at.is.null,last_arrival_notified_at.lt.{cutoff})"},
    )
    return bool(changed)


def arrival_body(name: str, area_name: str | None) -> str:
    where = f" in the {area_name}" if area_name else " home"
    return f"{name} is{where}. Come and say hi."


def notify_arrival(
    settings: Settings, admin: Admin, user_id: str, area_id: str | None, now: datetime | None = None
) -> dict:
    """Pushes "<name> is in the <area>" to the other member(s) of the caller's house, unless the caller has
    already announced themselves within the cooldown. The recipient and the wording are decided here, never by
    the client; the client only says which area it is in, and the name is read from the house's own areas."""
    now = now or datetime.now(UTC)
    memberships = admin.get("room_members", select="room_id", user_id=f"eq.{user_id}")
    if not memberships:
        return {"sent": 0, "reason": "no_house"}
    room_id = memberships[0]["room_id"]
    members = [m["user_id"] for m in admin.get("room_members", select="user_id", room_id=f"eq.{room_id}")]
    partner_ids = [m for m in members if m != user_id]
    if not partner_ids:
        return {"sent": 0, "reason": "no_partner"}  # checked before claiming, so it costs no cooldown
    if not claim_arrival(admin, room_id, user_id, now, settings.arrival_cooldown_minutes):
        return {"sent": 0, "reason": "cooldown"}
    names = admin.get("profiles", select="display_name", id=f"eq.{user_id}")
    name = names[0]["display_name"] if names else "Your partner"
    area_name = None
    if area_id:
        areas = admin.get("areas", select="name", id=f"eq.{area_id}", room_id=f"eq.{room_id}")
        area_name = areas[0]["name"] if areas else None
    payload = {"title": "Pocket Home", "body": arrival_body(name, area_name), "url": "/", "tag": "arrival"}
    sent = push_to_users(settings, admin, partner_ids, payload, kind="arrival", sender_id=user_id)
    return {"sent": sent, "reason": "sent"}
