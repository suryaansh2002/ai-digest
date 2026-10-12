import os
import asyncio
import logging
import re
from contextlib import asynccontextmanager
from datetime import date as date_cls

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request

from app.config import crons_allowed_here, settings
from app.db import articles, digests, init_indexes, mark_update_processed
from app.digest.pipeline import run_pipeline, usage_summary
from app.scheduler import make_scheduler, prune_unknown_jobs, purge_persisted_jobs
from app.bot.telegram import handle_update, set_my_commands

# --- co-hosted sibling bot (mounted sub-app; see lifespan + mount below) ---
from todo_bot.main import app as todo_app
from todo_bot import db as todo_db, reminders as todo_reminders

# --- co-hosted GitHub PR auto-approver (mounted sub-app). Unlike the to-do bot it
# needs no startup hook at all: no database, no scheduler, no Telegram webhook to
# register. Its only state is the committed config/github_accounts.yaml, read on
# demand, so mounting it is the entire integration. ---
from gh_approver.main import app as gh_app

# --- co-hosted job-application bot (mounted sub-app). Like the to-do bot, needs
# its own Mongo connection started from this app's lifespan (see below); unlike
# it, has no Telegram webhook of its own — alerts/commands route through THIS
# bot (app/bot/telegram.py), not a second bot token. See CLAUDE.md's AutoApply
# section for what runs where. ---
from autoapply.main import app as autoapply_app
from autoapply import db as autoapply_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger(__name__)

scheduler = make_scheduler()


def _next_run_iso(job_id: str = "daily_digest") -> str | None:
    """Next fire time for a job, or None when there isn't one.

    With scheduling disabled the scheduler is never started, so its jobs are still
    "pending" and have no ``next_run_time`` attribute at all (accessing it raises).
    Short-circuit on a stopped scheduler so /health keeps answering.
    """
    if not scheduler.running:
        return None
    job = scheduler.get_job(job_id)
    next_run = getattr(job, "next_run_time", None) if job else None
    return next_run.isoformat() if next_run else None



async def _start_sibling_bots() -> None:
    """Boot the co-hosted to-do bot inside this process. It is isolated: a failure
    to start it must never crash the digest. Its FastAPI app is mounted for routing;
    its startup (DB + scheduler) is driven here because Starlette does not run a
    mounted sub-app's own lifespan."""
    try:
        await todo_db.connect()
        try:
            from todo_bot import telegram as todo_tg
            await todo_tg.set_my_commands()
        except Exception:
            log.warning("[startup] todo-bot set_my_commands failed", exc_info=True)
        task_nags = settings.scheduler_enabled and settings.todo_reminders_enabled
        habit_cards = settings.scheduler_enabled and settings.todo_habit_cards_enabled
        if not crons_allowed_here():
            # NOT an early return: the rest of sibling startup (autoapply's db)
            # must still run — a `return` here left autoapply unconnected.
            log.warning("[startup] todo-bot schedules NOT started: dev run (APP_ENV=%s). Its "
                        "jobstore is SHARED with prod, so it is also left untouched.",
                        settings.app_env)
        elif task_nags or habit_cards:
            todo_reminders.start_scheduler(task_nags=task_nags, habit_cards=habit_cards)
            log.info("[startup] todo-bot schedules: task nags=%s, habit cards=%s",
                     task_nags, habit_cards)
        else:
            todo_reminders.purge_persisted_jobs()
            log.warning("[startup] todo-bot schedules DISABLED (scheduler_enabled=%s, "
                        "todo_reminders_enabled=%s, todo_habit_cards_enabled=%s)",
                        settings.scheduler_enabled, settings.todo_reminders_enabled,
                        settings.todo_habit_cards_enabled)
        log.info("[startup] todo-bot ready (webhook /todo/telegram/webhook)")
    except Exception:
        log.exception("[startup] todo-bot failed to start — continuing without it")

    try:
        await autoapply_db.connect()
        log.info("[startup] autoapply db ready (mounted at /autoapply, no webhook of its own)")
        # The job loop runs on the owner's Mac (vendor/autoapply-bot/scripts/runner.py),
        # never on Render. AUTOAPPLY_RUN_IN_PROCESS=1 runs the same runner
        # inside this server instead — local single-process testing only.
        if os.environ.get("AUTOAPPLY_RUN_IN_PROCESS", "").strip() in ("1", "true", "yes"):
            from autoapply import control as autoapply_control
            _sibling_tasks["autoapply_runner_stop"] = asyncio.Event()
            _sibling_tasks["autoapply_runner"] = asyncio.create_task(
                autoapply_control.run_runner(_sibling_tasks["autoapply_runner_stop"]))
            log.info("[startup] autoapply runner running IN this process (AUTOAPPLY_RUN_IN_PROCESS)")
    except Exception:
        log.exception("[startup] autoapply db failed to connect — continuing without it")


_sibling_tasks: dict = {}


async def _stop_sibling_bots() -> None:
    """Best-effort teardown of the co-hosted bot; never raises."""
    if "autoapply_runner" in _sibling_tasks:
        _sibling_tasks["autoapply_runner_stop"].set()
        try:
            await asyncio.wait_for(_sibling_tasks.pop("autoapply_runner"), timeout=120)
        except Exception:
            log.warning("[shutdown] autoapply runner didn't stop cleanly", exc_info=True)
    for label, fn in (
        ("todo scheduler", lambda: todo_reminders.stop_scheduler()),
    ):
        try:
            fn()
        except Exception:
            log.warning("[shutdown] %s failed", label, exc_info=True)

    # Stop the autoapply bot loop (if running) BEFORE closing its db connection —
    # its own shutdown path writes a final heartbeat and needs Mongo still up.
    try:
        from autoapply import bot_loop as autoapply_loop
        await autoapply_loop.stop_loop()
    except Exception:
        log.warning("[shutdown] autoapply loop failed to stop", exc_info=True)

    for label, coro in (
        ("todo db", todo_db.close()),
        ("autoapply db", autoapply_db.close()),
    ):
        try:
            await coro
        except Exception:
            log.warning("[shutdown] %s failed", label, exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info(
        "[startup] APP_ENV=%s -> MongoDB=%r%s",
        settings.app_env,
        settings.effective_mongo_db,
        "" if settings.is_prod else "  (dev DB; prod is isolated)",
    )
    await init_indexes()
    await set_my_commands()
    if not crons_allowed_here():
        log.warning("[startup] scheduler NOT started: dev run (APP_ENV=%s) — no digest cron. "
                    "Set DEV_RUN_SCHEDULERS=1 to run crons locally on purpose.", settings.app_env)
    elif settings.scheduler_enabled:
        scheduler.start()
        prune_unknown_jobs(scheduler)   # drop jobs from builds that defined more than this one
        log.info("[startup] scheduler running; next digest %s", _next_run_iso())
    else:
        # Cron is off across the whole process (config/config.yaml: scheduler_enabled).
        # The scheduler object still exists (so /health and _next_run_iso keep working,
        # reporting no next run) but is never started, and the persisted jobs are dropped
        # so nothing can fire from the jobstore. Webhooks + on-demand runs are unaffected.
        purge_persisted_jobs()
        log.warning("[startup] scheduler DISABLED (scheduler_enabled=false) — "
                    "no daily digest cron will run")
    await _start_sibling_bots()
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        await _stop_sibling_bots()


app = FastAPI(title="AI News Digest", lifespan=lifespan)

# Co-hosted to-do bot, mounted for routing. It keeps its own webhook + endpoints
# under its prefix (/todo/telegram/webhook). Its startup is driven from this app's
# lifespan (_start_sibling_bots), not its own.
app.mount("/todo", todo_app)

# GitHub PR auto-approver: POST /gh/approve (x-api-key), GET /gh/health.
app.mount("/gh", gh_app)

# Job-application bot: GET/PATCH /autoapply/api/* (Authorization: Bearer
# AUTOAPPLY_API_KEY), GET /autoapply/api/health (unauthenticated). No webhook
# of its own — its Telegram commands/notifications (/autoapply
# status|start|stop|pause|resume, review/login-gate buttons) are handled by
# the TO-DO bot (todo_bot/main.py -> autoapply.telegram_bridge), owner-gated via
# TODO_OWNER_USER_ID — corrected 2026-09-26, this used to be wired through
# THIS bot, which was the wrong one.
app.mount("/autoapply", autoapply_app)

def _require_api_key(x_api_key: str | None) -> None:
    """Static x-api-key gate for POST /run and every archive read (/digests, /articles,
    /usage — the reads were open until 2026-10-13). Fails OPEN when API_KEY is unset;
    that is acceptable here and deliberately NOT how gh_approver's gate works."""
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="invalid api key")


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    return {"ok": True, "next_run": _next_run_iso()}


@app.post("/run")
async def run(x_api_key: str | None = Header(default=None, alias="x-api-key")):
    _require_api_key(x_api_key)
    result = await run_pipeline()
    return result


@app.get("/digests")
async def list_digests(
    limit: int = Query(default=30, ge=1, le=200),
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
):
    _require_api_key(x_api_key)
    cursor = (
        digests.find({}, {"markdown": 0})
        .sort("date", -1)
        .limit(limit)
    )
    return [doc async for doc in cursor]


@app.get("/digests/{date}")
async def get_digest(
    date: str,
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
):
    _require_api_key(x_api_key)
    doc = await digests.find_one({"_id": date})
    if not doc:
        raise HTTPException(status_code=404, detail="not found")
    return doc


@app.get("/digest/{date}")
async def get_digest_json(
    date: str,
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
):
    """Structured (non-markdown) JSON view of one day's prepared digest, gated by
    the same static x-api-key as POST /run. Unlike GET /digests/{date} (the raw
    Mongo doc), this resolves article_ids into the actual items, in digest order."""
    _require_api_key(x_api_key)
    try:
        date_cls.fromisoformat(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")

    doc = await digests.find_one({"_id": date})
    if not doc:
        raise HTTPException(status_code=404, detail="no digest for that date")

    article_ids = doc.get("article_ids", [])
    cursor = articles.find(
        {"_id": {"$in": article_ids}},
        {"title": 1, "url": 1, "source": 1, "category": 1, "score": 1,
         "brief": 1, "published": 1},
    )
    by_id = {a["_id"]: a async for a in cursor}
    items = [
        {
            "rank": idx,
            "title": a.get("title"),
            "url": a.get("url"),
            "source": a.get("source"),
            "category": a.get("category") or None,
            "score": a.get("score"),
            "brief": a.get("brief"),
            "published": a.get("published"),
        }
        for idx, aid in enumerate(article_ids, 1)
        if (a := by_id.get(aid)) is not None
    ]

    return {
        "date": doc.get("date", date),
        "created_at": doc.get("created_at"),
        "count": len(items),
        "stats": doc.get("stats", {}),
        "items": items,
    }


@app.get("/articles")
async def list_articles(
    q: str | None = None,
    min_score: int | None = None,
    source: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
):
    _require_api_key(x_api_key)
    query: dict = {}
    if q:
        # Literal substring match: `q` is user input, so it must not be a regex
        # (an unescaped `.*` or `(a+)+` reached Mongo directly until 2026-10-13).
        pattern = re.escape(q)
        query["$or"] = [
            {"title": {"$regex": pattern, "$options": "i"}},
            {"summary": {"$regex": pattern, "$options": "i"}},
        ]
    if min_score is not None:
        query["score"] = {"$gte": min_score}
    if source:
        query["source"] = source

    cursor = (
        articles.find(query)
        .sort([("score", -1), ("fetched_at", -1)])
        .limit(limit)
    )
    return [doc async for doc in cursor]


@app.get("/usage")
async def usage(
    days: int = Query(default=7, ge=1, le=365),
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
):
    _require_api_key(x_api_key)
    return await usage_summary(days)


async def _safe_handle_update(update: dict) -> None:
    """Background entrypoint — swallows its own errors (there is no response left to fail)."""
    try:
        await handle_update(update)
    except Exception:
        log.exception("telegram update handler failed (update_id=%s)", update.get("update_id"))


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_telegram_bot_api_secret_token: str | None = Header(
        default=None, alias="x-telegram-bot-api-secret-token"
    ),
):
    """Mirrors todo_bot's webhook (2026-10-13): ack with 200 immediately, dedupe on
    update_id, run the handler in the background. It used to await handle_update
    inline with no dedup, so a slow /ask (reasoning model, 10s+) made Telegram
    retry the update and the command ran again — and a handler exception became a
    500, which Telegram also retries."""
    if (
        settings.telegram_webhook_secret
        and x_telegram_bot_api_secret_token != settings.telegram_webhook_secret
    ):
        raise HTTPException(status_code=401, detail="invalid webhook secret")
    try:
        update = await request.json()
        if not isinstance(update, dict):
            return {"ok": True}
        update_id = update.get("update_id")
        if update_id is not None and not await mark_update_processed(update_id):
            log.info("skipping duplicate telegram update_id %s", update_id)
            return {"ok": True}
        background_tasks.add_task(_safe_handle_update, update)
    except Exception:
        log.exception("error queuing telegram update")
    return {"ok": True}
