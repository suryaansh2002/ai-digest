import logging

from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.pipeline import run_pipeline

log = logging.getLogger(__name__)


def make_scheduler() -> AsyncIOScheduler:
    jobstores = {
        "default": MongoDBJobStore(
            database=settings.mongo_db,
            collection="apscheduler_jobs",
            host=settings.mongo_url,
        )
    }
    scheduler = AsyncIOScheduler(jobstores=jobstores, timezone="UTC")
    scheduler.add_job(
        run_pipeline,
        CronTrigger(hour=settings.cron_hour, minute=settings.cron_minute, timezone="UTC"),
        id="daily_digest",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    return scheduler
