"""Automatic notifications: random fun messages, and the state-based hungry-pet push.

Rate limits, quiet hours per timezone and per-type opt-out are deliberately not built yet.
"""
import random
from datetime import UTC, datetime
from string import Formatter

from ..config import Settings
from .notify import push_to_users
from .supabase_admin import Admin

# Keep in step with src/game/pets.ts (DECAY_PER_HOUR and moodFor).
DECAY_PER_HOUR = 4
HUNGRY_BELOW = 30

# Chance that a room gets a fun message on a given run. The job runs hourly, so this is roughly one
# message every few hours, at no fixed time.
FUN_CHANCE = 0.25

# key -> text. Add freely: {pet} and {partner} are filled from the database, and messages that need
# one are only chosen when it exists. Warm, never guilt-tripping.
FUN_MESSAGES: dict[str, str] = {
    "pet_misses": "{pet} misses you! Come say hi.",
    "pet_door": "{pet} has been waiting by the door.",
    "pet_bedroom": "{pet} is curled up in the bedroom, thinking of you.",
    "quiet_house": "Your house feels quiet without you.",
    "partner_redecorated": "{partner} just redecorated. Come take a look!",
    "pet_shiny": "{pet} found something shiny in the garden.",
    "pet_play": "Psst: {pet} wants to play.",
    "photo_day": "It's a good day to post a photo.",
    "partner_thinking": "{partner} is probably thinking about you right now.",
    "pet_spin": "{pet} did a little spin just for you.",
    "streak_hello": "Your streak says hello.",
    "someone_misses": "Someone is missing you. Guess who.",
}


def _fields(template: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(template) if name}


def pick_message(last_key: str | None, has_pet: bool, has_partner: bool, rng: random.Random) -> str:
    """A random usable message key that differs from the previous one."""
    available = {"pet": has_pet, "partner": has_partner}
    usable = [
        key
        for key, text in FUN_MESSAGES.items()
        if all(available[field] for field in _fields(text)) and key != last_key
    ]
    return rng.choice(usable)


def current_fullness(fullness: int, last_fed_at: str, now: datetime) -> int:
    """Same arithmetic as currentFullness in src/game/pets.ts."""
    fed = datetime.fromisoformat(last_fed_at)
    hours = max(0.0, (now - fed).total_seconds() / 3600)
    return max(0, fullness - int(hours * DECAY_PER_HOUR))


def is_hungry(fullness: int, last_fed_at: str, now: datetime) -> bool:
    return current_fullness(fullness, last_fed_at, now) < HUNGRY_BELOW


def run_fun_nudges(
    settings: Settings, admin: Admin, rng: random.Random | None = None, chance: float = FUN_CHANCE
) -> dict:
    rng = rng or random.Random()
    sent = rooms_done = 0
    for room in admin.get("rooms", select="id"):
        if rng.random() >= chance:
            continue
        members = admin.get("room_members", select="user_id,last_fun_message", room_id=f"eq.{room['id']}")
        if not members:
            continue
        pets = admin.get("pets", select="name", room_id=f"eq.{room['id']}")
        recipient = rng.choice(members)
        partner_id = next((m["user_id"] for m in members if m["user_id"] != recipient["user_id"]), None)
        names = admin.get("profiles", select="display_name", id=f"eq.{partner_id}") if partner_id else []
        partner = names[0]["display_name"] if names else ""
        key = pick_message(recipient["last_fun_message"], bool(pets), bool(partner), rng)
        text = FUN_MESSAGES[key]
        body = text.format(pet=rng.choice(pets)["name"] if pets else "", partner=partner)
        # Record before sending, like the daily reminder: a crash loses one message, never repeats it.
        admin.patch(
            "room_members",
            {"last_fun_message": key},
            room_id=f"eq.{room['id']}",
            user_id=f"eq.{recipient['user_id']}",
        )
        sent += push_to_users(
            settings, admin, [recipient["user_id"]], {"title": "Pocket Home", "body": body, "url": "/", "tag": "fun"}
        )
        rooms_done += 1
    return {"rooms": rooms_done, "sent": sent}


_COUNT_WORDS = {2: "Two", 3: "Three", 4: "Four", 5: "Five"}


def hungry_payload(names: list[str]) -> dict:
    if len(names) == 1:
        body = f"{names[0]} is getting a little hungry. A snack would be lovely."
    else:
        count = _COUNT_WORDS.get(len(names), str(len(names)))
        body = f"{count} of your pets are getting hungry. A snack would be lovely."
    return {"title": "A little hungry", "body": body, "url": "/?tab=pets", "tag": "pet-hungry"}


def run_hungry_pets(settings: Settings, admin: Admin, now: datetime | None = None) -> dict:
    """Notifies once per hunger episode: when a pet crosses below 30, then not again until it has recovered."""
    now = now or datetime.now(UTC)
    pets = admin.get("pets", select="id,room_id,name,fullness,last_fed_at,hungry_notified_at")
    recovered = [p["id"] for p in pets if p["hungry_notified_at"] and not is_hungry(p["fullness"], p["last_fed_at"], now)]
    if recovered:
        admin.patch("pets", {"hungry_notified_at": None}, id="in.(" + ",".join(recovered) + ")")
    fresh: dict[str, list[dict]] = {}
    for pet in pets:
        if not pet["hungry_notified_at"] and is_hungry(pet["fullness"], pet["last_fed_at"], now):
            fresh.setdefault(pet["room_id"], []).append(pet)
    sent = rooms_done = 0
    for room_id, room_pets in fresh.items():
        # Claim before sending: only pets we actually flipped are announced, so overlapping runs cannot double up.
        claimed = admin.patch_returning(
            "pets",
            {"hungry_notified_at": now.isoformat()},
            id="in.(" + ",".join(p["id"] for p in room_pets) + ")",
            hungry_notified_at="is.null",
        )
        if not claimed:
            continue
        names = [p["name"] for p in claimed]
        members = [m["user_id"] for m in admin.get("room_members", select="user_id", room_id=f"eq.{room_id}")]
        sent += push_to_users(settings, admin, members, hungry_payload(names))
        rooms_done += 1
    return {"rooms": rooms_done, "sent": sent}
