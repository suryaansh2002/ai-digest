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

# Phase 2 signup accounts (§8). Telegram-first: _id = telegram chat_id (the user is known the
# moment they open the bot); email is a verified delivery attribute, not the identity. Separate
# from the legacy chat_id-keyed `users` collection (free bot subscribers).
accounts = db["accounts"]

# Manual-billing payment cycles (one doc per pending/active subscription period). See
# docs/PAYMENTS.md. Keyed by auto _id; queried by chat_id + status.
payments = db["payments"]

# Admin-toggleable runtime flags (e.g. billing on/off), a single doc _id="global". Lets the
# dashboard change behaviour live without a redeploy. See app/runtime_flags.py.
app_settings = db["app_settings"]

# Per-chat onboarding/conversation state (the bot FSM): _id = chat_id, holds the current step +
# any in-progress draft (chosen editions, partial questionnaire, pending email + code). Keyed by
# _id, no extra index needed.
bot_state = db["bot_state"]

# Full per-chat message transcript (inbound + outbound), for the admin dashboard. One doc per
# message; indexed by (chat_id, ts) for chronological per-chat reads.
messages = db["messages"]

# Deep-read cache, keyed by article _id: the first tap generates the breakdown (live fetch + one
# LLM call) and stores it here; everyone after gets the identical cached HTML for free. Shared
# across editions (article _id derives from the URL). TTL-expired so stale pages refresh.
deepreads = db["deepreads"]
DEEPREAD_TTL_DAYS = 14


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
    await payments.create_index([("chat_id", 1), ("status", 1)])
    await payments.create_index("status")
    await reports.create_index([("recipient", 1), ("week_end", -1)])
    await reports.create_index("generated_at")
    # accounts: _id is the email (unique by default). Index the Telegram delivery key
    # (sparse — null until bound) for the bot's chat_id -> account lookup.
    await accounts.create_index("email", sparse=True)
    await accounts.create_index("status")
    await messages.create_index([("chat_id", 1), ("ts", 1)])
    await deepreads.create_index("created_at", expireAfterSeconds=DEEPREAD_TTL_DAYS * 86400)
