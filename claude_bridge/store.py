"""All reads/writes of bridge state. Every lookup that can leak a reply is keyed on session_id."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from claude_bridge import db
from claude_bridge.config import settings

# 4 hex chars; extended when it collides with a session active in the last 7 days. A unique
# index on short_tag plus TTL-expiry of sessions after 7 days makes "collides" exactly that.
TAG_LENGTHS = (4, 6, 8, 10, 12)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _waiting_cutoff() -> datetime:
    return utcnow() - timedelta(seconds=settings.waiting_window_seconds)


def tag_candidate(session_id: str, length: int) -> str:
    """First ``length`` hex chars of the session id (a UUID in practice). Ids with too few hex
    characters (e.g. the manual-test id "test-1111-aaaa") are topped up from a hash of the id,
    so the tag is always hex and always stable for a given session."""
    hexchars = "".join(c for c in session_id.lower() if c in "0123456789abcdef")
    return (hexchars + hashlib.sha256(session_id.encode()).hexdigest())[:length]


# ---------- sessions ----------

async def upsert_session(session_id: str, *, project: str | None = None,
                         branch: str | None = None, polled: bool = False) -> dict:
    """Create the session on first sight (assigning its short_tag), otherwise refresh it.
    ``project``/``branch`` are only touched when ``project`` is given (notify); a poll alone
    never overwrites them."""
    now = utcnow()
    set_: dict = {"updated_at": now}
    if project is not None:
        set_["project"] = project[:100]
        set_["branch"] = branch[:100] if branch else None
    if polled:
        set_["last_polled_at"] = now

    async def _update():
        return await db.sessions().find_one_and_update(
            {"_id": session_id}, {"$set": set_}, return_document=ReturnDocument.AFTER)

    doc = await _update()
    if doc:
        return doc
    base = {
        "_id": session_id,
        "project": (project or "unknown")[:100],
        "branch": branch[:100] if branch else None,
        "last_polled_at": now if polled else None,
        "created_at": now,
        "updated_at": now,
    }
    for length in TAG_LENGTHS:
        doc = {**base, "short_tag": tag_candidate(session_id, length)}
        try:
            await db.sessions().insert_one(doc)
            return doc
        except DuplicateKeyError:
            # Either a tag collision (try a longer tag) or a concurrent first-sight of this
            # same session (it exists now, so just refresh it).
            doc = await _update()
            if doc:
                return doc
    raise RuntimeError("could not assign a unique short_tag")


async def get_session(session_id: str) -> dict | None:
    return await db.sessions().find_one({"_id": session_id})


async def get_waiting_session(session_id: str) -> dict | None:
    """The session, but only if its hook polled within the waiting window."""
    return await db.sessions().find_one(
        {"_id": session_id, "last_polled_at": {"$gte": _waiting_cutoff()}})


async def get_waiting_by_tag(tag: str) -> dict | None:
    return await db.sessions().find_one(
        {"short_tag": tag, "last_polled_at": {"$gte": _waiting_cutoff()}})


async def waiting_sessions() -> list[dict]:
    cur = db.sessions().find({"last_polled_at": {"$gte": _waiting_cutoff()}}) \
        .sort("last_polled_at", -1).limit(20)
    return await cur.to_list(20)


async def mark_not_waiting(session_id: str) -> None:
    """Called when a reply is handed to the hook: it stops polling and Claude resumes, so the
    session must not keep looking "waiting" for the rest of the window."""
    await db.sessions().update_one({"_id": session_id}, {"$set": {"last_polled_at": None}})


# ---------- telegram message id -> session ----------

async def save_message_map(telegram_message_id: int, session_id: str) -> None:
    await db.message_map().replace_one(
        {"_id": telegram_message_id},
        {"_id": telegram_message_id, "session_id": session_id, "created_at": utcnow()},
        upsert=True)


async def session_for_message(telegram_message_id: int) -> str | None:
    doc = await db.message_map().find_one({"_id": telegram_message_id})
    return doc["session_id"] if doc else None


# ---------- replies ----------

async def add_reply(session_id: str, kind: str, text: str) -> None:
    await db.replies().insert_one(
        {"session_id": session_id, "kind": kind, "text": text, "created_at": utcnow()})


async def pop_reply(session_id: str) -> dict | None:
    """Oldest undelivered reply for THIS session, atomically removed so a retried poll can't
    deliver it twice."""
    return await db.replies().find_one_and_delete(
        {"session_id": session_id}, sort=[("created_at", 1), ("_id", 1)])


# ---------- pending routes (message typed while several sessions wait) ----------

async def create_pending(text: str) -> str:
    pending_id = secrets.token_urlsafe(6)  # 8 chars; keeps callback_data far under 64 bytes
    await db.pending_routes().insert_one({"_id": pending_id, "text": text, "created_at": utcnow()})
    return pending_id


async def claim_pending(pending_id: str) -> dict | None:
    """Fetch-and-delete, so a double tap on a button can only be routed once."""
    return await db.pending_routes().find_one_and_delete({"_id": pending_id})
