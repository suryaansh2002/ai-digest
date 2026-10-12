from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

client = AsyncIOMotorClient(settings.mongo_url)
db = client[settings.effective_mongo_db]

articles = db["articles"]
digests = db["digests"]
llm_usage = db["llm_usage"]

# Legacy: the "AI for Professionals" edition had its own collections until the two dailies
# merged (2026-09-05). Nothing writes these any more — `articles_business` is still READ by
# /ask and search so months of already-scored items stay answerable.
articles_business = db["articles_business"]

# Per-(edition, date) run locks (idempotency: stop overlapping scheduled + manual
# runs from double-broadcasting) and per-source zero-streak tracking (dead-feed
# alerting). Keyed by _id, so no extra indexes are needed.
runs = db["runs"]
source_health = db["source_health"]

# Full per-chat message transcript (inbound + outbound). One doc per message; indexed by
# (chat_id, ts) for chronological per-chat reads.
messages = db["messages"]

# Deep-read cache, keyed by article _id: the first tap generates the breakdown (live fetch + one
# LLM call) and stores it here; later taps get the identical cached HTML for free. Shared across
# editions (article _id derives from the URL). TTL-expired so stale pages refresh.
deepreads = db["deepreads"]
DEEPREAD_TTL_DAYS = 14

# Accounts — READ-ONLY here. The signup/entitlement/billing SYSTEM that wrote this collection
# was deleted (2026-09-05); nothing in this codebase writes to it any more. Re-opened 2026-09-10
# so app/bot/telegram.py's `_extra_recipient_ids` can deliver the daily digest to the comped
# friends who were already active+comp in here (Shivansh, Rishabh, Shekhar) — see that function's
# docstring. Edit a person's `status`/`comp` fields directly in Mongo to add/remove a recipient.
accounts = db["accounts"]

# Webhook idempotency (added 2026-10-13, mirroring todo_bot/db.py): Telegram retries an
# update until it gets a 200, so a slow handler used to re-run the same command. One doc
# per update_id, unique, TTL-expired once retries can no longer arrive.
processed_updates = db["processed_updates"]
PROCESSED_UPDATE_TTL_SECONDS = 24 * 3600

# Reader feedback (added 2026-10-13): one doc per (user, article) from the 👍/👎 buttons under
# a digest — `verdict` is "up" | "down", re-votes overwrite. The scorer reads the most recent
# few as few-shot guidance (see app/digest/pipeline.py `_feedback_guidance`).
feedback = db["feedback"]

# NOTE: payments / app_settings / bot_state / reports / users still exist in Mongo too — the
# product scaffolding that wrote them was removed, not their data.


async def init_indexes() -> None:
    await articles.create_index("fetched_at")
    await articles.create_index([("score", -1), ("fetched_at", -1)])
    await articles.create_index("source")
    await digests.create_index("date")
    await llm_usage.create_index("ts")
    await llm_usage.create_index("task")
    await messages.create_index([("chat_id", 1), ("ts", 1)])
    await deepreads.create_index("created_at", expireAfterSeconds=DEEPREAD_TTL_DAYS * 86400)
    await processed_updates.create_index("update_id", unique=True)
    await processed_updates.create_index(
        "created_at", expireAfterSeconds=PROCESSED_UPDATE_TTL_SECONDS
    )
    await feedback.create_index("ts")
    await feedback.create_index([("user_id", 1), ("article_id", 1)], unique=True)


async def mark_update_processed(update_id: int) -> bool:
    """Record a Telegram update_id. True = newly seen (process it); False = a retry or
    duplicate (skip it). Atomic via the unique index. If the write itself fails for any
    other reason (DB unreachable) the update is PROCESSED, not dropped — losing a command
    is worse than the rare double-run this guard exists to prevent."""
    from datetime import datetime, timezone
    from pymongo.errors import DuplicateKeyError
    try:
        await processed_updates.insert_one(
            {"update_id": update_id, "created_at": datetime.now(timezone.utc)}
        )
        return True
    except DuplicateKeyError:
        return False
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("mark_update_processed failed (%s); processing anyway", e)
        return True
