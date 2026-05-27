import html
import logging
from datetime import date, timedelta

import httpx

from app.config import settings

log = logging.getLogger(__name__)

TG_BASE = "https://api.telegram.org"
MAX_CHARS = 4096
SOFT_LIMIT = 3800
MIN_CHUNK = 1500


async def send(text: str, parse_mode: str = "HTML") -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        log.info("Telegram not configured; skipping send")
        return
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(url, json=payload)
            if r.status_code >= 400:
                log.warning("Telegram send failed (%s): %s", r.status_code, r.text)
    except Exception as e:
        log.warning("Telegram send error: %s", e)


async def send_long(text: str) -> None:
    remaining = text
    while remaining:
        if len(remaining) <= SOFT_LIMIT:
            await send(remaining)
            return
        cut = remaining.rfind("\n\n", 0, SOFT_LIMIT)
        if cut < MIN_CHUNK:
            cut = SOFT_LIMIT
        chunk = remaining[:cut]
        remaining = remaining[cut:].lstrip("\n")
        await send(chunk)


def _strip_command(text: str) -> str:
    cmd = text.split()[0]
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]
    return cmd.lower()


HELP_TEXT = (
    "<b>AI Digest Bot</b>\n\n"
    "Commands:\n"
    "/today — today's digest\n"
    "/yesterday — yesterday's digest\n"
    "/run — trigger a fresh pipeline run\n"
    "/help — this message"
)


async def handle_update(update: dict) -> dict:
    from app.db import digests
    from app.pipeline import run_pipeline

    msg = update.get("message") or update.get("channel_post") or {}
    text = (msg.get("text") or "").strip()
    if not text or not text.startswith("/"):
        return {"ok": True}

    cmd = _strip_command(text)

    if cmd == "/today":
        iso = date.today().isoformat()
        doc = await digests.find_one({"_id": iso})
        if doc and doc.get("markdown"):
            await send_long(doc["markdown"])
        else:
            await send("<i>No digest yet today.</i>")
    elif cmd == "/yesterday":
        iso = (date.today() - timedelta(days=1)).isoformat()
        doc = await digests.find_one({"_id": iso})
        if doc and doc.get("markdown"):
            await send_long(doc["markdown"])
        else:
            await send("<i>No digest for yesterday.</i>")
    elif cmd == "/run":
        await send("<i>Running pipeline...</i>")
        result = await run_pipeline()
        await send(f"<code>{html.escape(str(result))}</code>")
    elif cmd in ("/start", "/help"):
        await send(HELP_TEXT)
    else:
        await send("Unknown command. Try /help.")

    return {"ok": True}
