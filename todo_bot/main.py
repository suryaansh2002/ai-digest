"""FastAPI app: health check, Telegram webhook, optional debug endpoint."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Optional

from datetime import datetime, timezone

from fastapi import BackgroundTasks, FastAPI, Header, Query, Request, Response

from fastapi.responses import HTMLResponse

from todo_bot import dashboard, db, habits as hb, reminders, telegram, usage
from todo_bot.db import users_col
from todo_bot.config import crons_allowed_here, settings
from todo_bot.intent import (
    AddHabitOp,
    AddOp,
    CheckHabitOp,
    ClearDoneOp,
    CompleteOp,
    DeleteOp,
    IntentResult,
    RemoveHabitOp,
    UncheckHabitOp,
    parse_intent,
)
from todo_bot.names import display_name
from todo_bot.tasks import (
    apply_operations,
    get_task,
    count_open_tasks,
    ensure_user,
    list_users,
    mark_onboarded,
    mark_tip_sent,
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
    # Same dev-cron guard as app.main's lifespan: this standalone boot used to start
    # the reminder cron unconditionally, so a local `uvicorn todo_bot.main:app` could
    # DM every real user from a laptop (the jobstore is shared with prod).
    if not crons_allowed_here():
        log.warning("Reminder scheduler NOT started: dev run (APP_ENV=%s). The jobstore is "
                    "shared with prod and is left untouched; set DEV_RUN_SCHEDULERS=1 to run "
                    "crons locally on purpose.", os.environ.get("APP_ENV", "dev"))
    else:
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


@app.get("/admin")
async def admin_dashboard(key: Optional[str] = Query(None)) -> Any:
    """Server-rendered admin page. Fails closed when TODO_API_KEY is unset.

    The key rides in the query string because a browser cannot attach a custom
    header; keep the URL out of anywhere shared.
    """
    if not settings.api_key or key != settings.api_key:
        return Response(status_code=403)
    return HTMLResponse(await dashboard.render())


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

    if "edited_message" in update and "message" not in update:
        # A typo fix to an earlier message used to be treated as a NEW instruction,
        # so the task was added twice. The original was already acted on; ignore.
        log.info("Ignoring edited_message update")
        return
    message = update.get("message")
    if not message:
        return

    from_user = message.get("from") or {}
    user_id = from_user.get("id")
    chat_id = (message.get("chat") or {}).get("id")
    if user_id is None or chat_id is None:
        return

    # The bot is OPEN — there is no allowlist. First contact onboards the user
    # instead of being silently dropped, which is what used to happen.
    _, created = await ensure_user(
        user_id,
        username=from_user.get("username"),
        first_name=from_user.get("first_name"),
        last_name=from_user.get("last_name"),
    )
    if created:
        log.info("New user %s (@%s / %s) — onboarding", user_id,
                 from_user.get("username"), from_user.get("first_name"))
        await _send_welcome(chat_id)
        await mark_onboarded(user_id)
        # The welcome fully answers /start and /help. Anything else they opened
        # with is a real instruction, so fall through and act on it as well.
        text_ = (message.get("text") or "").strip().lower()
        if text_.split(" ")[0] in ("/start", "/help"):
            return

    if "text" in message:
        text = message["text"].strip()
        reply_to = (message.get("reply_to_message") or {}).get("message_id")
        if reply_to and not text.startswith("/"):
            # The owner answering an AutoApply screening question by replying
            # to it — must not become a to-do task. Anything else falls through.
            from autoapply import telegram_bridge as autoapply_bridge
            if await autoapply_bridge.handle_reply(chat_id, user_id, reply_to, text):
                return
        if text.startswith("/"):
            await _handle_command(chat_id, user_id, text)
        else:
            await _process_instruction(chat_id, user_id, text)
        return

    if "voice" in message or "audio" in message:
        media = message.get("voice") or message.get("audio")
        duration = float(media.get("duration") or 0)
        reply_to = (message.get("reply_to_message") or {}).get("message_id")
        await _process_voice(chat_id, user_id, media["file_id"], duration, reply_to=reply_to)
        return


# --------------------------------------------------------------------------- #
# Task list rendering (text + inline buttons)
# --------------------------------------------------------------------------- #

async def _send_task_list(chat_id: int, user_id: int) -> None:
    """Send the open list with a done/remove button per task."""
    tasks = await get_open_tasks(user_id)
    await telegram.send_long(
        chat_id, render_open_list(tasks), reply_markup=telegram.task_keyboard(tasks)
    )


async def _refresh_task_list(chat_id: int, user_id: int, message: dict[str, Any]) -> None:
    """Rewrite the list in place after a button press.

    Editing rather than re-sending keeps one live list in the chat instead of a new
    copy per tap. Telegram refuses to edit messages older than 48h and reports an
    unchanged edit as an error, so both cases fall back sensibly.
    """
    tasks = await get_open_tasks(user_id)
    text = render_open_list(tasks)
    kb = telegram.task_keyboard(tasks)
    mid = message.get("message_id")
    if mid:
        res = await telegram.edit_message_text(chat_id, mid, text, reply_markup=kb)
        if res.get("ok"):
            return
        # "message is not modified" means the list already reads correctly — the
        # edit was a no-op, not a failure, so do NOT post a duplicate.
        if "not modified" in str(res.get("description", "")).lower():
            return
    await telegram.send_long(chat_id, text, reply_markup=kb)


async def _handle_task_button(
    cq_id: str, chat_id: int, user_id: int, message: dict[str, Any], data: str
) -> None:
    """Apply a done/remove button press.

    Routed through apply_operations rather than writing to Mongo directly so the
    press is captured in the undo snapshot exactly like a spoken instruction — a
    mis-tap is then reversible with "undo".
    """
    action, _, sid = data.partition(":")
    task = await get_task(user_id, sid)
    if task is None or task.get("status") != "open":
        # A stale button from an older copy of the list.
        await telegram.answer_callback_query(cq_id, "That one is already gone.")
        await _refresh_task_list(chat_id, user_id, message)
        return

    op = (
        CompleteOp(action="complete", target_sid=sid)
        if action == "d"
        else DeleteOp(action="delete", target_sid=sid)
    )
    await apply_operations(user_id, IntentResult(operations=[op]))
    verb = "✅ Done" if action == "d" else "🗑️ Removed"
    await telegram.answer_callback_query(cq_id, f"{verb} — say “undo” to reverse")
    await _refresh_task_list(chat_id, user_id, message)


# --------------------------------------------------------------------------- #
# Habits
# --------------------------------------------------------------------------- #

HABIT_OPS = (AddHabitOp, RemoveHabitOp, CheckHabitOp, UncheckHabitOp)


async def _habit_context(user_id: int) -> tuple[list[dict], set[str], object]:
    """(habits, ticked-today, today) in the user's own timezone."""
    user = await get_or_create_user(user_id)
    today = today_for_tz(user.get("tz", settings.default_tz))
    live = await hb.list_habits(user_id)
    done = await hb.done_set(user_id, today)
    return live, done, today


async def _habit_card(user_id: int) -> tuple[str, dict | None]:
    live, done, today = await _habit_context(user_id)
    st = await hb.stats(user_id, live, today)
    return hb.render_card(live, done, st, today), hb.card_keyboard(live, done)


async def _send_habit_card(chat_id: int, user_id: int) -> None:
    text, kb = await _habit_card(user_id)
    await telegram.send_long(chat_id, text, reply_markup=kb)


async def _swap(chat_id: int, message: dict, text: str, kb: dict | None) -> None:
    """Edit the card in place, falling back to a new message.

    Same two failure modes as the task list: Telegram refuses to edit a message
    older than 48h, and reports an unchanged edit as an error rather than a no-op.
    """
    mid = message.get("message_id")
    if mid:
        res = await telegram.edit_message_text(chat_id, mid, text, reply_markup=kb)
        if res.get("ok") or "not modified" in str(res.get("description", "")).lower():
            return
    await telegram.send_long(chat_id, text, reply_markup=kb)


async def _handle_habit_button(
    cq_id: str, chat_id: int, user_id: int, message: dict[str, Any], data: str
) -> None:
    action, _, hid = data.partition(":")

    if action == "h":                      # toggle today
        habit = await hb.get_habit(user_id, hid)
        if not habit or habit.get("archived"):
            await telegram.answer_callback_query(cq_id, "That habit is gone.")
        else:
            _, _, today = await _habit_context(user_id)
            now_done = await hb.toggle(user_id, hid, today)
            await telegram.answer_callback_query(
                cq_id, f"{'Done' if now_done else 'Unticked'}: {habit['name']}"
            )
        text, kb = await _habit_card(user_id)
        await _swap(chat_id, message, text, kb)
        return

    if action == "hs":                     # stats view
        live, _, today = await _habit_context(user_id)
        st = await hb.stats(user_id, live, today)
        await telegram.answer_callback_query(cq_id, "")
        await _swap(chat_id, message, hb.render_stats(live, st), hb.back_keyboard())
        return

    if action == "hm":                     # manage view
        live, _, _ = await _habit_context(user_id)
        await telegram.answer_callback_query(cq_id, "")
        await _swap(
            chat_id, message,
            "✏️ Manage habits\n\nTap one to stop tracking it. "
            "Your history is kept, so re-adding it later picks up where you left off.",
            hb.manage_keyboard(live),
        )
        return

    if action == "hx":                     # remove
        removed = await hb.remove_habit(user_id, hid)
        await telegram.answer_callback_query(
            cq_id, f"Removed: {removed['name']}" if removed else "Already gone."
        )
        live, _, _ = await _habit_context(user_id)
        await _swap(
            chat_id, message,
            "✏️ Manage habits\n\nTap one to stop tracking it. "
            "Your history is kept, so re-adding it later picks up where you left off.",
            hb.manage_keyboard(live),
        )
        return

    if action == "ha":                     # prompt for a new habit name
        await telegram.answer_callback_query(cq_id, "")
        await _set_awaiting(user_id, "habit_name")
        await telegram.send_message(
            chat_id,
            "What's the habit? Send it in a message — just the thing itself, "
            "like “meditate” or “read 20 pages”. You can name a few at once.",
        )
        return

    # "hb" — back to the card
    await telegram.answer_callback_query(cq_id, "")
    text, kb = await _habit_card(user_id)
    await _swap(chat_id, message, text, kb)


async def _set_awaiting(user_id: int, what: str | None) -> None:
    """One-field FSM stored on the user doc.

    Deliberately not the in-memory _pending dict: Render restarts this process
    freely, and a half-finished 'add a habit' should survive that.
    """
    if what:
        await users_col().update_one({"_id": user_id}, {"$set": {"awaiting": what}})
    else:
        await users_col().update_one({"_id": user_id}, {"$unset": {"awaiting": ""}})


def _habit_refusal(name: str, why: str) -> str:
    short = name if len(name) <= 40 else name[:40].rstrip() + "…"
    return {
        "limit": f"You already have {hb.MAX_HABITS} habits — remove one first.",
        "duplicate": f"You're already tracking “{short}”.",
        "empty": "I didn't catch a name for that habit.",
        "too_long": (
            f"“{short}” is too long for a habit name — tell me just the habit "
            f"itself, a few words."
        ),
    }.get(why, f"Couldn't add “{short}”.")


async def _add_habits(
    user_id: int, names: list[str]
) -> tuple[list[str], list[str]]:
    """Add habits in order; return (added labels, refusal messages)."""
    added: list[str] = []
    problems: list[str] = []
    for name in names:
        habit, why = await hb.add_habit(user_id, name)
        if habit is None:
            problems.append(_habit_refusal(name, why))
        elif why == "revived":
            added.append(f"{habit['name']} (resumed — old history intact)")
        else:
            added.append(habit["name"])
    return added, problems


async def _report_habit_adds(
    chat_id: int, added: list[str], problems: list[str]
) -> None:
    """One message for the whole batch.

    Replying per habit meant a four-habit note produced four notes AND four full
    habit cards; the single card the caller sends afterwards already shows the result.
    """
    parts: list[str] = []
    if len(added) == 1:
        parts.append(f"Tracking a new habit: {added[0]}")
    elif added:
        parts.append(
            f"Tracking {len(added)} new habits:\n"
            + "\n".join(f"• {n}" for n in added)
        )
    parts.extend(problems)
    if parts:
        await telegram.send_message(chat_id, "\n\n".join(parts))


async def _add_habits_and_reply(
    chat_id: int, user_id: int, names: list[str]
) -> None:
    added, problems = await _add_habits(user_id, names)
    await _report_habit_adds(chat_id, added, problems)
    await _send_habit_card(chat_id, user_id)


async def _apply_habit_ops(chat_id: int, user_id: int, ops: list) -> bool:
    """Apply habit operations. Returns True if anything changed.

    Habit ops are applied here rather than in tasks.apply_operations because they
    are outside the task undo snapshot on purpose: a check-in is a toggle, so
    un-ticking it IS the undo, and folding it into the task snapshot would let a
    later "undo" silently rewrite a day of habit history.

    Adds are applied in spoken order but REPORTED once, at the end.
    """
    _, _, today = await _habit_context(user_id)
    changed = False
    added: list[str] = []
    problems: list[str] = []
    for op in ops:
        if isinstance(op, AddHabitOp):
            ok, bad = await _add_habits(user_id, [op.name])
            added.extend(ok)
            problems.extend(bad)
            changed = changed or bool(ok)
        elif isinstance(op, RemoveHabitOp):
            removed = await hb.remove_habit(user_id, op.target_hid)
            if removed:
                await telegram.send_message(
                    chat_id, f"Stopped tracking: {removed['name']}"
                )
                changed = True
        elif isinstance(op, (CheckHabitOp, UncheckHabitOp)):
            await hb.set_done(
                user_id, op.target_hid, today, isinstance(op, CheckHabitOp)
            )
            changed = True
    if added or problems:
        await _report_habit_adds(chat_id, added, problems)
    return changed


# --------------------------------------------------------------------------- #
# Onboarding
# --------------------------------------------------------------------------- #

def _reminder_window() -> str:
    return ", ".join(f"{h:02d}:{m:02d}" for h, m in settings.reminder_time_list)


async def _send_welcome(chat_id: int) -> None:
    """First-contact explainer; also what /start replays.

    Structured as numbered steps because the old single block buried the one thing
    a new user will not discover alone: that they can just talk to it. Commands are
    deliberately NOT listed here - the Telegram "/" menu is the canonical list, so
    it cannot drift out of sync with setMyCommands().
    """
    # Only promise the daily cards when they are really scheduled in THIS process.
    # Habit cards and task reminders are gated independently, so neither can be
    # inferred from the other having started.
    habit_promise = (
        "I'll show you a card each morning and evening, and track how "
        "consistently you manage it."
        if reminders.habit_cards_live() else
        "Send /habits any time to tick them off and see how consistent "
        "you've been."
    )
    await telegram.send_message(
        chat_id,
        "👋 <b>Welcome — I'm your voice to-do list.</b>\n\n"
        "<b>1. Tell me what you need to do</b>\n"
        "Hold the mic and say it the way you'd say it to a person:\n"
        "  “<i>add buy milk, call the landlord, and book a dentist for Friday</i>”\n\n"
        "<b>Prefer to type?</b> Send it as an ordinary chat message — exactly the same thing, "
        "no commands or special wording needed.\n\n"
        "<b>2. Then just keep talking to it</b>\n"
        "  • “<i>mark the milk one done</i>”\n"
        "  • “<i>move the dentist to the top</i>”\n"
        "  • “<i>change the landlord one to email the landlord</i>”\n"
        "  • “<i>undo</i>”\n\n"
        "You don't need to match those exactly. Say it however it comes out.\n\n"
        "<b>3. Or just tap</b>\n"
        "Under every list there are ✅ and 🗑️ buttons numbered to match — "
        "tap one to tick that item off or remove it, no typing at all.\n\n"
        "<b>4. Habits, for the daily stuff</b>\n"
        "Things you want to do <i>every</i> day live separately from your to-do "
        "list — say \u201cadd a habit to meditate every day\u201d, or send /habits. "
        f"{habit_promise}",
        parse_mode="HTML",
    )
    # Only promise the daily nudge when it can actually fire. Two different flags gate
    # the cron depending on how the bot is run (settings.enable_reminders standalone,
    # config/config.yaml:todo_reminders_enabled under app.main), so ask the scheduler
    # what really happened rather than reading either flag.
    if reminders.reminders_live():
        nudge = (
            f"🔔 A daily nudge at <b>{_reminder_window()}</b> with anything still open.\n"
        )
    else:
        nudge = ""
    await telegram.send_message(
        chat_id,
        "<b>Handy to know</b>\n"
        f"🌐 Dates are read in <b>{settings.default_tz}</b> time — so “by Friday” "
        "means your Friday.\n"
        f"{nudge}\n"
        "Tap <b>/</b> any time for the full list of commands.\n\n"
        "✨ <b>Try it now</b> — send a voice note, or just type, with one thing "
        "you need to do today.",
        parse_mode="HTML",
    )


async def _maybe_send_first_tip(chat_id: int, user_id: int) -> None:
    """One-time follow-up after a new user's first successful instruction.

    Teaching the power features in context beats stuffing them into the welcome,
    which nobody reads past the first screen.
    """
    user = await users_col().find_one({"_id": user_id}) or {}
    # Only users who saw the new welcome get the follow-up. Accounts that predate
    # onboarding (the owner) have no "onboarded" field and are skipped, so they are
    # not told how to start a list they have been using for months.
    if not user.get("onboarded") or user.get("first_tip_sent"):
        return
    if await count_open_tasks(user_id) == 0:
        return
    await mark_tip_sent(user_id)
    await telegram.send_message(
        chat_id,
        "\U0001F4A1 <b>That is your list started.</b>\n\n"
        "Two things worth knowing:\n"
        "\u00a0\u00a0\u2022 Several at once works: \u201c<i>mark the first two done and add call mum</i>\u201d\n"
        "\u00a0\u00a0\u2022 Got it wrong? Say \u201c<i>undo</i>\u201d and I will put it back.\n\n"
        "That is everything. I will stay out of your way now.",
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

async def _handle_command(chat_id: int, user_id: int, text: str) -> None:
    parts = text.split(maxsplit=1)
    cmd = parts[0].lower().split("@")[0]  # strip @botname
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "/start":
        await _send_welcome(chat_id)
    elif cmd == "/help":
        await telegram.send_message(
            chat_id,
            "Just send a voice note (or text) describing what to do:\n"
            "• “add buy milk by Friday”\n"
            "• “mark the dentist one done”\n"
            "• “delete the gym task”\n"
            "• “move groceries to the top”\n"
            "• “undo”\n\n"
            "Tap / for the full command list.",
        )
    elif cmd == "/list":
        await _send_task_list(chat_id, user_id)
    elif cmd == "/done":
        tasks = await get_done_tasks(user_id)
        await telegram.send_long(chat_id, render_done_list(tasks))
    elif cmd == "/undo":
        ok = await undo(user_id)
        if ok:
            await telegram.send_message(chat_id, "↩️ Undone.")
            await _send_task_list(chat_id, user_id)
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
        when = _reminder_window()
        # Same honesty rule as the welcome: never report reminders as "on" while the
        # cron is not running in this process. The per-user preference is still saved,
        # so it takes effect whenever the schedule is switched back on.
        paused = "" if reminders.reminders_live() else (
            "\n\n(Daily reminders are paused globally right now, so nothing will be "
            "sent until they are switched back on. Your preference is saved.)"
        )
        choice = arg.lower()
        if choice in ("on", "off"):
            await set_reminders(user_id, choice == "on")
            if choice == "on":
                await telegram.send_message(
                    chat_id,
                    f"🔔 Daily reminders on — I'll ping you at {when} "
                    f"{settings.reminder_tz}.{paused}",
                )
            else:
                await telegram.send_message(chat_id, "🔕 Daily reminders off.")
        else:
            user = await get_or_create_user(user_id)
            state = "off" if user.get("reminders_enabled", True) is False else "on"
            await telegram.send_message(
                chat_id,
                f"Daily reminders are {state} ({when} {settings.reminder_tz}).\n"
                f"Use /reminders on or /reminders off.{paused}",
            )
    elif cmd == "/habits":
        await _send_habit_card(chat_id, user_id)
    elif cmd == "/users":
        # Owner-only visibility (no spend caps by design): who is using the bot
        # and what they are costing. Unknown to everyone else, so it does not
        # advertise itself in a bot that is open to the public.
        if not settings.is_owner(user_id):
            await telegram.send_message(chat_id, "Unknown command. Try /help.")
            return
        users = await list_users()
        if not users:
            await telegram.send_message(chat_id, "No users yet.")
            return
        lines = [f"\U0001F465 {len(users)} user(s)", ""]
        grand = 0.0
        for u in users:
            uid = u["_id"]
            spend = (await usage.totals(user_id=uid))["total_cost_usd"]
            grand += spend
            open_n = await count_open_tasks(uid)
            name = telegram.html_escape(display_name(u))
            at = u.get("username")
            handle = f"{name} (@{telegram.html_escape(str(at))})" if at else name
            created = u.get("created_at")
            joined = created.strftime("%Y-%m-%d") if hasattr(created, "strftime") else "?"
            tz_ = u.get("tz", "?")
            rem = "off" if u.get("reminders_enabled", True) is False else "on"
            lines.append(
                f"{handle} (id {uid})\n"
                f"\u00a0\u00a0joined {joined} \u2022 {open_n} open \u2022 {tz_} \u2022 reminders {rem}\n"
                f"\u00a0\u00a0${spend:.4f} all-time"
            )
        lines.append("")
        lines.append(f"<b>Total: ${grand:.4f}</b>")
        await telegram.send_long(chat_id, "\n".join(lines), parse_mode="HTML")
    elif cmd == "/autoapply":
        # Owner-gated inside the bridge itself, same reasoning as /users above.
        from autoapply import telegram_bridge as autoapply_bridge
        await autoapply_bridge.handle_command(chat_id, user_id, arg)
    else:
        await telegram.send_message(chat_id, "Unknown command. Try /help.")


# --------------------------------------------------------------------------- #
# Voice / text instruction processing
# --------------------------------------------------------------------------- #

async def _process_voice(
    chat_id: int, user_id: int, file_id: str, duration: float = 0.0,
    reply_to: int | None = None,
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

    if reply_to:
        # A voice note replying to an AutoApply screening question is the ANSWER,
        # exactly like the text path above — it used to become a to-do task.
        await telegram.send_message(chat_id, f"\U0001f399\ufe0f \u201c{transcript}\u201d")
        from autoapply import telegram_bridge as autoapply_bridge
        if await autoapply_bridge.handle_reply(chat_id, user_id, reply_to, transcript):
            return
        await _process_instruction(chat_id, user_id, transcript)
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
            await telegram.send_message(chat_id, "↩️ Undone.")
            await _send_task_list(chat_id, user_id)
        else:
            await telegram.send_message(chat_id, "Nothing to undo.")
        return

    user = await get_or_create_user(user_id)

    # A pending "add a habit" BIASES the parse toward habits - it no longer bypasses
    # the parser. Swallowing the message wholesale made the whole utterance the habit
    # name: "Hi, I want to add a couple of habits. First add medicine 1. Then..."
    # became one habit named after the first 60 characters of that sentence. People
    # answer "What's the habit?" with a sentence, and with several habits at once.
    awaiting_habit = user.get("awaiting") == "habit_name"
    if awaiting_habit:
        await _set_awaiting(user_id, None)

    tz = user.get("tz", settings.default_tz)
    today = today_for_tz(tz)
    current = await get_all_tasks(user_id)
    live_habits = await hb.list_habits(user_id)
    habits_done = await hb.done_set(user_id, today)

    try:
        result = await parse_intent(
            transcript, current, today, tz, user_id=user_id,
            habits=live_habits, habits_done=habits_done, habit_bias=awaiting_habit,
        )
    except Exception:  # noqa: BLE001
        log.exception("Intent parsing failed")
        if awaiting_habit:
            # We asked for a name and they gave us one; don't drop it on an LLM
            # outage. A sentence is refused by add_habit rather than truncated.
            await _add_habits_and_reply(chat_id, user_id, [transcript])
            return
        await telegram.send_message(chat_id, "⚠️ Something went wrong understanding that. Try again.")
        return

    if awaiting_habit:
        # The bias note says an unqualified add is a habit here; if the model emitted
        # task adds anyway, honour what the user was actually asked for.
        result.operations = [
            AddHabitOp(action="add_habit", name=op.text) if isinstance(op, AddOp) else op
            for op in result.operations
        ]
        if not result.operations and not result.needs_clarification:
            # We asked a direct question - take the answer at face value rather
            # than replying "I didn't catch any actions there".
            await _add_habits_and_reply(chat_id, user_id, [transcript])
            return

    if result.needs_clarification:
        await telegram.send_message(
            chat_id, result.clarification_question or "Could you clarify what you meant?"
        )
        return

    if not result.operations:
        await telegram.send_message(chat_id, result.reply or "I didn't catch any actions there.")
        return

    # Habit ops are applied directly; only task ops go through the undo snapshot.
    habit_ops = [op for op in result.operations if isinstance(op, HABIT_OPS)]
    if habit_ops:
        result.operations = [
            op for op in result.operations if not isinstance(op, HABIT_OPS)
        ]
        await _apply_habit_ops(chat_id, user_id, habit_ops)
        if not result.operations:
            await _send_habit_card(chat_id, user_id)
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
    await _send_task_list(chat_id, user_id)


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

    if user_id is None or chat_id is None:
        # Nothing actionable without both; every branch below needs to reply.
        if cq_id:
            await telegram.answer_callback_query(cq_id, "")
        return

    # Task buttons answer with their own toast, so they must not be pre-answered
    # with a blank one (Telegram only accepts the first answerCallbackQuery).
    if data.startswith("d:") or data.startswith("x:"):
        await _handle_task_button(cq_id or "", chat_id, user_id, message, data)
        return

    if data.startswith("h"):
        await _handle_habit_button(cq_id or "", chat_id, user_id, message, data)
        return

    if data.startswith("aa_review:") or data.startswith("aa_login:") or data.startswith("aa_q:"):
        from autoapply import telegram_bridge as autoapply_bridge
        await telegram.answer_callback_query(cq_id or "", "")
        await autoapply_bridge.handle_callback(user_id, data)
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
