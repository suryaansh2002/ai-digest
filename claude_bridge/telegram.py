"""Thin Telegram Bot API client + message formatting for the bridge.

The bot token sits in every request URL, so nothing here logs a URL, a raw exception message
(httpx puts the URL in them) or a request body — only the method name, status and Telegram's
own ``description``.
"""
from __future__ import annotations

import html
import logging

import httpx

from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

API = "https://api.telegram.org"
MAX_TEXT = 4000  # Telegram's limit is 4096; leave headroom
TRUNC_SUFFIX = "… (truncated)"

NOTIFICATION_BODY = ("Claude is waiting for a permission approval. This can't be approved "
                     "from Telegram. Check the laptop.")


def esc(s: str) -> str:
    """HTML-escape the three characters Telegram's HTML mode cares about."""
    return html.escape(s, quote=False)


async def call(method: str, payload: dict) -> dict | list | bool | None:
    """POST one Bot API method. Returns Telegram's ``result``, or None on any failure."""
    if not settings.bot_token:
        log.error("[bridge] telegram %s skipped: TELEGRAM_BRIDGE_BOT_TOKEN is not set", method)
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"{API}/bot{settings.bot_token}/{method}", json=payload)
    except httpx.HTTPError as e:
        log.error("[bridge] telegram %s failed: %s", method, type(e).__name__)
        return None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200 or not data.get("ok"):
        log.error("[bridge] telegram %s -> HTTP %s: %s", method, r.status_code, data.get("description"))
        return None
    return data.get("result", True)


async def send(chat_id: int | str, text: str, reply_markup: dict | None = None) -> int | None:
    """sendMessage (HTML). Returns the new message_id, or None on failure."""
    payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                     "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    result = await call("sendMessage", payload)
    return result.get("message_id") if isinstance(result, dict) else None


async def edit(chat_id: int | str, message_id: int, text: str) -> None:
    # No reply_markup on purpose: that also removes the inline keyboard.
    await call("editMessageText", {"chat_id": chat_id, "message_id": message_id,
                                   "text": text, "parse_mode": "HTML"})


async def answer_callback(callback_query_id: str, text: str) -> None:
    await call("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})


# ---------- formatting (spec section 4) ----------

def _fit(prefix: str, body: str) -> str:
    """prefix + escaped body, truncated so the whole thing is <= MAX_TEXT. Truncation happens on
    the RAW text, one character at a time against the escaped length, so it can never cut an
    entity like ``&amp;`` in half."""
    escaped = esc(body)
    if len(prefix) + len(escaped) <= MAX_TEXT:
        return prefix + escaped
    budget = MAX_TEXT - len(prefix) - len(TRUNC_SUFFIX)
    out, used = [], 0
    for ch in body:
        piece = esc(ch)
        if used + len(piece) > budget:
            break
        out.append(piece)
        used += len(piece)
    return prefix + "".join(out) + TRUNC_SUFFIX


def format_stop(project: str, branch: str | None, tag: str, message: str) -> str:
    header = f"📁 <b>{esc(project)}</b>"
    if branch:
        header += f" · <code>{esc(branch)}</code>"
    header += f" · #{tag}\n"
    return _fit(header, message.strip() or "(no message)")


def format_notification(project: str, tag: str) -> str:
    return f"⏸ <b>{esc(project)}</b> · #{tag}\n{NOTIFICATION_BODY}"
