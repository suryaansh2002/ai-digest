"""APScheduler setup: two cron jobs in Asia/Singapore, persisted in a MongoDB
jobstore so a redeploy resumes them without duplicating or losing jobs.

Job callables are module-level so the jobstore can reference them by import path
(``app.scheduler:morning_job``). ``replace_existing=True`` keeps redeploys idempotent.
"""
from __future__ import annotations

import logging

from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pymongo import MongoClient

from . import db as dbmod
from . import handlers, leetcode
from . import telegram as tg
from .config import get_settings, today_str

log = logging.getLogger("dsa.scheduler")

MORNING_JOB_ID = "morning_send"
EVENING_JOB_ID = "evening_reminder"

_scheduler: AsyncIOScheduler | None = None


async def morning_job() -> None:
    """09:30 SGT — deliver each active user the POTD + 2 questions."""
    db = dbmod.get_db()
    potd = await leetcode.get_potd(force=True)  # refresh once for the new SGT day
    sent = 0
    async for user in dbmod.users(db).find({"status": "active"}):
        try:
            assignment = await handlers.ensure_assignment(db, user["_id"], potd)
            text, kb = await handlers.render_assignment(db, assignment)
            await tg.send_long(user["chat_id"], text, kb)
            sent += 1
        except Exception as exc:  # never let one user break the batch
            log.warning("morning send failed for user %s: %s", user.get("_id"), exc)
    log.info("morning job: sent to %d users", sent)


async def evening_job() -> None:
    """22:00 SGT — remind only users with open items from today's set."""
    db = dbmod.get_db()
    date = today_str()
    reminded = 0
    async for assignment in dbmod.daily_assignments(db).find({"date": date}):
        if not handlers.assignment_has_open(assignment):
            continue
        user = await dbmod.users(db).find_one({"_id": assignment["user_id"], "status": "active"})
        if not user:
            continue
        try:
            text, kb, any_open = await handlers.render_pending(
                db, assignment, "🌙 <b>Evening reminder — still open today</b>"
            )
            if any_open:
                await tg.send_long(user["chat_id"], text, kb)
                reminded += 1
        except Exception as exc:
            log.warning("evening reminder failed for user %s: %s", user.get("_id"), exc)
    log.info("evening job: reminded %d users", reminded)


def build_scheduler() -> AsyncIOScheduler:
    settings = get_settings()
    jobstores = {
        "default": MongoDBJobStore(
            database=settings.mongo_db,
            collection="apscheduler_jobs",
            host=settings.require_mongo(),
        )
    }
    scheduler = AsyncIOScheduler(jobstores=jobstores, timezone=settings.tz)
    scheduler.add_job(
        morning_job,
        trigger=CronTrigger(hour=settings.morning_hour, minute=settings.morning_minute, timezone=settings.tz),
        id=MORNING_JOB_ID,
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )
    scheduler.add_job(
        evening_job,
        trigger=CronTrigger(hour=settings.evening_hour, minute=settings.evening_minute, timezone=settings.tz),
        id=EVENING_JOB_ID,
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )
    return scheduler


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = build_scheduler()
        _scheduler.start()
    return _scheduler


def get_scheduler() -> AsyncIOScheduler | None:
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def next_run_times() -> dict[str, str | None]:
    if _scheduler is None:
        return {}
    out: dict[str, str | None] = {}
    for job in _scheduler.get_jobs():
        nrt = job.next_run_time
        out[job.id] = nrt.isoformat() if nrt else None
    return out


JOBSTORE_COLLECTION = "apscheduler_jobs"


def purge_persisted_jobs() -> int:
    """Drop this bot's persisted APScheduler jobs (morning send / evening reminder).

    Used when the host process has scheduling disabled — see ``app.main``. Without
    it the job docs survive in Mongo and resume on the next enabled boot. Never raises.
    """
    settings = get_settings()
    client = None
    try:
        client = MongoClient(settings.require_mongo())
        deleted = client[settings.mongo_db][JOBSTORE_COLLECTION].delete_many({}).deleted_count
        log.info("purged %d persisted job(s) from %s.%s", deleted, settings.mongo_db, JOBSTORE_COLLECTION)
        return deleted
    except Exception:
        log.warning("could not purge persisted jobs", exc_info=True)
        return 0
    finally:
        if client is not None:
            client.close()
