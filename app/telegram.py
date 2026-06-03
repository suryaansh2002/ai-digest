import html
import logging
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


async def send(
    text: str,
    chat_id: int | str | None = None,
    parse_mode: str = "HTML",
) -> bool:
    """Send one message. Returns True only on a confirmed 2xx from Telegram so
    callers can tell real delivery from failure — the pipeline marks a digest's
    items `sent` only after delivery actually succeeds (see run_pipeline)."""
    if not settings.telegram_bot_token:
        log.info("Telegram not configured; skipping send")
        return False
    target = chat_id if chat_id is not None else _default_chat_id()
    if target is None:
        log.info("No chat_id to send to; skipping")
        return False
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": target,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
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
            return True
    except Exception as e:
        log.warning("Telegram send to %s error: %s", target, e)
        return False


async def send_document(
    content: bytes,
    filename: str,
    caption: str | None = None,
    chat_id: int | str | None = None,
    parse_mode: str = "HTML",
) -> bool:
    """Upload a file (e.g. the weekly PDF) via sendDocument. Returns True only on a
    confirmed 2xx, matching send()/send_long() so callers can tell real delivery from
    failure. `content` is the raw file bytes; `caption` is optional (Telegram caps it
    at 1024 chars)."""
    if not settings.telegram_bot_token:
        log.info("Telegram not configured; skipping send_document")
        return False
    target = chat_id if chat_id is not None else _default_chat_id()
    if target is None:
        log.info("No chat_id to send to; skipping")
        return False
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendDocument"
    data = {"chat_id": str(target)}
    if caption:
        data["caption"] = caption[:1024]
        data["parse_mode"] = parse_mode
    files = {"document": (filename, content, "application/pdf")}
    try:
        async with httpx.AsyncClient(timeout=60.0) as http:
            r = await http.post(url, data=data, files=files)
            if r.status_code >= 400:
                log.warning(
                    "Telegram sendDocument to %s failed (%s): %s",
                    target,
                    r.status_code,
                    r.text,
                )
                return False
            return True
    except Exception as e:
        log.warning("Telegram sendDocument to %s error: %s", target, e)
        return False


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


async def send_long(text: str, chat_id: int | str | None = None) -> bool:
    """Send a (possibly chunked) message. Returns True only if every chunk was
    delivered, so a partial failure is reported as a failure."""
    chunks = _split_chunks(text)
    if len(chunks) <= 1:
        return await send(text, chat_id=chat_id)
    total = len(chunks)
    ok = True
    for i, chunk in enumerate(chunks, 1):
        sent_ok = await send(f"<b>({i}/{total})</b>\n{chunk}", chat_id=chat_id)
        ok = ok and sent_ok
    return ok


async def broadcast_long(text: str) -> int:
    """Broadcast to all active subscribers. Returns the count of users to whom
    delivery actually SUCCEEDED (not merely attempted), so the caller can decide
    whether the digest counts as delivered."""
    from app.db import users

    cursor = users.find({"active": True}, {"_id": 1})
    chat_ids = [doc["_id"] async for doc in cursor]
    if not chat_ids:
        log.info("No active users; falling back to env TELEGRAM_CHAT_ID")
        return 1 if await send_long(text) else 0

    delivered = 0
    for cid in chat_ids:
        try:
            if await send_long(text, chat_id=cid):
                delivered += 1
        except Exception as e:
            log.warning("broadcast to %s failed: %s", cid, e)
    log.info("broadcast delivered to %d/%d users", delivered, len(chat_ids))
    return delivered


def _strip_command(text: str) -> str:
    cmd = text.split()[0]
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]
    return cmd.lower()


HELP_TEXT = (
    "<b>AI Digest Bot</b>\n\n"
    "Commands:\n"
    "/start — subscribe to the daily digest\n"
    "/stop — unsubscribe\n"
    "/today — today's digest\n"
    "/yesterday — yesterday's digest\n"
    "/summarise [N] — deep-read item N of the latest digest (default 1)\n"
    "/summariseurl &lt;url&gt; — deep-read any link\n"
    "/summarisemath [N|url] — explain the maths in a paper/article\n"
    "/search &lt;keywords&gt; — search past articles\n"
    "/ask &lt;question&gt; — ask about recent AI news\n"
    "/help — this message"
)

_ADMIN_HELP_EXTRA = (
    "\n/run — trigger a fresh pipeline run (admin)"
    "\n/cost — LLM usage and estimated cost (admin)"
)


def help_text(is_admin: bool = False) -> str:
    return HELP_TEXT + _ADMIN_HELP_EXTRA if is_admin else HELP_TEXT


# Public command menu shown in Telegram's "/" autocomplete (no admin commands).
PUBLIC_COMMANDS = [
    ("start", "Subscribe to the daily digest"),
    ("stop", "Unsubscribe"),
    ("today", "Today's digest"),
    ("yesterday", "Yesterday's digest"),
    ("summarise", "Deep-read item N of the latest digest"),
    ("summariseurl", "Deep-read any link you paste"),
    ("summarisemath", "Explain the maths in a paper/article"),
    ("search", "Search past articles by keyword"),
    ("ask", "Ask a question about recent AI news"),
    ("help", "Show available commands"),
]
ADMIN_COMMANDS = PUBLIC_COMMANDS + [
    ("run", "Run the pipeline now (admin)"),
    ("cost", "LLM usage and estimated cost (admin)"),
]


async def set_my_commands() -> None:
    """Register the / autocomplete menu. Public list for everyone; the admin
    chat also sees /run via a chat-scoped override."""
    if not settings.telegram_bot_token:
        return
    base = f"{TG_BASE}/bot{settings.telegram_bot_token}/setMyCommands"

    def _payload(pairs):
        return [{"command": c, "description": d} for c, d in pairs]

    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(base, json={"commands": _payload(PUBLIC_COMMANDS)})
            if r.status_code >= 400:
                log.warning("setMyCommands (public) failed (%s): %s", r.status_code, r.text)
            if settings.telegram_chat_id:
                try:
                    admin_id = int(settings.telegram_chat_id)
                except (TypeError, ValueError):
                    admin_id = None
                if admin_id is not None:
                    await http.post(
                        base,
                        json={
                            "commands": _payload(ADMIN_COMMANDS),
                            "scope": {"type": "chat", "chat_id": admin_id},
                        },
                    )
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


async def handle_update(update: dict) -> dict:
    from app.db import digests, users
    from app.pipeline import (
        answer_question,
        run_pipeline,
        search_articles,
        summarise_digest_item,
        summarise_math,
        summarise_url,
        usage_summary,
    )

    msg = update.get("message") or update.get("channel_post") or {}
    text = (msg.get("text") or "").strip()
    if not text or not text.startswith("/"):
        return {"ok": True}

    chat = msg.get("chat") or {}
    sender_id = chat.get("id")
    if sender_id is None:
        return {"ok": True}

    from_user = msg.get("from") or {}
    username = from_user.get("username")
    first_name = from_user.get("first_name") or chat.get("first_name")

    cmd = _strip_command(text)

    if cmd == "/start":
        await users.update_one(
            {"_id": sender_id},
            {
                "$set": {
                    "username": username,
                    "first_name": first_name,
                    "active": True,
                },
                "$setOnInsert": {
                    "registered_at": datetime.now(timezone.utc),
                    "admin": False,
                },
            },
            upsert=True,
        )
        user = await users.find_one({"_id": sender_id})
        await send(
            "You're subscribed. The daily digest arrives at "
            f"{settings.cron_hour:02d}:{settings.cron_minute:02d} UTC.\n\n"
            + help_text(bool(user and user.get("admin"))),
            chat_id=sender_id,
        )
    elif cmd == "/stop":
        await users.update_one(
            {"_id": sender_id},
            {"$set": {"active": False}},
        )
        await send(
            "Unsubscribed. Send /start to rejoin anytime.",
            chat_id=sender_id,
        )
    elif cmd == "/today":
        iso = local_today().isoformat()
        doc = await digests.find_one({"_id": iso})
        if doc and doc.get("markdown"):
            await send_long(doc["markdown"], chat_id=sender_id)
        else:
            await send("<i>No digest yet today.</i>", chat_id=sender_id)
    elif cmd == "/yesterday":
        iso = (local_today() - timedelta(days=1)).isoformat()
        doc = await digests.find_one({"_id": iso})
        if doc and doc.get("markdown"):
            await send_long(doc["markdown"], chat_id=sender_id)
        else:
            await send("<i>No digest for yesterday.</i>", chat_id=sender_id)
    elif cmd in ("/summarise", "/summarize"):
        n = _parse_int_arg(text, default=1)
        await send("<i>Reading the article…</i>", chat_id=sender_id)
        result = await summarise_digest_item(n)
        await send_long(result, chat_id=sender_id)
    elif cmd in ("/summariseurl", "/summarizeurl"):
        url = _command_args(text)
        await send("<i>Reading the article…</i>", chat_id=sender_id)
        result = await summarise_url(url)
        await send_long(result, chat_id=sender_id)
    elif cmd in ("/summarisemath", "/summarizemath"):
        target = _parse_n_or_url(text, default=1)
        await send("<i>Working through the maths…</i>", chat_id=sender_id)
        result = await summarise_math(target)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/search":
        query = _command_args(text)
        result = await search_articles(query)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/ask":
        question = _command_args(text)
        await send("<i>Thinking…</i>", chat_id=sender_id)
        result = await answer_question(question)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/run":
        user = await users.find_one({"_id": sender_id})
        if not user or not user.get("admin"):
            await send("/run is admin-only.", chat_id=sender_id)
            return {"ok": True}
        await send("<i>Running pipeline...</i>", chat_id=sender_id)
        result = await run_pipeline()
        await send(
            f"<code>{html.escape(str(result))}</code>",
            chat_id=sender_id,
        )
    elif cmd == "/cost":
        user = await users.find_one({"_id": sender_id})
        if not user or not user.get("admin"):
            await send("/cost is admin-only.", chat_id=sender_id)
            return {"ok": True}
        s = await usage_summary(7)
        lines = [
            f"<b>LLM usage — last {s['days']}d</b>",
            f"{s['total_calls']} calls · {s['total_tokens']:,} tokens · "
            f"est <b>${s['total_cost_usd']:.4f}</b>",
        ]
        if s["by_task"]:
            lines.append("\n<b>By command</b>")
            for d in s["by_task"]:
                lines.append(
                    f"{html.escape(d['_id'])}: {d['calls']} · "
                    f"{d['tokens']:,} tok · ${d['cost']:.4f}"
                )
        if s["by_model"]:
            lines.append("\n<b>By model</b>")
            for d in s["by_model"]:
                lines.append(
                    f"{html.escape(d['_id'])}: {d['calls']} · "
                    f"{d['tokens']:,} tok · ${d['cost']:.4f}"
                )
        await send("\n".join(lines), chat_id=sender_id)
    elif cmd == "/help":
        user = await users.find_one({"_id": sender_id})
        await send(help_text(bool(user and user.get("admin"))), chat_id=sender_id)
    else:
        await send("Unknown command. Try /help.", chat_id=sender_id)

    return {"ok": True}
