from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

client = AsyncIOMotorClient(settings.mongo_url)
db = client[settings.mongo_db]

articles = db["articles"]
digests = db["digests"]
users = db["users"]
llm_usage = db["llm_usage"]


async def init_indexes() -> None:
    await articles.create_index("fetched_at")
    await articles.create_index([("score", -1), ("fetched_at", -1)])
    await articles.create_index("source")
    await digests.create_index("date")
    await users.create_index("active")
    await llm_usage.create_index("ts")
    await llm_usage.create_index("task")
