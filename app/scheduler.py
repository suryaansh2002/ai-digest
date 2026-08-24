import logging

from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pymongo import MongoClient

from app.config import settings
from app.digest.pipeline import run_pipeline
from app.digest.pipeline_business import run_pipeline as run_business_pipeline
from app.reports.weekly_run import run_weekly_business
from app.users.renewals import run_renewals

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
    # Weekly personalized report — generates per entitled business account (+ admin during the
    # trial), QA-gates, and delivers PDF by email + Telegram. Admin-only until real paid accounts.
    scheduler.add_job(
        run_weekly_business,
        CronTrigger(
            day_of_week=settings.weekly_cron_day_of_week,
            hour=settings.weekly_cron_hour,
            minute=settings.weekly_cron_minute,
            timezone="UTC",
        ),
        id="weekly_business",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    # Renewal / expiry sweep — daily. No-op while billing is OFF; once ON, nudges before expiry
    # and pauses lapsed subscriptions. See app/users/renewals.py.
    scheduler.add_job(
        run_renewals,
        CronTrigger(hour=settings.renewal_cron_hour, minute=settings.renewal_cron_minute,
                    timezone="UTC"),
        id="renewals",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    return scheduler


JOBSTORE_COLLECTION = "apscheduler_jobs"


def purge_persisted_jobs() -> int:
    """Delete every job doc from this app's APScheduler jobstore. Returns the count.

    Called at startup when ``settings.scheduler_enabled`` is off. The scheduler is
    never started in that case so nothing fires regardless, but a leftover job doc
    would be picked straight back up (and, within its misfire grace window, could
    fire once) the moment scheduling is re-enabled. Best-effort: startup must never
    fail because the purge did.
    """
    client = None
    try:
        client = MongoClient(settings.mongo_url)
        deleted = client[settings.effective_mongo_db][JOBSTORE_COLLECTION].delete_many({}).deleted_count
        log.info("[scheduler] purged %d persisted job(s) from %s.%s",
                 deleted, settings.effective_mongo_db, JOBSTORE_COLLECTION)
        return deleted
    except Exception:
        log.warning("[scheduler] could not purge persisted jobs", exc_info=True)
        return 0
    finally:
        if client is not None:
            client.close()
