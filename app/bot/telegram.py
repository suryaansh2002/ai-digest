import asyncio
import html
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx

from app.config import local_today, settings

log = logging.getLogger(__name__)

TG_BASE = "https://api.telegram.org"
MAX_CHARS = 4096
SOFT_LIMIT = 3800
MIN_CHUNK = 1500


def _default_chat_id() -> str | None:
    return settings.telegram_chat_id


async def log_message(
    chat_id: int | str | None,
    direction: str,
    text: str,
    *,
    kind: str = "text",
    message_id: int | None = None,
) -> None:
    """Best-effort append to the per-chat transcript (`messages` collection). Never raises —
    transcript logging must not break a reply or a send."""
    if chat_id is None:
        return
    from app.db import messages
    try:
        await messages.insert_one({
            "chat_id": chat_id,
            "direction": direction,          # "in" | "out"
            "kind": kind,                    # "text" | "command" | "callback" | "document"
            "text": (text or "")[:8000],
            "message_id": message_id,
            "ts": datetime.now(timezone.utc),
        })
    except Exception as e:
        log.debug("log_message failed (%s): %s", chat_id, e)


async def send(
    text: str,
    chat_id: int | str | None = None,
    parse_mode: str = "HTML",
    reply_markup: dict | None = None,
) -> bool:
    """Send one message (optionally with an inline keyboard via `reply_markup`). Returns True only
    on a confirmed 2xx from Telegram so callers can tell real delivery from failure — the pipeline
    marks a digest's items `sent` only after delivery actually succeeds (see run_pipeline)."""
    if not settings.telegram_bot_token:
        log.info("Telegram not configured; skipping send")
        return False
    target = chat_id if chat_id is not None else _default_chat_id()
    if target is None:
        log.info("No chat_id to send to; skipping")
        return False
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendMessage"
    payload: dict = {
        "chat_id": target,
        "text": text,
        "disable_web_page_preview": True,
    }
    if parse_mode:   # falsy => send as plain text (alerts interpolate raw '<' from errors)
        payload["parse_mode"] = parse_mode
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(url, json=payload)
            if r.status_code >= 400:
                log.warning(
                    "Telegram send to %s failed (%s): %s",
                    target,
                    r.status_code,
                    r.text,
                )
                return False
            await log_message(target, "out", text, kind="text")
            return True
    except Exception as e:
        log.warning("Telegram send to %s error: %s", target, e)
        return False


async def answer_callback_query(callback_query_id: str | None, text: str | None = None) -> None:
    """Acknowledge an inline-button tap so Telegram clears the button's loading spinner.
    Best-effort; never raises."""
    if not settings.telegram_bot_token or not callback_query_id:
        return
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/answerCallbackQuery"
    payload: dict = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            await http.post(url, json=payload)
    except Exception as e:
        log.debug("answerCallbackQuery failed: %s", e)


def _split_chunks(text: str) -> list[str]:
    """Split text into <=SOFT_LIMIT chunks, preferring paragraph boundaries."""
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= SOFT_LIMIT:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n\n", 0, SOFT_LIMIT)
        if cut < MIN_CHUNK:
            cut = SOFT_LIMIT
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")
    return chunks


async def send_long(text: str, chat_id: int | str | None = None,
                    reply_markup: dict | None = None) -> bool:
    """Send a (possibly chunked) message. Returns True only if every chunk was delivered.
    An optional inline keyboard is attached to the final chunk (e.g. the daily's deep-read row)."""
    chunks = _split_chunks(text)
    if len(chunks) <= 1:
        return await send(text, chat_id=chat_id, reply_markup=reply_markup)
    total = len(chunks)
    ok = True
    for i, chunk in enumerate(chunks, 1):
        rm = reply_markup if i == total else None   # keyboard on the last chunk only
        sent_ok = await send(f"<b>({i}/{total})</b>\n{chunk}", chat_id=chat_id, reply_markup=rm)
        ok = ok and sent_ok
    return ok


def _strip_command(text: str) -> str:
    cmd = text.split()[0]
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]
    return cmd.lower()


HELP_TEXT = (
    "<b>AI Digest</b>\n\n"
    "/today — today's digest\n"
    "/yesterday — yesterday's digest\n"
    "/ask &lt;question&gt; — ask about recent AI news\n"
    "/summarise [N] — deep-read item N of the latest digest\n"
    "/summariseurl &lt;url&gt; — deep-read any link\n"
    "/summarisemath [N|url] — explain the maths in a paper/article\n"
    "/help — this message"
)


def help_text() -> str:
    return HELP_TEXT


# The "/" autocomplete menu. Deep-read is via inline buttons, so /summarise is not listed.
PUBLIC_COMMANDS = [
    ("today", "Today's digest"),
    ("yesterday", "Yesterday's digest"),
    ("ask", "Ask about recent AI news"),
    ("help", "Show commands"),
]


async def set_my_commands() -> None:
    """Register the / autocomplete menu (user commands only)."""
    if not settings.telegram_bot_token:
        return
    base = f"{TG_BASE}/bot{settings.telegram_bot_token}/setMyCommands"
    payload = [{"command": c, "description": d} for c, d in PUBLIC_COMMANDS]
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(base, json={"commands": payload})
            if r.status_code >= 400:
                log.warning("setMyCommands failed (%s): %s", r.status_code, r.text)
    except Exception as e:
        log.warning("set_my_commands error: %s", e)


def _parse_int_arg(text: str, default: int) -> int:
    parts = text.split()
    if len(parts) < 2:
        return default
    try:
        return int(parts[1])
    except ValueError:
        return default


def _command_args(text: str) -> str:
    """Everything after the command word, trimmed."""
    parts = text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _parse_n_or_url(text: str, default: int = 1) -> str | int:
    """Return a URL string if the arg is a URL, else an int (default if absent/bad)."""
    arg = _command_args(text)
    if not arg:
        return default
    if arg.startswith("http://") or arg.startswith("https://"):
        return arg
    try:
        return int(arg.split()[0])
    except ValueError:
        return default


# --- digest access (personal tool: owner + a short comped-friends list) -------
def _owner_chat_id() -> int | None:
    """The primary chat this bot serves. Accounts/entitlement were removed when the digest
    went back to being a personal tool — TELEGRAM_CHAT_ID is the owner's access, full stop
    (commands, buttons). `_extra_recipient_ids` below is the one narrow exception: a few
    comped friends who get the daily push but no bot access."""
    try:
        return int(settings.telegram_chat_id)
    except (TypeError, ValueError):
        return None


async def _extra_recipient_ids() -> set[int]:
    """Comped friends who still get the daily digest push, re-enabled 2026-09-10. Reads the
    `accounts` collection — the accounts/entitlement SYSTEM was deleted, but these rows were
    kept deliberately (see app/db.py's note), so this re-uses them instead of introducing a
    second place to list the same people. Add/remove someone by editing their account doc's
    `status`/`comp` fields directly in Mongo — no redeploy needed. Delivery-only: they are NOT
    exempt from PAUSED_NOTICE below, so bot commands still only work for the owner."""
    from app.db import accounts
    owner = _owner_chat_id()
    return {
        a["_id"] async for a in accounts.find({"status": "active", "comp": True}, {"_id": 1})
        if a["_id"] != owner
    }


def deepread_kb(date: str | None, n_items: int) -> dict | None:
    """Inline keyboard for a digest: a '🔎 N' deep-read button per item (callback
    `read:<date>:<idx>`), then 👍 N / 👎 N feedback rows (callback `fb:<date>:<idx>:1|0`,
    see `_handle_feedback`). Rows of 5. None if we lack a date or a count."""
    if not date or n_items <= 0:
        return None
    idxs = range(1, n_items + 1)
    rows: list[list[dict]] = []
    for label, fmt in (("🔎", "read:{d}:{i}"), ("👍", "fb:{d}:{i}:1"), ("👎", "fb:{d}:{i}:0")):
        btns = [{"text": f"{label} {i}", "callback_data": fmt.format(d=date, i=i)} for i in idxs]
        rows += [btns[i:i + 5] for i in range(0, len(btns), 5)]
    return {"inline_keyboard": rows}


# --- feedback (👍/👎 under each digest) ------------------------------------------
def _parse_feedback(data: str) -> tuple[str, int, str] | None:
    """`fb:<date>:<idx>:1|0` -> (date, idx, "up"|"down"); None for anything malformed."""
    parts = data.split(":")
    if len(parts) != 4 or parts[0] != "fb" or parts[3] not in ("0", "1"):
        return None
    try:
        idx = int(parts[2])
    except ValueError:
        return None
    if idx < 1 or not parts[1]:
        return None
    return parts[1], idx, ("up" if parts[3] == "1" else "down")


async def _digest_article(date: str, idx: int) -> dict | None:
    """Item `idx` (1-based) of the digest dated `date`, or None."""
    from app.db import articles, digests
    d = await digests.find_one({"_id": date}, {"article_ids": 1})
    ids = (d or {}).get("article_ids") or []
    if idx > len(ids):
        return None
    return await articles.find_one(
        {"_id": ids[idx - 1]},
        {"title": 1, "source": 1, "category": 1, "llm_score": 1},
    )


async def record_feedback(art: dict, verdict: str, user_id: int) -> None:
    """Upsert one (user, article) verdict. Re-voting overwrites rather than stacking, so
    a mis-tap is fixed by tapping the other button."""
    from app.db import feedback
    await feedback.update_one(
        {"user_id": user_id, "article_id": art["_id"]},
        {"$set": {
            "article_id": art["_id"],
            "title": art.get("title"),
            "source": art.get("source"),
            "category": art.get("category"),
            "llm_score": art.get("llm_score"),
            "verdict": verdict,                 # "up" | "down"
            "user_id": user_id,
            "ts": datetime.now(timezone.utc),
        }},
        upsert=True,
    )


async def _handle_feedback(cq_id: str | None, chat_id: int, data: str) -> None:
    """👍/👎 tap: store the verdict and acknowledge with a toast. The toast IS the
    acknowledgement (answerCallbackQuery can only be answered once), so this path must
    not have been pre-acked by the caller."""
    parsed = _parse_feedback(data)
    if parsed is None:
        await answer_callback_query(cq_id)
        return
    date, idx, verdict = parsed
    art = await _digest_article(date, idx)
    if art is None:
        await answer_callback_query(cq_id, "That item is no longer available.")
        return
    await record_feedback(art, verdict, chat_id)
    await answer_callback_query(
        cq_id, "👍 Noted — more like this" if verdict == "up" else "👎 Noted — less like this"
    )


# --- owner's morning footer (to-do bot data) ---------------------------------------
def _format_todo_footer(n_due: int, n_habits_open: int) -> str:
    tasks = f"{n_due} task{'' if n_due == 1 else 's'} due or overdue"
    habits = f"{n_habits_open} habit{'' if n_habits_open == 1 else 's'} open"
    return f"Today: {tasks} · {habits}"


async def _todo_summary() -> str | None:
    """Owner's to-do counts from the co-hosted to-do bot's DB (both bots share the
    process, so this is a direct read — no HTTP). None when there is nothing to say:
    no TODO_OWNER_USER_ID, or the owner has no to-do account. Raises if the to-do DB
    is not connected/reachable; `_owner_todo_footer` turns that into a silent skip."""
    from todo_bot import db as todo_db, habits as todo_habits, tasks as todo_tasks
    from todo_bot.config import settings as todo_settings
    uid = todo_settings.owner_user_id
    if not uid:
        return None
    user = await todo_db.users_col().find_one({"_id": uid})   # never create one from here
    if not user:
        return None
    today = todo_tasks.today_for_tz(user.get("tz") or todo_settings.default_tz).isoformat()
    open_tasks = await todo_tasks.get_open_tasks(uid)
    # `due` is the user's local "YYYY-MM-DD", so a string compare is a date compare.
    n_due = sum(1 for t in open_tasks if (t.get("due") or "") and t["due"] <= today)
    live = await todo_habits.list_habits(uid)
    done = await todo_habits.done_set(uid, todo_tasks.today_for_tz(user.get("tz") or todo_settings.default_tz))
    n_open = sum(1 for h in live if h.get("hid") not in done)
    return _format_todo_footer(n_due, n_open)


async def _owner_todo_footer() -> str | None:
    """Best-effort: the digest must go out on time whatever the to-do DB is doing."""
    try:
        return await asyncio.wait_for(_todo_summary(), timeout=5)
    except Exception as e:
        log.info("owner to-do footer skipped: %s", e)
        return None


@dataclass(frozen=True)
class DeliveryReport:
    """What `deliver_daily` actually got through. `owner` is the one that matters for the
    deliver-then-mark-sent guard: the digest is the OWNER's; comped friends are a
    courtesy copy. `delivered` is the real confirmed-send count across everyone."""
    owner: bool
    delivered: int


async def deliver_daily(markdown: str, *, date: str | None = None, n_items: int = 0) -> DeliveryReport:
    """Deliver the daily digest to the owner + any comped friends, each with the 🔎 / 👍 / 👎
    keyboard. The owner's copy also carries a one-line to-do footer. Returns a REAL
    delivery report — the pipeline marks items sent only when `owner` is True (a copy that
    reached a friend but not the owner is a failed delivery; items stay eligible)."""
    owner = _owner_chat_id()
    if owner is None:
        log.warning("deliver_daily: TELEGRAM_CHAT_ID unset — nothing delivered")
        return DeliveryReport(owner=False, delivered=0)
    kb = deepread_kb(date, n_items)
    footer = await _owner_todo_footer()
    owner_text = f"{markdown}\n\n{_html_escape(footer)}" if footer else markdown
    owner_ok = await send_long(owner_text, chat_id=owner, reply_markup=kb)
    delivered = 1 if owner_ok else 0
    extras = await _extra_recipient_ids()
    for cid in extras:
        if await send_long(markdown, chat_id=cid, reply_markup=kb):
            delivered += 1
    log.info("deliver_daily: owner=%s delivered=%d (owner + %d extra recipient(s))",
             owner_ok, delivered, len(extras))
    return DeliveryReport(owner=owner_ok, delivered=delivered)


def _html_escape(s: str) -> str:
    return html.escape(s, quote=False)


async def _handle_deepread(chat_id: int, data: str) -> None:
    """🔎 Deep-read button: `read:<date>:<idx>` → deep-read of that item. Also accepts the old
    4-part `read:<edition>:<date>:<idx>` so buttons sent before the editions merged still work."""
    from app.digest.pipeline import deepread_digest_item
    parts = data.split(":")
    if len(parts) == 4:          # legacy: read:<edition>:<date>:<idx>
        _, _, date, idx = parts
    elif len(parts) == 3:
        _, date, idx = parts
    else:
        return
    try:
        n = int(idx)
    except ValueError:
        return
    await send("<i>Reading the article…</i>", chat_id=chat_id)
    await send_long(await deepread_digest_item(date, n, user=chat_id), chat_id=chat_id)


async def _latest_digest_date() -> str | None:
    """Date of the most-recent digest. Used by typed `/summarise N`, which carries no date."""
    from app.db import digests
    d = await digests.find_one({}, sort=[("date", -1)])
    return d["_id"] if d else None


async def _send_digest_for(chat_id: int, date: str, *, label: str) -> None:
    """Send the digest for `date` with its deep-read keyboard."""
    from app.db import digests
    doc = await digests.find_one({"_id": date})
    if doc and doc.get("markdown"):
        kb = deepread_kb(date, len(doc.get("article_ids", [])))
        await send_long(doc["markdown"], chat_id=chat_id, reply_markup=kb)
    else:
        await send(f"<i>No digest {label}.</i>", chat_id=chat_id)


async def _handle_callback(cq: dict) -> dict:
    """Handle an inline-button tap. Only the deep-read buttons remain; onboarding, account,
    preference and payment callbacks went with the product scaffolding.

    Extra recipients (see `_extra_recipient_ids`) are let through HERE — the 🔎 button rides
    along on the digest they were sent, so leaving it dead for them would look broken — but
    typed commands below stay owner-only."""
    data = cq.get("data") or ""
    msg = cq.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    await log_message(chat_id, "in", data, kind="callback")
    if chat_id != _owner_chat_id() and chat_id not in await _extra_recipient_ids():
        await answer_callback_query(cq.get("id"))
        return {"ok": True}
    # Always return 200, even if a handler throws — otherwise Telegram retries the SAME
    # callback repeatedly (a handler bug once spammed "Thanks" in a loop). Log and move on.
    try:
        if data.startswith("fb:"):
            await _handle_feedback(cq.get("id"), chat_id, data)   # acks with its toast
        elif data.startswith("read:"):
            await answer_callback_query(cq.get("id"))
            await _handle_deepread(chat_id, data)
        else:
            await answer_callback_query(cq.get("id"))
    except Exception:
        log.exception("callback handler failed for %r (chat %s)", data, chat_id)
        await answer_callback_query(cq.get("id"))
    return {"ok": True}


# Anyone who is not the owner and not a comped extra recipient gets this once per command
# instead of silence — the digest had real subscribers before it went personal, and they
# deserve an explanation, not a dead bot. (Extra recipients DO receive the digest, so telling
# them it's "paused" would be false — they instead get no reply; see handle_update.)
PAUSED_NOTICE = "This digest is paused and is no longer sending. Sorry for the noise!"


async def handle_update(update: dict) -> dict:
    from app.digest.pipeline import (
        answer_question,
        deepread_digest_item,
        summarise_math,
        summarise_url,
    )

    # Inline-button taps arrive as callback_query, not message.
    cq = update.get("callback_query")
    if cq:
        return await _handle_callback(cq)

    msg = update.get("message") or update.get("channel_post") or {}
    chat = msg.get("chat") or {}
    sender_id = chat.get("id")
    if sender_id is None:
        return {"ok": True}

    text = (msg.get("text") or "").strip()
    # Log ALL inbound messages to the transcript (even non-commands), before the command filter.
    if text:
        await log_message(sender_id, "in", text,
                          kind="command" if text.startswith("/") else "text",
                          message_id=msg.get("message_id"))

    if not text.startswith("/"):
        return {"ok": True}

    if sender_id != _owner_chat_id():
        if sender_id not in await _extra_recipient_ids():
            await send(PAUSED_NOTICE, chat_id=sender_id)
        return {"ok": True}

    cmd = _strip_command(text)

    if cmd in ("/today", "/start"):
        await _send_digest_for(sender_id, local_today().isoformat(), label="yet today")
    elif cmd == "/yesterday":
        iso = (local_today() - timedelta(days=1)).isoformat()
        await _send_digest_for(sender_id, iso, label="for yesterday")
    elif cmd in ("/summarise", "/summarize"):
        n = _parse_int_arg(text, default=1)
        date = await _latest_digest_date()
        if not date:
            await send("<i>No digest available yet.</i>", chat_id=sender_id)
        else:
            await send("<i>Reading the article…</i>", chat_id=sender_id)
            result = await deepread_digest_item(date, n, user=sender_id)
            await send_long(result, chat_id=sender_id)
    elif cmd in ("/summariseurl", "/summarizeurl"):
        url = _command_args(text)
        await send("<i>Reading the article…</i>", chat_id=sender_id)
        result = await summarise_url(url, user=sender_id)
        await send_long(result, chat_id=sender_id)
    elif cmd in ("/summarisemath", "/summarizemath"):
        target = _parse_n_or_url(text, default=1)
        await send("<i>Working through the maths…</i>", chat_id=sender_id)
        result = await summarise_math(target, user=sender_id)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/ask":
        question = _command_args(text)
        await send("<i>Thinking…</i>", chat_id=sender_id)
        result = await answer_question(question, user=sender_id)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/help":
        await send(help_text(), chat_id=sender_id)
    else:
        await send("Unknown command. Try /help.", chat_id=sender_id)

    return {"ok": True}
