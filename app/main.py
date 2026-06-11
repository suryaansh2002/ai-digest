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
from app.scheduler import make_scheduler
from app.bot.telegram import handle_update, set_my_commands

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger(__name__)

scheduler = make_scheduler()


def _next_run_iso(job_id: str = "daily_digest") -> str | None:
    job = scheduler.get_job(job_id)
    if job and job.next_run_time:
        return job.next_run_time.isoformat()
    return None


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
    scheduler.start()
    log.info("[startup] scheduler running; tech %s; business %s; weekly %s",
             _next_run_iso("daily_digest"), _next_run_iso("daily_digest_business"),
             _next_run_iso("weekly_business"))
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(title="AI News Digest", lifespan=lifespan)
# Admin API + dashboard (operator tooling; ADMIN_KEY-gated). Dashboard at /admin/ui.
app.include_router(admin_router)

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
