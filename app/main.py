import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import REPO_ROOT, settings
from app.db import articles, digests, init_indexes, users
from app.digest.pipeline import run_pipeline, usage_summary
from app.admin.admin_api import router as admin_router
from app.scheduler import make_scheduler, purge_persisted_jobs
from app.bot.telegram import handle_update, set_my_commands

# --- co-hosted sibling bots (mounted sub-apps; see lifespan + mounts below) ---
from dsa_bot.main import app as dsa_app
from dsa_bot import db as dsa_db, scheduler as dsa_sched, telegram as dsa_tg
from todo_bot.main import app as todo_app
from todo_bot import db as todo_db, reminders as todo_reminders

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


async def _bootstrap_admin() -> None:
    raw = settings.telegram_chat_id
    if not raw:
        return
    try:
        admin_id = int(raw)
    except (TypeError, ValueError):
        log.warning("TELEGRAM_CHAT_ID is not an int (%r); skipping admin bootstrap", raw)
        return
    await users.update_one(
        {"_id": admin_id},
        {
            "$set": {"active": True, "admin": True},
            "$setOnInsert": {
                "username": None,
                "first_name": None,
                "registered_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )
    log.info("[startup] bootstrap admin user chat_id=%s", admin_id)


async def _start_sibling_bots() -> None:
    """Boot the co-hosted bots (DSA, to-do) inside this process. Each is isolated:
    a failure to start one must never crash the digest or the other. Their FastAPI
    apps are mounted for routing; their startup (DB + scheduler) is driven here
    because Starlette does not run a mounted sub-app's own lifespan."""
    try:
        await dsa_db.init_db()
        if settings.scheduler_enabled:
            dsa_sched.start_scheduler()
        else:
            dsa_sched.purge_persisted_jobs()
            log.warning("[startup] dsa-bot cron DISABLED (scheduler_enabled=false)")
        log.info("[startup] dsa-bot ready (webhook /dsa/telegram/webhook)")
    except Exception:
        log.exception("[startup] dsa-bot failed to start — continuing without it")
    try:
        await todo_db.connect()
        try:
            from todo_bot import telegram as todo_tg
            await todo_tg.set_my_commands()
        except Exception:
            log.warning("[startup] todo-bot set_my_commands failed", exc_info=True)
        if settings.scheduler_enabled:
            todo_reminders.start_scheduler()
        else:
            todo_reminders.purge_persisted_jobs()
            log.warning("[startup] todo-bot reminders DISABLED (scheduler_enabled=false)")
        log.info("[startup] todo-bot ready (webhook /todo/telegram/webhook)")
    except Exception:
        log.exception("[startup] todo-bot failed to start — continuing without it")


async def _stop_sibling_bots() -> None:
    """Best-effort teardown of the co-hosted bots; never raises."""
    for label, fn in (
        ("dsa scheduler", lambda: dsa_sched.shutdown_scheduler()),
        ("todo scheduler", lambda: todo_reminders.stop_scheduler()),
    ):
        try:
            fn()
        except Exception:
            log.warning("[shutdown] %s failed", label, exc_info=True)
    for label, coro in (
        ("dsa telegram client", dsa_tg.close_client()),
        ("dsa db", dsa_db.close_db()),
        ("todo db", todo_db.close()),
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
    from app.users.runtime_flags import load_flags
    await load_flags()
    await _bootstrap_admin()
    await set_my_commands()
    if settings.scheduler_enabled:
        scheduler.start()
        log.info("[startup] scheduler running; tech %s; business %s; weekly %s",
                 _next_run_iso("daily_digest"), _next_run_iso("daily_digest_business"),
                 _next_run_iso("weekly_business"))
    else:
        # Cron is off across the whole process (config/config.yaml: scheduler_enabled).
        # The scheduler object still exists (so /health and _next_run_iso keep working,
        # reporting no next run) but is never started, and the persisted jobs are dropped
        # so nothing can fire from the jobstore. Webhooks + on-demand runs are unaffected.
        purge_persisted_jobs()
        log.warning("[startup] scheduler DISABLED (scheduler_enabled=false) — no daily "
                    "digest, weekly report, or renewals cron will run")
    await _start_sibling_bots()
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        await _stop_sibling_bots()


app = FastAPI(title="AI News Digest", lifespan=lifespan)
# Admin API + dashboard (operator tooling; ADMIN_KEY-gated). Dashboard at /admin/ui.
app.include_router(admin_router)

# Co-hosted bots, mounted for routing. Each keeps its own webhook + endpoints under
# its prefix (e.g. /dsa/telegram/webhook, /todo/telegram/webhook). Their startup is
# driven from this app's lifespan (_start_sibling_bots), not their own.
app.mount("/dsa", dsa_app)
app.mount("/todo", todo_app)

# --- marketing landing page, served at the root URL ---
SITE_DIR = REPO_ROOT / "site"
(SITE_DIR / "assets").mkdir(parents=True, exist_ok=True)  # ensure the mount dir exists
app.mount("/assets", StaticFiles(directory=str(SITE_DIR / "assets")), name="assets")


@app.get("/", response_class=HTMLResponse)
async def landing():
    """Public marketing page. Auto-fills the bot link from TELEGRAM_BOT_USERNAME if set."""
    html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    if settings.telegram_bot_username:
        html = html.replace("YourBotUsername", settings.telegram_bot_username.lstrip("@"))
    return HTMLResponse(html)


def _require_api_key(x_api_key: str | None) -> None:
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
async def list_digests(limit: int = Query(default=30, ge=1, le=200)):
    cursor = (
        digests.find({}, {"markdown": 0})
        .sort("date", -1)
        .limit(limit)
    )
    return [doc async for doc in cursor]


@app.get("/digests/{date}")
async def get_digest(date: str):
    doc = await digests.find_one({"_id": date})
    if not doc:
        raise HTTPException(status_code=404, detail="not found")
    return doc


@app.get("/articles")
async def list_articles(
    q: str | None = None,
    min_score: int | None = None,
    source: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
):
    query: dict = {}
    if q:
        query["$or"] = [
            {"title": {"$regex": q, "$options": "i"}},
            {"summary": {"$regex": q, "$options": "i"}},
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
async def usage(days: int = Query(default=7, ge=1, le=365)):
    return await usage_summary(days)


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(
        default=None, alias="x-telegram-bot-api-secret-token"
    ),
):
    if (
        settings.telegram_webhook_secret
        and x_telegram_bot_api_secret_token != settings.telegram_webhook_secret
    ):
        raise HTTPException(status_code=401, detail="invalid webhook secret")
    update = await request.json()
    return await handle_update(update)
