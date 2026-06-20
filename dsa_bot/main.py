"""FastAPI application: lifespan boots the DB + scheduler, exposes /health,
the Telegram webhook, and optional API-key-guarded read-only debug endpoints.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request

from . import admin
from . import db as dbmod
from . import handlers
from . import scheduler as sched
from . import telegram as tg
from .config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("dsa.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await dbmod.init_db()
    sched.start_scheduler()
    log.info("startup complete; next runs: %s", sched.next_run_times())
    try:
        yield
    finally:
        sched.shutdown_scheduler()
        await tg.close_client()
        await dbmod.close_db()


app = FastAPI(title="DSA Daily Bot", lifespan=lifespan)
app.include_router(admin.router)


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    # Accepts both GET and HEAD (uptime checks / Fly health probes use HEAD).
    return {"ok": True, "next_runs": sched.next_run_times()}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    # Validate the secret header on EVERY webhook call.
    if not tg.validate_webhook_secret(x_telegram_bot_api_secret_token):
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        update = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid json")
    if not isinstance(update, dict):
        raise HTTPException(status_code=400, detail="invalid update")
    try:
        await handlers.handle_update(update)
    except Exception as exc:
        # Swallow so Telegram doesn't hammer retries; we logged it.
        log.warning("update handling failed: %s", exc)
    return {"ok": True}


# --- optional read-only debug endpoints (guarded by API_KEY) ---

def _require_api_key(provided: str | None) -> None:
    expected = get_settings().api_key
    if not expected or provided != expected:
        raise HTTPException(status_code=401, detail="unauthorized")


@app.get("/debug/users")
async def debug_users(x_api_key: str | None = Header(default=None)):
    _require_api_key(x_api_key)
    db = dbmod.get_db()
    return {"count": await dbmod.users(db).count_documents({})}


@app.get("/debug/questions")
async def debug_questions(x_api_key: str | None = Header(default=None)):
    _require_api_key(x_api_key)
    db = dbmod.get_db()
    return {
        "total": await dbmod.questions(db).count_documents({}),
        "sheet1": await dbmod.questions(db).count_documents({"sheet": 1}),
        "sheet2": await dbmod.questions(db).count_documents({"sheet": 2}),
    }


@app.get("/debug/assignments")
async def debug_assignments(x_api_key: str | None = Header(default=None)):
    _require_api_key(x_api_key)
    db = dbmod.get_db()
    return {"count": await dbmod.daily_assignments(db).count_documents({})}
