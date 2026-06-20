"""MongoDB (Motor) client, collection accessors, and index setup."""
from __future__ import annotations

from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase
from pymongo import ASCENDING

from todo_bot.config import settings

_client: Optional[AsyncIOMotorClient] = None
_db: Optional[AsyncIOMotorDatabase] = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("Database not initialized — call connect() first.")
    return _db


def tasks_col() -> AsyncIOMotorCollection:
    return get_db()["tasks"]


def users_col() -> AsyncIOMotorCollection:
    return get_db()["users"]


def undo_col() -> AsyncIOMotorCollection:
    return get_db()["undo"]


def usage_col() -> AsyncIOMotorCollection:
    return get_db()["usage"]


def processed_updates_col() -> AsyncIOMotorCollection:
    return get_db()["processed_updates"]


# Retain processed update_ids long enough to absorb Telegram retries, then expire.
PROCESSED_UPDATE_TTL_SECONDS = 24 * 3600


async def connect() -> None:
    """Open the Motor client and ensure indexes. Idempotent."""
    global _client, _db
    if _client is not None:
        return
    _client = AsyncIOMotorClient(settings.mongo_url)
    _db = _client[settings.mongo_db]
    await _ensure_indexes()


async def close() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


async def _ensure_indexes() -> None:
    col = tasks_col()
    # Fast retrieval of a user's open list in display order.
    await col.create_index(
        [("user_id", ASCENDING), ("status", ASCENDING), ("order", ASCENDING)],
        name="user_status_order",
    )
    # Short stable id is unique per user.
    await col.create_index(
        [("user_id", ASCENDING), ("sid", ASCENDING)],
        name="user_sid_unique",
        unique=True,
    )

    # Idempotent webhook: unique update_id + TTL so the set self-prunes.
    pu = processed_updates_col()
    await pu.create_index([("update_id", ASCENDING)], name="update_id_unique", unique=True)
    await pu.create_index(
        [("created_at", ASCENDING)],
        name="created_at_ttl",
        expireAfterSeconds=PROCESSED_UPDATE_TTL_SECONDS,
    )

    # Usage reporting by user and time.
    await usage_col().create_index([("user_id", ASCENDING), ("ts", ASCENDING)], name="user_ts")
