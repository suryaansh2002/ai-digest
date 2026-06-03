import logging

from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.pipeline import run_pipeline
from app.pipeline_business import run_pipeline as run_business_pipeline

log = logging.getLogger(__name__)


def make_scheduler() -> AsyncIOScheduler:
    jobstores = {
        "default": MongoDBJobStore(
            database=settings.effective_mongo_db,
            collection="apscheduler_jobs",
            host=settings.mongo_url,
        )
    }
    scheduler = AsyncIOScheduler(jobstores=jobstores, timezone="UTC")
    # Tech "deep-tech" digest — broadcasts to all subscribers.
    scheduler.add_job(
        run_pipeline,
        CronTrigger(hour=settings.cron_hour, minute=settings.cron_minute, timezone="UTC"),
        id="daily_digest",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    # "AI for Professionals" digest — runs 30 min later, ADMIN-ONLY delivery
    # (run_business_pipeline()'s default path sends only to admins, never broadcasts).
    scheduler.add_job(
        run_business_pipeline,
        CronTrigger(
            hour=settings.business_cron_hour,
            minute=settings.business_cron_minute,
            timezone="UTC",
        ),
        id="daily_digest_business",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    return scheduler
