"""Task CRUD, ordering, apply_operations, and single-level undo against MongoDB."""
from __future__ import annotations

import logging
import random
import string
from datetime import date, datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pymongo.errors import DuplicateKeyError

from todo_bot.config import settings
from todo_bot.db import tasks_col, undo_col, users_col
from todo_bot.names import display_name  # noqa: F401  (re-exported for callers)
from todo_bot.intent import (
    AddOp,
    ClearDoneOp,
    CompleteOp,
    DeleteOp,
    EditOp,
    IntentResult,
    ListOp,
    Operation,
    ReorderOp,
    UncompleteOp,
)

log = logging.getLogger(__name__)

_SID_ALPHABET = string.digits + string.ascii_lowercase  # base36
ORDER_GAP = 1000.0


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Users
# --------------------------------------------------------------------------- #

async def get_or_create_user(user_id: int) -> dict[str, Any]:
    user = await users_col().find_one({"_id": user_id})
    if user:
        return user
    user = {"_id": user_id, "tz": settings.default_tz, "created_at": _now()}
    await users_col().insert_one(user)
    return user


async def ensure_user(
    user_id: int,
    username: str | None = None,
    first_name: str | None = None,
    last_name: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Fetch or create the user record. Returns ``(user, created)``.

    ``created`` is True only on the very first contact, which is what drives the
    onboarding welcome — so it must be accurate even if two updates from the same
    new user arrive at once. Hence insert-then-catch rather than an upsert: an
    upsert cannot tell us whether it inserted without a second round trip.

    Names are refreshed on every message: people rename themselves, and accounts
    that predate this field would otherwise stay blank forever.
    """
    ident = {"username": username, "first_name": first_name, "last_name": last_name}
    existing = await users_col().find_one({"_id": user_id})
    if existing:
        changed = {k: v for k, v in ident.items() if v and existing.get(k) != v}
        if changed:
            await users_col().update_one({"_id": user_id}, {"$set": changed})
            existing.update(changed)
        return existing, False

    doc: dict[str, Any] = {
        "_id": user_id,
        "tz": settings.default_tz,
        "created_at": _now(),
        "onboarded": False,
        **ident,
    }
    try:
        await users_col().insert_one(doc)
        return doc, True
    except DuplicateKeyError:
        # Raced with a concurrent update from the same user — they are not new.
        return (await users_col().find_one({"_id": user_id})) or doc, False


async def mark_onboarded(user_id: int) -> None:
    await users_col().update_one({"_id": user_id}, {"$set": {"onboarded": True}})


async def mark_tip_sent(user_id: int) -> None:
    await users_col().update_one({"_id": user_id}, {"$set": {"first_tip_sent": True}})


async def list_users() -> list[dict[str, Any]]:
    """All users, newest first — backs the owner-only /users view."""
    return await users_col().find({}).sort("created_at", -1).to_list(length=None)


async def count_open_tasks(user_id: int) -> int:
    return await tasks_col().count_documents({"user_id": user_id, "status": "open"})


async def get_task(user_id: int, sid: str) -> dict[str, Any] | None:
    """One task by its short id, always scoped to the owner.

    The user_id filter is what makes the inline buttons safe: callback_data is
    attacker-controllable, so a forged "d:<someone else's sid>" must not resolve.
    """
    return await tasks_col().find_one({"user_id": user_id, "sid": sid})


async def set_tz(user_id: int, tz: str) -> bool:
    """Validate and persist the user's IANA timezone. Returns False if invalid."""
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return False
    await users_col().update_one(
        {"_id": user_id},
        {"$set": {"tz": tz}, "$setOnInsert": {"created_at": _now()}},
        upsert=True,
    )
    return True


async def set_reminders(user_id: int, enabled: bool) -> None:
    """Toggle daily reminders for a user (defaults to on when unset)."""
    await users_col().update_one(
        {"_id": user_id},
        {
            "$set": {"reminders_enabled": enabled},
            "$setOnInsert": {"created_at": _now(), "tz": settings.default_tz},
        },
        upsert=True,
    )


def today_for_tz(tz: str) -> date:
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        zone = ZoneInfo("UTC")
    return datetime.now(zone).date()


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #

async def get_open_tasks(user_id: int) -> list[dict[str, Any]]:
    cur = tasks_col().find({"user_id": user_id, "status": "open"}).sort("order", 1)
    return await cur.to_list(length=None)


async def get_done_tasks(user_id: int, limit: int = 20) -> list[dict[str, Any]]:
    cur = (
        tasks_col()
        .find({"user_id": user_id, "status": "done"})
        .sort("completed_at", -1)
        .limit(limit)
    )
    return await cur.to_list(length=limit)


async def get_all_tasks(user_id: int) -> list[dict[str, Any]]:
    """Open then done — used to build the intent prompt's current-list view."""
    open_tasks = await get_open_tasks(user_id)
    done_tasks = await get_done_tasks(user_id, limit=50)
    return open_tasks + done_tasks


async def _gen_sid(user_id: int) -> str:
    for _ in range(20):
        sid = "".join(random.choices(_SID_ALPHABET, k=4))
        exists = await tasks_col().find_one({"user_id": user_id, "sid": sid})
        if not exists:
            return sid
    # Extremely unlikely; widen on collision storm.
    return "".join(random.choices(_SID_ALPHABET, k=6))


async def _bottom_order(user_id: int) -> float:
    last = await tasks_col().find_one(
        {"user_id": user_id, "status": "open"}, sort=[("order", -1)]
    )
    return (last["order"] + ORDER_GAP) if last else ORDER_GAP


async def _top_order(user_id: int) -> float:
    first = await tasks_col().find_one(
        {"user_id": user_id, "status": "open"}, sort=[("order", 1)]
    )
    return (first["order"] - ORDER_GAP) if first else ORDER_GAP


# --------------------------------------------------------------------------- #
# Apply operations (with undo snapshot)
# --------------------------------------------------------------------------- #

class _Snapshot:
    """Accumulates enough state to reverse one apply()."""

    def __init__(self) -> None:
        self.prior: dict[str, dict[str, Any]] = {}  # sid -> full prior doc
        self.created: list[str] = []  # sids created this apply

    def remember(self, doc: dict[str, Any]) -> None:
        if doc["sid"] not in self.prior:
            # Deep-ish copy is unnecessary; docs are flat with immutable values.
            self.prior[doc["sid"]] = dict(doc)

    def to_doc(self, user_id: int) -> dict[str, Any]:
        return {
            "_id": user_id,
            "snapshot": {
                "prior": list(self.prior.values()),
                "created": self.created,
            },
            "created_at": _now(),
        }


async def _find(user_id: int, sid: str) -> Optional[dict[str, Any]]:
    return await tasks_col().find_one({"user_id": user_id, "sid": sid})


async def apply_operations(user_id: int, result: IntentResult) -> None:
    """Apply a validated operation list sequentially, snapshotting for undo.

    Records the prior state of every task touched and the sids of newly created
    tasks, then writes the snapshot to the `undo` collection.
    """
    snap = _Snapshot()
    col = tasks_col()

    for op in result.operations:
        if isinstance(op, AddOp):
            sid = await _gen_sid(user_id)
            order = await _bottom_order(user_id)
            now = _now()
            doc = {
                "sid": sid,
                "user_id": user_id,
                "text": op.text.strip(),
                "status": "open",
                "order": order,
                "priority": op.priority,
                "due": op.due,
                "tags": op.tags,
                "created_at": now,
                "updated_at": now,
                "completed_at": None,
            }
            await col.insert_one(doc)
            snap.created.append(sid)

        elif isinstance(op, CompleteOp):
            doc = await _find(user_id, op.target_sid)
            if doc:
                snap.remember(doc)
                await col.update_one(
                    {"_id": doc["_id"]},
                    {"$set": {"status": "done", "completed_at": _now(), "updated_at": _now()}},
                )

        elif isinstance(op, UncompleteOp):
            doc = await _find(user_id, op.target_sid)
            if doc:
                snap.remember(doc)
                order = await _bottom_order(user_id)
                await col.update_one(
                    {"_id": doc["_id"]},
                    {
                        "$set": {
                            "status": "open",
                            "completed_at": None,
                            "order": order,
                            "updated_at": _now(),
                        }
                    },
                )

        elif isinstance(op, EditOp):
            doc = await _find(user_id, op.target_sid)
            if doc:
                snap.remember(doc)
                changes: dict[str, Any] = {"updated_at": _now()}
                if op.text is not None:
                    changes["text"] = op.text.strip()
                if op.due is not None:
                    changes["due"] = op.due
                if op.priority is not None:
                    changes["priority"] = op.priority
                await col.update_one({"_id": doc["_id"]}, {"$set": changes})

        elif isinstance(op, DeleteOp):
            doc = await _find(user_id, op.target_sid)
            if doc:
                snap.remember(doc)
                await col.delete_one({"_id": doc["_id"]})

        elif isinstance(op, ReorderOp):
            doc = await _find(user_id, op.target_sid)
            if doc:
                snap.remember(doc)
                new_order = await _resolve_position(user_id, op.position, exclude_sid=op.target_sid)
                await col.update_one(
                    {"_id": doc["_id"]},
                    {"$set": {"order": new_order, "updated_at": _now()}},
                )

        elif isinstance(op, ClearDoneOp):
            done = await get_done_tasks(user_id, limit=10_000)
            for d in done:
                snap.remember(d)
            await col.delete_many({"user_id": user_id, "status": "done"})

        elif isinstance(op, ListOp):
            pass  # display-only; handled by the caller

    # Persist the snapshot only if something reversible happened.
    if snap.prior or snap.created:
        await undo_col().replace_one({"_id": user_id}, snap.to_doc(user_id), upsert=True)


async def _resolve_position(
    user_id: int, position: Any, exclude_sid: str
) -> float:
    """Compute a float `order` for a reorder, excluding the moving task itself."""
    if position == "top":
        return await _top_order(user_id)
    if position == "bottom":
        return await _bottom_order(user_id)

    if isinstance(position, dict):
        if "before" in position:
            ref = await _find(user_id, position["before"])
            if ref:
                prev = await tasks_col().find_one(
                    {
                        "user_id": user_id,
                        "status": "open",
                        "order": {"$lt": ref["order"]},
                        "sid": {"$ne": exclude_sid},
                    },
                    sort=[("order", -1)],
                )
                if prev:
                    return (prev["order"] + ref["order"]) / 2
                return ref["order"] - ORDER_GAP
        if "after" in position:
            ref = await _find(user_id, position["after"])
            if ref:
                nxt = await tasks_col().find_one(
                    {
                        "user_id": user_id,
                        "status": "open",
                        "order": {"$gt": ref["order"]},
                        "sid": {"$ne": exclude_sid},
                    },
                    sort=[("order", 1)],
                )
                if nxt:
                    return (ref["order"] + nxt["order"]) / 2
                return ref["order"] + ORDER_GAP

    # Fallback: leave at bottom.
    return await _bottom_order(user_id)


# --------------------------------------------------------------------------- #
# Undo
# --------------------------------------------------------------------------- #

async def undo(user_id: int) -> bool:
    """Reverse the most recent apply. Returns False if there's nothing to undo."""
    doc = await undo_col().find_one({"_id": user_id})
    if not doc:
        return False

    snapshot = doc.get("snapshot", {})
    col = tasks_col()

    # Delete tasks that were newly created.
    created = snapshot.get("created", [])
    if created:
        await col.delete_many({"user_id": user_id, "sid": {"$in": created}})

    # Restore prior state of every touched task (handles edit/complete/delete/reorder/clear).
    for prior in snapshot.get("prior", []):
        await col.replace_one({"_id": prior["_id"]}, prior, upsert=True)

    # Single-level undo: consume it.
    await undo_col().delete_one({"_id": user_id})
    return True


async def clear_done(user_id: int) -> int:
    """Delete all completed tasks, snapshotting them for undo. Returns count removed."""
    done = await get_done_tasks(user_id, limit=10_000)
    if not done:
        return 0
    snap = _Snapshot()
    for d in done:
        snap.remember(d)
    await tasks_col().delete_many({"user_id": user_id, "status": "done"})
    await undo_col().replace_one({"_id": user_id}, snap.to_doc(user_id), upsert=True)
    return len(done)


# --------------------------------------------------------------------------- #
# Display
# --------------------------------------------------------------------------- #

def render_open_list(tasks: list[dict[str, Any]]) -> str:
    if not tasks:
        return "📭 Your list is empty."
    lines = ["📝 Your list:"]
    for i, t in enumerate(tasks, 1):
        star = "⭐ " if t.get("priority") == "high" else ""
        due = f" — due {t['due']}" if t.get("due") else ""
        lines.append(f"{i}. {star}{t['text']}{due}")
    return "\n".join(lines)


def render_done_list(tasks: list[dict[str, Any]]) -> str:
    if not tasks:
        return "No completed items yet."
    lines = ["✅ Recently completed:"]
    for t in tasks:
        lines.append(f"• {t['text']}")
    return "\n".join(lines)
