"""Claude Code <-> Telegram bridge, mounted at /claude by app/main.py.

    POST /claude/notify               hook -> Telegram   (X-Bridge-Secret)
    GET  /claude/reply/{session_id}   hook polls for my reply (X-Bridge-Secret); 204 when none
    GET  /claude/health               unauthenticated; wakes a sleeping Render instance
    POST /claude/telegram/webhook     Telegram -> here   (X-Telegram-Bot-Api-Secret-Token)

The webhook lives under /claude (not /telegram/webhook as the spec says) because the digest
bot already owns /telegram/webhook at the root of this same process.

Routing is keyed on session_id throughout; see store.py / handlers.py.
"""
from __future__ import annotations

import logging
from typing import Literal

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ValidationError

from claude_bridge import handlers, store, telegram as tg
from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

app = FastAPI(title="Claude Code <-> Telegram bridge")

MAX_SESSION_ID = 128


class Unauthorized(Exception):
    pass


@app.exception_handler(Unauthorized)
async def _unauthorized(_request: Request, _exc: Unauthorized) -> Response:
    # Empty body on purpose: nothing to tell a caller who guessed wrong.
    return Response(status_code=401)


def _require_secret(supplied: str | None) -> None:
    """401 with NO detail on a missing/wrong secret (and when none is configured)."""
    if not handlers.secrets_match(supplied, settings.shared_secret):
        raise Unauthorized


class NotifyRequest(BaseModel):
    session_id: str
    project: str = "unknown"
    branch: str | None = None
    kind: Literal["stop", "notification"] = "stop"
    message: str = ""


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.post("/notify")
async def notify(request: Request,
                 x_bridge_secret: str | None = Header(default=None, alias="X-Bridge-Secret")):
    _require_secret(x_bridge_secret)

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.max_body_bytes:
        return JSONResponse({"ok": False}, status_code=413)
    raw = await request.body()
    if len(raw) > settings.max_body_bytes:
        return JSONResponse({"ok": False}, status_code=413)
    try:
        body = NotifyRequest.model_validate_json(raw)
    except ValidationError:
        return JSONResponse({"ok": False}, status_code=422)
    if not body.session_id or len(body.session_id) > MAX_SESSION_ID:
        return JSONResponse({"ok": False}, status_code=422)

    session = await store.upsert_session(body.session_id, project=body.project, branch=body.branch)
    tag = session["short_tag"]

    if body.kind == "notification":
        text = tg.format_notification(session["project"], tag)
    else:
        text = tg.format_stop(session["project"], session["branch"], tag, body.message)

    message_id = await tg.send(settings.chat_id, text) if settings.chat_id else None
    if message_id is None:
        log.error("[bridge] notify for #%s: Telegram send failed", tag)
        return JSONResponse({"ok": False}, status_code=502)

    await store.save_message_map(message_id, body.session_id)
    log.info("[bridge] notify %s for #%s -> telegram message %s", body.kind, tag, message_id)
    return {"ok": True, "short_tag": tag, "telegram_message_id": message_id}


@app.get("/reply/{session_id}")
async def reply(session_id: str,
                x_bridge_secret: str | None = Header(default=None, alias="X-Bridge-Secret")):
    _require_secret(x_bridge_secret)
    if len(session_id) > MAX_SESSION_ID:
        return JSONResponse({"ok": False}, status_code=422)

    session = await store.upsert_session(session_id, polled=True)
    doc = await store.pop_reply(session_id)
    if doc is None:
        return Response(status_code=204)
    # The hook stops polling once it has a reply (Claude resumes), so don't let the session
    # keep counting as "waiting" for the rest of the window.
    await store.mark_not_waiting(session_id)
    log.info("[bridge] reply delivered to #%s (%s)", session["short_tag"], doc["kind"])
    return {"kind": doc["kind"], "text": doc["text"]}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(
        default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    if not handlers.secrets_match(x_telegram_bot_api_secret_token, settings.webhook_secret):
        raise Unauthorized
    # Authenticated: ALWAYS answer 200, even if handling blows up, or Telegram retries the
    # same update over and over.
    try:
        update = await request.json()
        if isinstance(update, dict):
            await handlers.handle_update(update)
    except Exception:
        log.exception("[bridge] webhook handling failed")
    return {"ok": True}
