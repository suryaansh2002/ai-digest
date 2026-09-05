from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

client = AsyncIOMotorClient(settings.mongo_url)
db = client[settings.effective_mongo_db]

articles = db["articles"]
digests = db["digests"]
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

# Full per-chat message transcript (inbound + outbound). One doc per message; indexed by
# (chat_id, ts) for chronological per-chat reads.
messages = db["messages"]

# Deep-read cache, keyed by article _id: the first tap generates the breakdown (live fetch + one
# LLM call) and stores it here; later taps get the identical cached HTML for free. Shared across
# editions (article _id derives from the URL). TTL-expired so stale pages refresh.
deepreads = db["deepreads"]
DEEPREAD_TTL_DAYS = 14

# NOTE: the accounts / payments / app_settings / bot_state / reports / users collections still
# exist in Mongo — the product scaffolding that wrote them was removed, not their data, so a
# revived signup flow could still read the five real accounts that were registered.


async def init_indexes() -> None:
    await articles.create_index("fetched_at")
    await articles.create_index([("score", -1), ("fetched_at", -1)])
    await articles.create_index("source")
    await digests.create_index("date")
    await llm_usage.create_index("ts")
    await llm_usage.create_index("task")
    await articles_business.create_index("fetched_at")
    await articles_business.create_index([("score", -1), ("fetched_at", -1)])
    await digests_business.create_index("date")
    await messages.create_index([("chat_id", 1), ("ts", 1)])
    await deepreads.create_index("created_at", expireAfterSeconds=DEEPREAD_TTL_DAYS * 86400)
