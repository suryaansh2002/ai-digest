"""WhatsApp scheduler API, mounted at /wa by app/main.py, plus the poll loop app/main.py starts.

    POST   /wa/messages          {to, text, send_at, label?}   schedule a one-off message
    GET    /wa/messages?status=  list (default: pending)
    DELETE /wa/messages/{id}     cancel a pending one
    GET    /wa/status            session + queue state
    GET    /wa/health            unauthenticated, no details

All but /health need ``x-api-key: $WA_API_KEY`` and fail CLOSED when it is unset.

This module never imports neonize. When something is due, the loop runs
``python -m wa_scheduler.send`` as a child process and waits for it.
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import re
import sys
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId
from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from wa_scheduler import store
from wa_scheduler.config import REPO_ROOT, settings
from wa_scheduler.notify import notify

log = logging.getLogger("wa-scheduler")

app = FastAPI(title="WhatsApp scheduler")


def _require_key(x_api_key: str | None) -> None:
    if not settings.api_key:
        raise HTTPException(503, "WA_API_KEY is not set; the WhatsApp scheduler is disabled")
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(401, "bad or missing x-api-key")


def _local(dt: datetime | None) -> str | None:
    return dt.astimezone(ZoneInfo(settings.display_timezone)).isoformat() if dt else None


def _out(doc: dict) -> dict[str, Any]:
    out = {k: v for k, v in doc.items() if k != "_id"}
    out["id"] = str(doc["_id"])
    for k, v in list(out.items()):
        if isinstance(v, datetime):
            out[k] = v.isoformat()
    out["send_at_local"] = _local(doc.get("send_at"))
    return out


class ScheduleRequest(BaseModel):
    to: str = Field(..., description="phone number WITH country code, e.g. +65 9123 4567")
    text: str = Field(..., min_length=1, max_length=4096)
    send_at: datetime = Field(..., description="ISO 8601 WITH a UTC offset")
    label: str | None = Field(default=None, max_length=80, description="who this is, for listings")

    @field_validator("to")
    @classmethod
    def _digits(cls, v: str) -> str:
        digits = re.sub(r"[\s\-().]", "", v).lstrip("+")
        if digits.startswith("00"):
            digits = digits[2:]
        if not re.fullmatch(r"[1-9]\d{7,14}", digits):
            raise ValueError("expected a full international number, e.g. +6591234567")
        return digits

    @field_validator("send_at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        # A naive time is ambiguous between SGT, UTC and wherever the caller is; refuse it.
        if v.tzinfo is None:
            raise ValueError("send_at needs a UTC offset, e.g. 2026-10-21T18:00:00+08:00")
        return v


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "auth_configured": bool(settings.api_key)}


@app.get("/status")
async def status(x_api_key: str | None = Header(default=None, alias="x-api-key")) -> dict[str, Any]:
    _require_key(x_api_key)
    st, paired, pending = await asyncio.gather(
        asyncio.to_thread(store.session_state),
        asyncio.to_thread(store.session_exists),
        asyncio.to_thread(store.messages().count_documents, {"status": "pending"}),
    )
    st.pop("_id", None)
    return {
        "database": settings.mongo_db,
        "sender_running_here": _loop_task is not None and not _loop_task.done(),
        "paired": paired,
        "session": {k: (_local(v) if isinstance(v, datetime) else v) for k, v in st.items()},
        "pending": pending,
    }


@app.post("/messages", status_code=201)
async def schedule(body: ScheduleRequest,
                   x_api_key: str | None = Header(default=None, alias="x-api-key")) -> dict[str, Any]:
    _require_key(x_api_key)
    if body.send_at < store.utcnow() - timedelta(minutes=2):
        raise HTTPException(422, f"send_at is in the past ({_local(body.send_at)})")
    doc = await asyncio.to_thread(store.insert_message, {
        "to": body.to, "text": body.text, "label": body.label,
        "send_at": body.send_at.astimezone(store.utcnow().tzinfo),
    })
    out = _out(doc)
    # Accept regardless, but say so loudly: the message will only fail at send time otherwise.
    warnings = []
    if not await asyncio.to_thread(store.session_exists):
        warnings.append("WhatsApp is not paired in this database; this will fail unless you pair first")
    elif (await asyncio.to_thread(store.session_state)).get("logged_out"):
        warnings.append("the linked device was logged out; re-pair or this will fail")
    if not settings.enabled:
        warnings.append("WA_ENABLED is off here; nothing will send from this server")
    out["warnings"] = warnings
    return out


@app.get("/messages")
async def list_messages(status: str | None = Query(default="pending"),
                        limit: int = Query(default=50, le=500),
                        x_api_key: str | None = Header(default=None, alias="x-api-key")) -> list[dict]:
    _require_key(x_api_key)
    if status == "all":
        status = None
    elif status not in store.STATUSES:
        raise HTTPException(422, f"status must be one of {store.STATUSES} or 'all'")
    return [_out(d) for d in await asyncio.to_thread(store.list_messages, status, limit)]


@app.delete("/messages/{msg_id}")
async def cancel(msg_id: str, x_api_key: str | None = Header(default=None, alias="x-api-key")) -> dict:
    _require_key(x_api_key)
    if not ObjectId.is_valid(msg_id):
        raise HTTPException(404, "no such message")
    doc = await asyncio.to_thread(store.cancel_message, msg_id)
    if doc:
        return _out(doc)
    existing = await asyncio.to_thread(store.get_message, msg_id)
    if not existing:
        raise HTTPException(404, "no such message")
    raise HTTPException(409, f"already {existing['status']}; only pending messages can be cancelled")


# ---------------- sender loop (started from app/main.py's lifespan) ----------------

_loop_task: asyncio.Task | None = None
_stop: asyncio.Event | None = None
_last_keepalive_try: datetime | None = None


async def _run_child(keepalive: bool) -> None:
    cmd = [sys.executable, "-m", "wa_scheduler.send"] + (["--keepalive"] if keepalive else [])
    proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(REPO_ROOT))
    try:
        code = await asyncio.wait_for(proc.wait(), settings.child_timeout_seconds)
        if code:
            log.warning("[wa] sender exited %s", code)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        log.error("[wa] sender killed after %ss", settings.child_timeout_seconds)


def _keepalive_due() -> bool:
    global _last_keepalive_try
    now = store.utcnow()
    if _last_keepalive_try and now - _last_keepalive_try < timedelta(hours=1):
        return False  # a failing keepalive retries hourly, not every poll
    if not store.session_exists():
        return False
    st = store.session_state()
    if st.get("logged_out"):
        return False
    last = st.get("last_connected_at")
    if last and now - last < timedelta(hours=settings.keepalive_hours):
        return False
    _last_keepalive_try = now
    return True


def _who(doc: dict) -> str:
    return f"{doc['label']} (+{doc['to']})" if doc.get("label") else f"+{doc['to']}"


async def _tick() -> None:
    late = await asyncio.to_thread(store.expire_late, timedelta(minutes=settings.max_late_minutes))
    stuck = await asyncio.to_thread(
        store.reap_stuck, timedelta(seconds=settings.child_timeout_seconds + 120))
    for doc in late:
        await asyncio.to_thread(notify, f"❌ WhatsApp to {_who(doc)} NOT sent — over "
                                        f"{settings.max_late_minutes} min late:\n{doc['text'][:200]}")
    for doc in stuck:
        await asyncio.to_thread(notify, f"⚠️ WhatsApp to {_who(doc)}: sender died mid-send, it "
                                        f"MAY have been delivered — check the chat:\n{doc['text'][:200]}")
    if await asyncio.to_thread(store.has_due):
        await _run_child(keepalive=False)
    elif await asyncio.to_thread(_keepalive_due):
        log.info("[wa] keepalive connect")
        await _run_child(keepalive=True)


async def _loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await _tick()
        except Exception:
            log.exception("[wa] tick failed")
        try:
            await asyncio.wait_for(stop.wait(), settings.poll_seconds)
        except asyncio.TimeoutError:
            pass


def start() -> None:
    global _loop_task, _stop
    _stop = asyncio.Event()
    _loop_task = asyncio.create_task(_loop(_stop))


async def stop() -> None:
    if _loop_task is None:
        return
    _stop.set()
    try:
        # Bounded well under Render's shutdown grace; a child mid-send is reaped as stuck later.
        await asyncio.wait_for(_loop_task, 20)
    except Exception:
        _loop_task.cancel()
