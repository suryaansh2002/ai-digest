"""Mongo collections for the bridge (database ``claude_bridge``; ``claude_bridge_dev`` off prod).

Cleanup is done by Mongo itself with TTL indexes rather than a scheduler, so it survives
restarts and needs no cron: replies 24h, pending routes 1h, message map + sessions 7 days.
(Mongo's TTL monitor sweeps about once a minute, so deletion is "within a minute or so of".)
"""
from __future__ import annotations

import logging

from motor.motor_asyncio import AsyncIOMotorClient

from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

REPLY_TTL_S = 24 * 3600
PENDING_TTL_S = 3600
SESSION_TTL_S = 7 * 24 * 3600

_client: AsyncIOMotorClient | None = None


def database():
    """The bridge database. A function (not a module global) so tests can swap it out and so
    the client is only built once the event loop is running."""
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongo_url, tz_aware=True, serverSelectionTimeoutMS=15000)
    return _client[settings.mongo_db]


def sessions():
    return database()["bridge_sessions"]


def message_map():
    return database()["bridge_message_map"]


def replies():
    return database()["bridge_replies"]


def pending_routes():
    return database()["bridge_pending_routes"]


async def init_indexes() -> None:
    await sessions().create_index("short_tag", unique=True)
    await sessions().create_index("last_polled_at")
    await sessions().create_index("updated_at", expireAfterSeconds=SESSION_TTL_S)
    await message_map().create_index("created_at", expireAfterSeconds=SESSION_TTL_S)
    await replies().create_index([("session_id", 1), ("created_at", 1)])
    await replies().create_index("created_at", expireAfterSeconds=REPLY_TTL_S)
    await pending_routes().create_index("created_at", expireAfterSeconds=PENDING_TTL_S)
    log.info("[bridge] indexes ready (db %s)", settings.mongo_db)
