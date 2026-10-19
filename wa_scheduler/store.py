"""Mongo state for the WhatsApp scheduler: the message queue, the paired session, a sender lock.

Synchronous pymongo on purpose: the child process (send.py, pair.py) is plain sync code, and the
server's handful of calls run through ``asyncio.to_thread``. One client per process.

Collections in ``settings.mongo_db``:
- ``messages``: one doc per scheduled message (see STATUSES).
- ``session.files``/``session.chunks``: GridFS copy of whatsmeow's SQLite store — the linked-
  device credentials. Render's disk is wiped on every deploy, so this is the real copy.
- ``state``: ``{_id: "session"}`` (pairing + health) and ``{_id: "sender_lock"}``.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import gridfs
from bson import ObjectId
from pymongo import ASCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

from wa_scheduler.config import settings

# pending -> sending -> sent | failed ; pending -> cancelled
STATUSES = ("pending", "sending", "sent", "failed", "cancelled")
SESSION_FILENAME = "whatsmeow.db"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@lru_cache
def _db():
    client = MongoClient(settings.mongo_url, tz_aware=True, serverSelectionTimeoutMS=15000)
    db = client[settings.mongo_db]
    db.messages.create_index([("status", ASCENDING), ("send_at", ASCENDING)])
    return db


def messages():
    return _db().messages


def state():
    return _db().state


# ---------- messages ----------

def insert_message(doc: dict) -> dict:
    doc = {**doc, "status": "pending", "created_at": utcnow()}
    doc["_id"] = messages().insert_one(doc).inserted_id
    return doc


def list_messages(status: str | None = None, limit: int = 50) -> list[dict]:
    q = {"status": status} if status else {}
    sort = ASCENDING if status == "pending" else -1
    return list(messages().find(q).sort("send_at", sort).limit(limit))


def cancel_message(msg_id: str) -> dict | None:
    """Cancel only if still pending — atomic, so it cannot race the sender's claim."""
    return messages().find_one_and_update(
        {"_id": ObjectId(msg_id), "status": "pending"},
        {"$set": {"status": "cancelled", "cancelled_at": utcnow()}},
        return_document=ReturnDocument.AFTER,
    )


def get_message(msg_id: str) -> dict | None:
    return messages().find_one({"_id": ObjectId(msg_id)})


def has_due(now: datetime | None = None) -> bool:
    return messages().count_documents(
        {"status": "pending", "send_at": {"$lte": now or utcnow()}}, limit=1) > 0


def claim_next_due() -> dict | None:
    """Atomically move the oldest due message to ``sending``. Two senders (e.g. the old and new
    instance during a deploy) can never both claim the same message."""
    now = utcnow()
    return messages().find_one_and_update(
        {"status": "pending", "send_at": {"$lte": now}},
        {"$set": {"status": "sending", "claimed_at": now}},
        sort=[("send_at", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )


def release_claim(msg_id) -> None:
    """Put a claimed-but-unattempted message back (sender bailed out before sending it)."""
    messages().update_one({"_id": msg_id, "status": "sending"},
                          {"$set": {"status": "pending"}, "$unset": {"claimed_at": ""}})


def mark_sent(msg_id, wa_id: str) -> None:
    messages().update_one({"_id": msg_id},
                          {"$set": {"status": "sent", "sent_at": utcnow(), "wa_message_id": wa_id}})


def mark_failed(msg_id, error: str) -> None:
    messages().update_one({"_id": msg_id},
                          {"$set": {"status": "failed", "failed_at": utcnow(), "error": error[:1000]}})


def expire_late(max_late: timedelta) -> list[dict]:
    """Pending messages already more than ``max_late`` overdue (server down, session broken)
    are failed rather than sent: a "good morning" arriving at 3pm is worse than none, and the
    owner is told so they can resend by hand."""
    cutoff = utcnow() - max_late
    late = list(messages().find({"status": "pending", "send_at": {"$lt": cutoff}}))
    for doc in late:
        messages().update_one(
            {"_id": doc["_id"], "status": "pending"},
            {"$set": {"status": "failed", "failed_at": utcnow(),
                      "error": f"not sent: more than {int(max_late.total_seconds() // 60)} min late"}})
    return late


def reap_stuck(older_than: timedelta) -> list[dict]:
    """``sending`` docs whose sender died. Marked failed, NOT retried: the send may have gone
    through before the crash, and a duplicate personal message is worse than a missed one that
    the owner is told about."""
    cutoff = utcnow() - older_than
    stuck = list(messages().find({"status": "sending", "claimed_at": {"$lt": cutoff}}))
    for doc in stuck:
        mark_failed(doc["_id"], "sender died mid-send; it may or may not have been delivered")
    return stuck


# ---------- session ----------

def _fs() -> gridfs.GridFSBucket:
    return gridfs.GridFSBucket(_db(), bucket_name="session")


def session_exists() -> bool:
    return _db()["session.files"].count_documents({"filename": SESSION_FILENAME}, limit=1) > 0


def load_session(dest: Path) -> bool:
    """Write the newest stored session to ``dest``. False when nothing is paired."""
    if not session_exists():
        return False
    with open(dest, "wb") as f:
        _fs().download_to_stream_by_name(SESSION_FILENAME, f)
    return True


def save_session(src: Path) -> None:
    """Upload a new revision, then drop the older ones. Upload-first so a crash in between
    leaves two copies rather than none."""
    fs = _fs()
    with open(src, "rb") as f:
        new_id = fs.upload_from_stream(SESSION_FILENAME, f)
    for old in _db()["session.files"].find({"filename": SESSION_FILENAME, "_id": {"$ne": new_id}}):
        fs.delete(old["_id"])


def delete_session() -> None:
    fs = _fs()
    for old in _db()["session.files"].find({"filename": SESSION_FILENAME}):
        fs.delete(old["_id"])


def session_state() -> dict:
    return state().find_one({"_id": "session"}) or {}


def update_session_state(**fields) -> None:
    state().update_one({"_id": "session"}, {"$set": fields}, upsert=True)


# ---------- sender lock ----------

def acquire_sender_lock(owner: str, lease: timedelta) -> bool:
    """One WhatsApp connection at a time across all instances: two clients on the same linked
    device kick each other off (``StreamReplaced``). Lease-based so a killed child can't hold it."""
    now = utcnow()
    try:
        state().find_one_and_update(
            {"_id": "sender_lock", "$or": [{"until": {"$lt": now}}, {"owner": owner}]},
            {"$set": {"owner": owner, "until": now + lease}},
            upsert=True,
        )
        return True
    except DuplicateKeyError:
        return False


def release_sender_lock(owner: str) -> None:
    state().delete_one({"_id": "sender_lock", "owner": owner})
