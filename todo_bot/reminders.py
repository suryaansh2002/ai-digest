"""Daily reminder cron via APScheduler, persisted in MongoDB.

Two kinds of cron job (defaults: 08:00 and 21:00 Asia/Singapore), gated separately:
task nags DM each opted-in user their pending (open) tasks; habit cards DM each
user with habits their daily tick card. The bot is open (no allowlist). The schedule
is stored in the `apscheduler_jobs` collection in the same MongoDB, so job state
lives alongside the app's data.

Notes:
- The job runs in-process on the app's event loop, so the host must be awake at
  the trigger times; a sleeping instance misses them (misfire_grace_time below
  only covers a brief restart).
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
from todo_bot import habits as hb
from todo_bot.tasks import get_open_tasks, render_open_list, today_for_tz

log = logging.getLogger(__name__)

# What is ACTUALLY scheduled in this process. Tracked separately because the two
# kinds are gated independently: habit cards running does not mean the task nags
# are, and a UI that promised one because the other started would be lying.
_task_nags_live = False
_habit_cards_live = False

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


def _habit_header(hour: int) -> str:
    if hour < 12:
        return "\u2600\ufe0f Morning — here's today's habits:"
    return "\U0001F319 Evening — how did today go?"


async def send_habit_cards(slot_hour: int) -> None:
    """DM every user with habits their daily card, with tick buttons.

    Module-level so APScheduler can reference it by path for the persistent
    jobstore. Each user's "today" is resolved in THEIR timezone, so the card is
    never a day out for someone who set /tz.
    """
    header = _habit_header(slot_hour)
    users = await db.users_col().find({}).to_list(length=None)
    for u in users:
        uid = u["_id"]
        if u.get("habit_cards_enabled", True) is False:
            continue
        try:
            live = await hb.list_habits(uid)
            if not live:
                continue  # nothing to tick — don't send an empty card
            today = today_for_tz(u.get("tz", settings.default_tz))
            done = await hb.done_set(uid, today)
            if slot_hour < 12 and len(done) >= len(live):
                continue  # already finished today; the morning nudge is pointless
            st = await hb.stats(uid, live, today)
            body = hb.render_card(live, done, st, today)
            await telegram.send_long(
                uid, f"{header}\n\n{body}", reply_markup=hb.card_keyboard(live, done)
            )
        except Exception:  # noqa: BLE001 — one bad send must not stop the rest
            log.exception("Failed to send habit card to user %s", uid)


def reminders_live() -> bool:
    """Whether the TASK reminder cron is actually running in THIS process.

    The only honest source of truth: different flags gate this depending on whether
    the bot runs standalone or co-hosted under app.main, so callers that need to know
    (the onboarding welcome, /reminders) must ask what really happened.
    """
    return _task_nags_live


def habit_cards_live() -> bool:
    """Whether the daily habit cards are actually scheduled in THIS process."""
    return _habit_cards_live


def start_scheduler(task_nags: bool | None = None, habit_cards: bool | None = None) -> None:
    """Register the cron jobs. The two kinds are gated independently.

    The host decides: under app.main the gates come from config/config.yaml
    (todo_reminders_enabled / todo_habit_cards_enabled); standalone they default to
    this bot's own settings.
    """
    global _scheduler, _mongo_client

    if task_nags is None:
        task_nags = settings.enable_reminders
    if habit_cards is None:
        habit_cards = settings.enable_habit_cards

    task_times = settings.reminder_time_list if task_nags else []
    habit_times = settings.habit_card_time_list if habit_cards else []
    if not task_times and not habit_times:
        log.info("No reminder or habit-card jobs enabled; scheduler not started")
        purge_persisted_jobs()
        return
    if _scheduler is not None:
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

    wanted: set[str] = set()
    for fn, label, slots in (
        (send_daily_reminders, "daily_reminder", task_times),
        (send_habit_cards, "habit_card", habit_times),
    ):
        for hour, minute in slots:
            job_id = f"{label}_{hour:02d}{minute:02d}"
            wanted.add(job_id)
            _scheduler.add_job(
                fn,
                trigger=CronTrigger(hour=hour, minute=minute, timezone=tz),
                id=job_id,
                args=[hour],
                replace_existing=True,
                misfire_grace_time=MISFIRE_GRACE_SECONDS,
                coalesce=True,
            )
            log.info("Scheduled %s at %02d:%02d %s", job_id, hour, minute, settings.reminder_tz)

    # The Mongo jobstore outlives the code. replace_existing only covers ids we
    # still register, so a job from a build where the other kind was enabled would
    # otherwise reload and fire forever. Swept directly in the collection, BEFORE
    # start(): until the scheduler starts, APScheduler's get_jobs() only lists the
    # in-memory pending jobs (the jobstore is not opened yet), so the old loop here
    # never saw a persisted job at all — and sweeping after start() would leave a
    # window in which a stale job inside its misfire grace could still fire.
    _remove_stale_jobs(_mongo_client, wanted)

    _scheduler.start()
    global _task_nags_live, _habit_cards_live
    _task_nags_live = bool(task_times)
    _habit_cards_live = bool(habit_times)


def _remove_stale_jobs(client: MongoClient, wanted: set[str]) -> list[str]:
    """Delete every persisted job whose id this build does not register. Returns
    the ids removed. Best-effort: a failure here must never stop the scheduler."""
    try:
        col = client[settings.mongo_db][JOBSTORE_COLLECTION]
        stale = [d["_id"] for d in col.find({"_id": {"$nin": sorted(wanted)}}, {"_id": 1})]
        if stale:
            col.delete_many({"_id": {"$in": stale}})
            log.warning("Removed %d stale persisted job(s): %s", len(stale), ", ".join(stale))
        return stale
    except Exception:  # noqa: BLE001
        log.warning("Could not sweep stale persisted jobs", exc_info=True)
        return []


def purge_persisted_jobs() -> int:
    """Drop this bot's persisted APScheduler reminder jobs. Never raises.

    Used when the host process has scheduling disabled — see ``app.main``. The job
    docs would otherwise survive in Mongo and resume on the next enabled boot.
    """
    global _task_nags_live, _habit_cards_live
    _task_nags_live = _habit_cards_live = False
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
    global _scheduler, _mongo_client, _task_nags_live, _habit_cards_live
    _task_nags_live = _habit_cards_live = False
    if _scheduler is not None:
        # wait=True so the scheduler's jobstore polling fully stops before we
        # close the pymongo client it uses (avoids a "client after close" race).
        _scheduler.shutdown(wait=True)
        _scheduler = None
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None
