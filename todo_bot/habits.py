"""Habits: daily things a user wants to keep doing, tracked by consistency.

Deliberately NOT tasks. A task is state that ends; a habit is a time series that
never does. So habits live in their own collections and "done" is a per-day fact
that can be toggled off again, rather than a status transition.

No streaks by design - the product shows 30-day consistency and a 7-day pattern
strip instead. A streak is a single number that goes to zero on one bad day; a
percentage degrades gracefully and still tells the truth after a rough week.

A habit day is the USER'S day: every check-in is stamped with the local date from
their timezone, as "YYYY-MM-DD". Storing the local date rather than an instant keeps
day boundaries unambiguous and means changing timezone never rewrites history.
"""
from __future__ import annotations

import logging
import random
import string
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError

from todo_bot.db import habit_logs_col, habits_col

log = logging.getLogger(__name__)

_HID_ALPHABET = string.digits + string.ascii_lowercase
MAX_HABITS = 10          # keeps the card readable and the keyboard within limits
MAX_NAME_LEN = 60
WINDOW_DAYS = 30         # consistency window
STRIP_DAYS = 7           # pattern strip length

DONE, MISS = "✅", "⬜"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: date) -> str:
    return d.isoformat()


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #

async def _gen_hid(user_id: int) -> str:
    for _ in range(20):
        hid = "".join(random.choices(_HID_ALPHABET, k=4))
        if not await habits_col().find_one({"user_id": user_id, "hid": hid}):
            return hid
    return "".join(random.choices(_HID_ALPHABET, k=6))


async def list_habits(user_id: int) -> list[dict[str, Any]]:
    """A user's live habits, oldest first so the card's numbering is stable."""
    return await habits_col().find(
        {"user_id": user_id, "archived": {"$ne": True}}
    ).sort("created_at", 1).to_list(length=None)


async def get_habit(user_id: int, hid: str) -> Optional[dict[str, Any]]:
    """Always scoped to the owner - callback_data is attacker-controllable."""
    return await habits_col().find_one({"user_id": user_id, "hid": hid})


async def add_habit(user_id: int, name: str) -> tuple[Optional[dict[str, Any]], str]:
    """Create a habit. Returns (habit, reason) - habit is None when refused."""
    # Trailing punctuation survives dictation ("read 20 pages.") and would make an
    # otherwise identical name miss the duplicate/revive check.
    name = " ".join((name or "").split()).strip(" .,;:!")
    if not name:
        return None, "empty"
    # Refuse rather than truncate. Silent truncation is how a whole spoken sentence
    # became one habit named after its first 60 characters; a refusal is recoverable.
    if len(name) > MAX_NAME_LEN:
        return None, "too_long"

    existing = await list_habits(user_id)
    if len(existing) >= MAX_HABITS:
        return None, "limit"
    if any(h["name"].lower() == name.lower() for h in existing):
        return None, "duplicate"

    # Re-adding something previously removed resumes it, history and all, rather
    # than silently starting a second copy with the same name.
    revived = await habits_col().find_one_and_update(
        {"user_id": user_id, "archived": True,
         "name": {"$regex": f"^{_escape_regex(name)}$", "$options": "i"}},
        {"$set": {"archived": False, "name": name}},
        return_document=True,
    )
    if revived:
        return revived, "revived"

    doc = {
        "user_id": user_id,
        "hid": await _gen_hid(user_id),
        "name": name,
        "created_at": _now(),
        "archived": False,
    }
    try:
        await habits_col().insert_one(doc)
    except DuplicateKeyError:
        doc["hid"] = await _gen_hid(user_id)
        await habits_col().insert_one(doc)
    return doc, "created"


def _escape_regex(s: str) -> str:
    return "".join("\\" + c if c in r".^$*+?()[]{}|\\" else c for c in s)


async def remove_habit(user_id: int, hid: str) -> Optional[dict[str, Any]]:
    """Archive rather than delete: removing a habit should not incinerate months
    of record, and re-adding the same name resumes it."""
    return await habits_col().find_one_and_update(
        {"user_id": user_id, "hid": hid},
        {"$set": {"archived": True, "archived_at": _now()}},
        return_document=True,
    )


# --------------------------------------------------------------------------- #
# Check-ins
# --------------------------------------------------------------------------- #

async def is_done(user_id: int, hid: str, day: date) -> bool:
    return await habit_logs_col().find_one(
        {"user_id": user_id, "hid": hid, "date": _iso(day)}
    ) is not None


async def set_done(user_id: int, hid: str, day: date, done: bool) -> None:
    """Record or clear one day. Idempotent in both directions."""
    key = {"user_id": user_id, "hid": hid, "date": _iso(day)}
    if done:
        try:
            await habit_logs_col().update_one(
                key, {"$setOnInsert": {**key, "ts": _now()}}, upsert=True
            )
        except DuplicateKeyError:
            pass  # already recorded; the unique index did its job
    else:
        await habit_logs_col().delete_one(key)


async def toggle(user_id: int, hid: str, day: date) -> bool:
    """Flip today's state. Returns the NEW state."""
    now_done = await is_done(user_id, hid, day)
    await set_done(user_id, hid, day, not now_done)
    return not now_done


async def done_set(user_id: int, day: date) -> set[str]:
    """hids the user has ticked on `day` - one query for the whole card."""
    rows = await habit_logs_col().find(
        {"user_id": user_id, "date": _iso(day)}
    ).to_list(length=None)
    return {r["hid"] for r in rows}


# --------------------------------------------------------------------------- #
# Stats
# --------------------------------------------------------------------------- #

async def stats(user_id: int, habits: list[dict[str, Any]], today: date) -> dict[str, dict]:
    """{hid: {"strip": [bool...], "pct": int, "done": int, "of": int}} in one query.

    Consistency is measured from the day the habit was created, not a flat 30 days -
    a habit added yesterday would otherwise show 3% and look like a failure on day one.
    """
    if not habits:
        return {}
    start = today - timedelta(days=WINDOW_DAYS - 1)
    rows = await habit_logs_col().find({
        "user_id": user_id,
        "hid": {"$in": [h["hid"] for h in habits]},
        "date": {"$gte": _iso(start), "$lte": _iso(today)},
    }).to_list(length=None)

    by_hid: dict[str, set[str]] = {}
    for r in rows:
        by_hid.setdefault(r["hid"], set()).add(r["date"])

    out: dict[str, dict] = {}
    for h in habits:
        logged = by_hid.get(h["hid"], set())
        created = h.get("created_at")
        created_day = created.date() if hasattr(created, "date") else start
        window_start = max(start, created_day)
        span = (today - window_start).days + 1
        done = sum(
            1 for i in range(span) if _iso(window_start + timedelta(days=i)) in logged
        )
        strip = [
            _iso(today - timedelta(days=i)) in logged
            for i in range(STRIP_DAYS - 1, -1, -1)
        ]
        out[h["hid"]] = {
            "strip": strip,
            "done": done,
            "of": span,
            "pct": round(done / span * 100) if span else 0,
        }
    return out


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

def render_card(habits: list[dict], done: set[str], st: dict, today: date) -> str:
    """The daily check-in view. Leads with TODAY; the pattern strip lives in stats.

    Without streaks there is no countdown pressure, so the card's job is to make the
    remaining ticks obvious at a glance and get out of the way.
    """
    if not habits:
        return (
            "\U0001F331 No habits yet.\n\n"
            "Habits are things you want to do every day - I'll track how consistently "
            "you manage it.\n\n"
            "Add one by tapping below, or just say "
            "“add a habit to meditate every day”."
        )
    head = f"\U0001F331 Habits — {today.strftime('%a %d %b')}"
    lines = [head, ""]
    for i, h in enumerate(habits, 1):
        mark = DONE if h["hid"] in done else MISS
        pct = st.get(h["hid"], {}).get("pct", 0)
        lines.append(f"{mark} {i}. {h['name']}  ·  {pct}%")
    n = len(done & {h["hid"] for h in habits})
    lines.append("")
    lines.append(
        f"\U0001F389 All {len(habits)} done today" if n == len(habits)
        else f"{n} of {len(habits)} done today"
    )
    return "\n".join(lines)


def render_stats(habits: list[dict], st: dict) -> str:
    if not habits:
        return "No habits yet."
    lines = ["\U0001F4CA Your habits", ""]
    for h in habits:
        s = st.get(h["hid"], {"strip": [], "pct": 0, "done": 0, "of": 0})
        strip = "".join(DONE if d else MISS for d in s["strip"])
        lines.append(h["name"])
        lines.append(f"  {strip}   {s['pct']}%  ({s['done']}/{s['of']} days)")
        lines.append("")
    lines.append("last 7 days · consistency since you added it")
    return "\n".join(lines)


def card_keyboard(habits: list[dict], done: set[str]) -> Optional[dict[str, Any]]:
    """Tick buttons numbered to match the card, then the two view switches.

    Buttons carry only the number - the card above already names each habit, and a
    truncated copy inside a button would show every item twice.
    """
    rows: list[list[dict[str, str]]] = []
    for offset in range(0, len(habits), 8):
        chunk = habits[offset:offset + 8]
        rows.append([
            {
                "text": f"{DONE if h['hid'] in done else MISS} {offset + i + 1}",
                "callback_data": f"h:{h['hid']}",
            }
            for i, h in enumerate(chunk)
        ])
    rows.append(
        [{"text": "\U0001F4CA Stats", "callback_data": "hs"},
         {"text": "✏️ Manage", "callback_data": "hm"}]
        if habits else
        [{"text": "➕ Add habit", "callback_data": "ha"}]
    )
    return {"inline_keyboard": rows} if rows else None


def manage_keyboard(habits: list[dict]) -> dict[str, Any]:
    rows = [
        [{"text": f"\U0001F5D1️ {h['name'][:28]}", "callback_data": f"hx:{h['hid']}"}]
        for h in habits
    ]
    if len(habits) < MAX_HABITS:
        rows.append([{"text": "➕ Add habit", "callback_data": "ha"}])
    rows.append([{"text": "◀️ Back", "callback_data": "hb"}])
    return {"inline_keyboard": rows}


def back_keyboard() -> dict[str, Any]:
    return {"inline_keyboard": [[{"text": "◀️ Back", "callback_data": "hb"}]]}
