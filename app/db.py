from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

client = AsyncIOMotorClient(settings.mongo_url)
db = client[settings.effective_mongo_db]

articles = db["articles"]
digests = db["digests"]
users = db["users"]
llm_usage = db["llm_usage"]

# "AI for Professionals" edition — separate collections so its dedup/state is
# fully independent of the deep-tech pipeline.
articles_business = db["articles_business"]
digests_business = db["digests_business"]

# Per-(edition, date) run locks (idempotency: stop overlapping scheduled + manual
# runs from double-broadcasting) and per-source zero-streak tracking (dead-feed
# alerting). Keyed by _id, so no extra indexes are needed.
runs = db["runs"]
source_health = db["source_health"]

# Weekly personalized reports (Phase 3). _id = "<edition>:<recipient>:<week_end>", so
# re-generating a recipient's week upserts in place. The rendered PDF is stored inline as
# BSON binary — reports are tens of KB, far under the 16MB document cap at this scale.
reports = db["reports"]

# Phase 2 signup accounts (§8). Email-identified (_id = email), separate from the legacy
# chat_id-keyed `users` collection (bot subscribers, which have no email to migrate).
# telegram_chat_id is the real delivery key, set via the /start <token> bind.
accounts = db["accounts"]


async def init_indexes() -> None:
    await articles.create_index("fetched_at")
    await articles.create_index([("score", -1), ("fetched_at", -1)])
    await articles.create_index("source")
    await digests.create_index("date")
    await users.create_index("active")
    await llm_usage.create_index("ts")
    await llm_usage.create_index("task")
    await articles_business.create_index("fetched_at")
    await articles_business.create_index([("score", -1), ("fetched_at", -1)])
    await digests_business.create_index("date")
    await reports.create_index([("recipient", 1), ("week_end", -1)])
    await reports.create_index("generated_at")
    # accounts: _id is the email (unique by default). Index the Telegram delivery key
    # (sparse — null until bound) for the bot's chat_id -> account lookup.
    await accounts.create_index("telegram_chat_id", sparse=True)
    await accounts.create_index("status")
