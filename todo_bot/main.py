"""FastAPI app: health check, Telegram webhook, optional debug endpoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Optional

from datetime import datetime, timezone

from fastapi import BackgroundTasks, FastAPI, Header, Query, Request, Response

from todo_bot import db, reminders, telegram, usage
from todo_bot.config import settings
from todo_bot.intent import ClearDoneOp, DeleteOp, IntentResult, parse_intent
from todo_bot.tasks import (
    apply_operations,
    clear_done,
    get_open_tasks,
    get_all_tasks,
    get_done_tasks,
    get_or_create_user,
    render_done_list,
    render_open_list,
    set_reminders,
    set_tz,
    today_for_tz,
    undo,
)
from todo_bot.transcribe import transcribe

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("voice-todo")

# How many destructive items before we require a Yes/No confirmation.
CONFIRM_DELETE_THRESHOLD = 2

# Pending confirmations keyed by user id (single always-on machine).
_pending: dict[int, IntentResult] = {}

UNDO_PHRASES = {"undo", "undo that", "undo last", "undo last change", "revert"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    try:
        await telegram.set_my_commands()
    except Exception:  # noqa: BLE001 — non-fatal startup nicety
        log.warning("Could not set bot commands", exc_info=True)
    try:
        reminders.start_scheduler()
    except Exception:  # noqa: BLE001 — reminders are non-critical to core bot
        log.warning("Could not start reminder scheduler", exc_info=True)
    yield
    reminders.stop_scheduler()
    await db.close()


app = FastAPI(title="Voice To-Do Bot", lifespan=lifespan)


@app.api_route("/health", methods=["GET", "HEAD"])
async def health() -> dict[str, bool]:
    # Returns 200 on both GET and HEAD (Starlette drops the body for HEAD).
    return {"ok": True}


@app.get("/tasks")
async def debug_tasks(
    user_id: int = Query(...),
    status: Optional[str] = Query(None),
    x_api_key: Optional[str] = Header(None),
) -> Any:
    if not settings.api_key or x_api_key != settings.api_key:
        return Response(status_code=403)
    query: dict[str, Any] = {"user_id": user_id}
    if status:
        query["status"] = status
    docs = await db.tasks_col().find(query).sort("order", 1).to_list(length=None)
    for d in docs:
        d["_id"] = str(d["_id"])
        for k in ("created_at", "updated_at", "completed_at"):
            if d.get(k) is not None:
                d[k] = d[k].isoformat()
    return docs


@app.get("/usage")
async def debug_usage(
    user_id: Optional[int] = Query(None),
    x_api_key: Optional[str] = Header(None),
) -> Any:
    if not settings.api_key or x_api_key != settings.api_key:
        return Response(status_code=403)
    return await usage.totals(user_id=user_id)


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
) -> dict[str, bool]:
    # Validate the secret token; reject silently otherwise.
    if x_telegram_bot_api_secret_token != settings.telegram_webhook_secret:
        log.warning("Webhook called with bad secret token")
        return {"ok": True}

    try:
        update = await request.json()
        update_id = update.get("update_id")
        # Idempotency: skip retries/duplicates of an update we've already taken.
        if update_id is not None and not await usage.mark_update_processed(update_id):
            log.info("Skipping duplicate update_id %s", update_id)
            return {"ok": True}
        # Process out-of-band so we return 200 immediately (transcription + LLM can
        # take several seconds; a slow response makes Telegram retry the update).
        background_tasks.add_task(_safe_route_update, update)
    except Exception:  # noqa: BLE001 — never retry-storm Telegram
        log.exception("Error queuing update")
    # Always 200 so Telegram doesn't retry.
    return {"ok": True}


async def _safe_route_update(update: dict[str, Any]) -> None:
    """Background entrypoint — must swallow its own errors (no response to fail)."""
    try:
        await _route_update(update)
    except Exception:  # noqa: BLE001
        log.exception("Error handling update in background")


# --------------------------------------------------------------------------- #
# Routing
# --------------------------------------------------------------------------- #

async def _route_update(update: dict[str, Any]) -> None:
    if "callback_query" in update:
        await _handle_callback(update["callback_query"])
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return

    from_user = message.get("from") or {}
    user_id = from_user.get("id")
    chat_id = (message.get("chat") or {}).get("id")
    if user_id is None or chat_id is None:
        return

    # Allowlist enforcement.
    if not settings.is_allowed(user_id):
        log.info("Ignoring message from non-allowlisted user %s", user_id)
        return

    await get_or_create_user(user_id)

    if "text" in message:
        text = message["text"].strip()
        if text.startswith("/"):
            await _handle_command(chat_id, user_id, text)
        else:
            await _process_instruction(chat_id, user_id, text)
        return

    if "voice" in message or "audio" in message:
        media = message.get("voice") or message.get("audio")
        duration = float(media.get("duration") or 0)
        await _process_voice(chat_id, user_id, media["file_id"], duration)
        return


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

async def _handle_command(chat_id: int, user_id: int, text: str) -> None:
    parts = text.split(maxsplit=1)
    cmd = parts[0].lower().split("@")[0]  # strip @botname
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "/start":
        await telegram.send_message(
            chat_id,
            "👋 Hi! I'm your voice to-do bot.\n\n"
            "Send me a voice note like “add buy milk and call the landlord”, "
            "or type it. I'll keep your list and you can say things like "
            "“mark the milk one done”, “move the landlord task to the top”, or “undo”.\n\n"
            "Try /help for more.",
        )
    elif cmd == "/help":
        await telegram.send_message(
            chat_id,
            "Just send a voice note (or text) describing what to do:\n"
            "• “add buy milk by Friday”\n"
            "• “mark the dentist one done”\n"
            "• “delete the gym task”\n"
            "• “move groceries to the top”\n"
            "• “undo”\n\n"
            "Commands: /list /done /undo /clear /tz <Area/City> /cost /reminders [on|off]",
        )
    elif cmd == "/list":
        tasks = await get_open_tasks(user_id)
        await telegram.send_long(chat_id, render_open_list(tasks))
    elif cmd == "/done":
        tasks = await get_done_tasks(user_id)
        await telegram.send_long(chat_id, render_done_list(tasks))
    elif cmd == "/undo":
        ok = await undo(user_id)
        if ok:
            tasks = await get_open_tasks(user_id)
            await telegram.send_message(chat_id, "↩️ Undone.")
            await telegram.send_long(chat_id, render_open_list(tasks))
        else:
            await telegram.send_message(chat_id, "Nothing to undo.")
    elif cmd == "/clear":
        done = await get_done_tasks(user_id, limit=10_000)
        if not done:
            await telegram.send_message(chat_id, "No completed items to clear.")
            return
        _pending[user_id] = IntentResult(operations=[ClearDoneOp(action="clear_done")])
        await telegram.send_message(
            chat_id,
            f"Remove {len(done)} completed item(s)?",
            reply_markup=telegram.yes_no_keyboard("confirm:yes", "confirm:no"),
        )
    elif cmd == "/tz":
        if not arg:
            await telegram.send_message(chat_id, "Usage: /tz Asia/Singapore")
            return
        if await set_tz(user_id, arg):
            await telegram.send_message(chat_id, f"🌐 Timezone set to {arg}.")
        else:
            await telegram.send_message(chat_id, f"Unknown timezone: {arg}")
    elif cmd == "/cost":
        start_of_day = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        all_time = await usage.totals(user_id=user_id)
        today = await usage.totals(user_id=user_id, since=start_of_day)
        await telegram.send_message(chat_id, usage.render_cost(all_time, today))
    elif cmd == "/reminders":
        when = ", ".join(f"{h:02d}:{m:02d}" for h, m in settings.reminder_time_list)
        choice = arg.lower()
        if choice in ("on", "off"):
            await set_reminders(user_id, choice == "on")
            if choice == "on":
                await telegram.send_message(
                    chat_id, f"🔔 Daily reminders on — I'll ping you at {when} {settings.reminder_tz}."
                )
            else:
                await telegram.send_message(chat_id, "🔕 Daily reminders off.")
        else:
            user = await get_or_create_user(user_id)
            state = "off" if user.get("reminders_enabled", True) is False else "on"
            await telegram.send_message(
                chat_id,
                f"Daily reminders are {state} ({when} {settings.reminder_tz}).\n"
                "Use /reminders on or /reminders off.",
            )
    else:
        await telegram.send_message(chat_id, "Unknown command. Try /help.")


# --------------------------------------------------------------------------- #
# Voice / text instruction processing
# --------------------------------------------------------------------------- #

async def _process_voice(
    chat_id: int, user_id: int, file_id: str, duration: float = 0.0
) -> None:
    try:
        audio = await telegram.download_file(file_id)
        transcript = await transcribe(audio)
    except Exception:  # noqa: BLE001
        log.exception("Transcription failed")
        await telegram.send_message(chat_id, "⚠️ I couldn't process that audio. Please resend.")
        return

    # Track Whisper cost from the clip length Telegram reports (best-effort).
    if duration > 0:
        try:
            await usage.record_transcription(user_id, duration)
        except Exception:  # noqa: BLE001
            log.warning("Failed to record transcription usage", exc_info=True)

    if not transcript:
        await telegram.send_message(chat_id, "I couldn't hear anything — please resend.")
        return

    await _process_instruction(chat_id, user_id, transcript, echo_transcript=True)


async def _process_instruction(
    chat_id: int, user_id: int, transcript: str, echo_transcript: bool = False
) -> None:
    if echo_transcript:
        await telegram.send_message(chat_id, f"🎙️ “{transcript}”")

    # Direct undo shortcut.
    if transcript.strip().lower() in UNDO_PHRASES:
        ok = await undo(user_id)
        if ok:
            tasks = await get_open_tasks(user_id)
            await telegram.send_message(chat_id, "↩️ Undone.")
            await telegram.send_long(chat_id, render_open_list(tasks))
        else:
            await telegram.send_message(chat_id, "Nothing to undo.")
        return

    user = await get_or_create_user(user_id)
    tz = user.get("tz", settings.default_tz)
    today = today_for_tz(tz)
    current = await get_all_tasks(user_id)

    try:
        result = await parse_intent(transcript, current, today, tz, user_id=user_id)
    except Exception:  # noqa: BLE001
        log.exception("Intent parsing failed")
        await telegram.send_message(chat_id, "⚠️ Something went wrong understanding that. Try again.")
        return

    if result.needs_clarification:
        await telegram.send_message(
            chat_id, result.clarification_question or "Could you clarify what you meant?"
        )
        return

    if not result.operations:
        await telegram.send_message(chat_id, result.reply or "I didn't catch any actions there.")
        return

    # Confirmation gate for destructive bulk actions.
    if _needs_confirmation(result):
        _pending[user_id] = result
        await telegram.send_message(
            chat_id,
            (result.reply + "\n\n" if result.reply else "")
            + "This removes several items. Proceed?",
            reply_markup=telegram.yes_no_keyboard("confirm:yes", "confirm:no"),
        )
        return

    await _apply_and_reply(chat_id, user_id, result)


def _needs_confirmation(result: IntentResult) -> bool:
    has_clear = any(isinstance(op, ClearDoneOp) for op in result.operations)
    delete_count = sum(1 for op in result.operations if isinstance(op, DeleteOp))
    return has_clear or delete_count >= CONFIRM_DELETE_THRESHOLD


async def _apply_and_reply(chat_id: int, user_id: int, result: IntentResult) -> None:
    await apply_operations(user_id, result)
    if result.reply:
        await telegram.send_message(chat_id, result.reply)
    tasks = await get_open_tasks(user_id)
    await telegram.send_long(chat_id, render_open_list(tasks))


# --------------------------------------------------------------------------- #
# Callback queries (Yes/No confirmations)
# --------------------------------------------------------------------------- #

async def _handle_callback(cq: dict[str, Any]) -> None:
    from_user = cq.get("from") or {}
    user_id = from_user.get("id")
    data = cq.get("data", "")
    message = cq.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    cq_id = cq.get("id")

    if user_id is None or not settings.is_allowed(user_id):
        if cq_id:
            await telegram.answer_callback_query(cq_id, "Not allowed.")
        return

    await telegram.answer_callback_query(cq_id or "", "")

    if data == "confirm:yes":
        pending = _pending.pop(user_id, None)
        if not pending:
            await telegram.send_message(chat_id, "Nothing pending.")
            return
        await _apply_and_reply(chat_id, user_id, pending)
    elif data == "confirm:no":
        _pending.pop(user_id, None)
        await telegram.send_message(chat_id, "Cancelled — nothing changed.")
