"""MongoDB layer (Motor).

Four collections — ``questions`` (global bank), ``users``, ``progress``
(one doc per completed user-question), ``daily_assignments`` (one per user per
SGT day). Index setup is idempotent and safe to call on every startup.
"""
from __future__ import annotations

from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from .config import get_settings

# Module-level handles, set by init_db() during the FastAPI lifespan.
_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    return _db


def set_db(db: AsyncIOMotorDatabase) -> None:
    """Inject a database handle (used by tests with mongomock-motor)."""
    global _db
    _db = db


async def init_db() -> AsyncIOMotorDatabase:
    """Create the Motor client, select the database, ensure indexes."""
    global _client, _db
    settings = get_settings()
    _client = AsyncIOMotorClient(settings.require_mongo())
    _db = _client[settings.mongo_db]
    await ensure_indexes(_db)
    return _db


async def close_db() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


# --- collection accessors ---

def _resolve(db: AsyncIOMotorDatabase | None) -> AsyncIOMotorDatabase:
    # NB: Motor/PyMongo Database objects forbid truth testing, so compare to None.
    return db if db is not None else get_db()


def questions(db: AsyncIOMotorDatabase | None = None):
    return _resolve(db)["questions"]


def users(db: AsyncIOMotorDatabase | None = None):
    return _resolve(db)["users"]


def progress(db: AsyncIOMotorDatabase | None = None):
    return _resolve(db)["progress"]


def daily_assignments(db: AsyncIOMotorDatabase | None = None):
    return _resolve(db)["daily_assignments"]


def daily_global(db: AsyncIOMotorDatabase | None = None):
    return _resolve(db)["daily_global"]


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create all required indexes. Idempotent — Mongo no-ops if they exist."""
    # questions: unique sparse slug (some banks allow null), plus sheet lookup.
    await questions(db).create_index(
        [("leetcode_slug", ASCENDING)], unique=True, sparse=True, name="uq_slug"
    )
    await questions(db).create_index([("sheet", ASCENDING)], name="ix_sheet")

    # progress: a user completes a question at most once.
    await progress(db).create_index(
        [("user_id", ASCENDING), ("question_id", ASCENDING)],
        unique=True,
        name="uq_user_question",
    )
    await progress(db).create_index([("user_id", ASCENDING)], name="ix_user")

    # daily_assignments: one doc per user per SGT day.
    await daily_assignments(db).create_index(
        [("user_id", ASCENDING), ("date", ASCENDING)], unique=True, name="uq_user_date"
    )
    await daily_assignments(db).create_index([("date", ASCENDING)], name="ix_date")

    # daily_global: one shared pick per SGT day (all users get these questions).
    await daily_global(db).create_index([("date", ASCENDING)], unique=True, name="uq_global_date")
