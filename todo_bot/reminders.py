"""Daily reminder cron via APScheduler, persisted in MongoDB.

Two cron jobs (defaults: 08:00 and 21:00 Asia/Singapore) DM each allowlisted user
their pending (open) tasks. The schedule is stored in the `apscheduler_jobs`
collection in the same MongoDB, so job state lives alongside the app's data.

Notes:
- The job runs in-process on the app's event loop, so the host must stay awake at
  the trigger times (the Render keep-alive ping handles this on the free tier).
- `misfire_grace_time` lets a job still fire if the process was briefly down/
  restarting around the trigger time and comes back within the window.
"""
from __future__ import annotations

import logging
from typing import Optional
from zoneinfo import ZoneInfo

from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pymongo import MongoClient

from todo_bot import db, telegram
from todo_bot.config import settings
from todo_bot.tasks import get_open_tasks, render_open_list

log = logging.getLogger(__name__)

# Set once the cron jobs are really registered; read by reminders_live().
_reminders_live = False

JOBSTORE_COLLECTION = "apscheduler_jobs"
# If a run is missed (e.g. a deploy/restart), still fire if we recover within this.
MISFIRE_GRACE_SECONDS = 3600

_scheduler: Optional[AsyncIOScheduler] = None
_mongo_client: Optional[MongoClient] = None


def _slot_header(hour: int) -> str:
    if hour < 12:
        return "☀️ Good morning! Here's what's still on your list:"
    if hour < 18:
        return "🌤️ Afternoon check-in — still pending:"
    return "🌙 Evening check-in — still pending:"


async def send_daily_reminders(slot_hour: int) -> None:
    """DM every eligible user their open tasks. Called by the cron triggers.

    Must be a module-level function so APScheduler can reference it by path for
    the persistent (MongoDB) jobstore.
    """
    header = _slot_header(slot_hour)
    users = await db.users_col().find({}).to_list(length=None)
    for u in users:
        uid = u["_id"]
        # The bot is open to anyone; the only gate is the per-user opt-out.
        if u.get("reminders_enabled", True) is False:
            continue

        tasks = await get_open_tasks(uid)
        if not tasks:
            continue  # nothing pending — don't nag

        body = render_open_list(tasks)
        text = f"{header}\n\n{body}"
        try:
            # In a private chat the chat_id equals the user's numeric id.
            # Buttons here are the point of the nudge: clear it without typing back.
            await telegram.send_long(uid, text, reply_markup=telegram.task_keyboard(tasks))
        except Exception:  # noqa: BLE001 — one bad send shouldn't stop the rest
            log.exception("Failed to send reminder to user %s", uid)


def reminders_live() -> bool:
    """Whether the reminder cron is actually running in THIS process.

    The only honest source of truth: two different flags gate reminders depending on
    whether the bot runs standalone or co-hosted under app.main, so callers that need
    to know (the onboarding welcome) must ask what really happened, not read a flag.
    """
    return _reminders_live


def start_scheduler() -> None:
    """Build the scheduler with a MongoDB jobstore and register the cron jobs."""
    global _scheduler, _mongo_client

    if not settings.enable_reminders:
        log.info("Reminders disabled (ENABLE_REMINDERS=false)")
        return
    if _scheduler is not None:
        return

    times = settings.reminder_time_list
    if not times:
        log.warning("No valid reminder times configured; scheduler not started")
        return

    try:
        tz = ZoneInfo(settings.reminder_tz)
    except Exception:  # noqa: BLE001
        log.warning("Bad reminder_tz %r; falling back to UTC", settings.reminder_tz)
        tz = ZoneInfo("UTC")

    # APScheduler's MongoDB jobstore needs a synchronous pymongo client.
    _mongo_client = MongoClient(settings.mongo_url)
    jobstores = {
        "default": MongoDBJobStore(
            database=settings.mongo_db,
            collection=JOBSTORE_COLLECTION,
            client=_mongo_client,
        )
    }

    _scheduler = AsyncIOScheduler(jobstores=jobstores, timezone=tz)

    for hour, minute in times:
        job_id = f"daily_reminder_{hour:02d}{minute:02d}"
        _scheduler.add_job(
            send_daily_reminders,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=tz),
            id=job_id,
            args=[hour],
            replace_existing=True,
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
            coalesce=True,
        )
        log.info("Scheduled daily reminder %s at %02d:%02d %s", job_id, hour, minute, settings.reminder_tz)

    _scheduler.start()
    global _reminders_live
    _reminders_live = True


def purge_persisted_jobs() -> int:
    """Drop this bot's persisted APScheduler reminder jobs. Never raises.

    Used when the host process has scheduling disabled — see ``app.main``. The job
    docs would otherwise survive in Mongo and resume on the next enabled boot.
    """
    global _reminders_live
    _reminders_live = False
    client = None
    try:
        client = MongoClient(settings.mongo_url)
        deleted = client[settings.mongo_db][JOBSTORE_COLLECTION].delete_many({}).deleted_count
        log.info("Purged %d persisted reminder job(s) from %s.%s",
                 deleted, settings.mongo_db, JOBSTORE_COLLECTION)
        return deleted
    except Exception:  # noqa: BLE001 — purging must never break startup
        log.warning("Could not purge persisted reminder jobs", exc_info=True)
        return 0
    finally:
        if client is not None:
            client.close()


def stop_scheduler() -> None:
    global _scheduler, _mongo_client, _reminders_live
    _reminders_live = False
    if _scheduler is not None:
        # wait=True so the scheduler's jobstore polling fully stops before we
        # close the pymongo client it uses (avoids a "client after close" race).
        _scheduler.shutdown(wait=True)
        _scheduler = None
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None
