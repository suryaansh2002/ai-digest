"""Minimal Telegram Bot API client for AutoApply's own messages: review
prompts, screening questions, notices, apply results.

Self-contained on purpose (it used to borrow the host to-do bot's helpers),
so the package runs standalone — notably in the Mac runner, which sends
every message itself while the Telegram webhook is served elsewhere.
Configured by `autoapply.config.settings`: `telegram_bot_token` and
`owner_chat_id` (in a private chat, the chat id equals the user id).
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from autoapply.config import settings

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30


def _api(method: str) -> str:
    return f"https://api.telegram.org/bot{settings.telegram_bot_token}/{method}"


def html_escape(text: str) -> str:
    """Escape what Telegram's HTML parse_mode cares about. Any user- or
    site-supplied string in a parse_mode="HTML" message MUST go through this:
    one stray "<" or "&" makes Telegram reject the whole message."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def send_message(
    chat_id: int,
    text: str,
    reply_markup: Optional[dict[str, Any]] = None,
    parse_mode: Optional[str] = None,
) -> dict[str, Any]:
    """Returns Telegram's response (`result.message_id` is how screening
    questions are matched to the owner's replies)."""
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    if parse_mode is not None:
        payload["parse_mode"] = parse_mode
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
        data = (await client.post(_api("sendMessage"), json=payload)).json()
    if not data.get("ok"):
        logger.warning("Telegram sendMessage failed: %s", data.get("description"))
    return data


async def _send_file(method: str, field: str, chat_id: int, filename: str, content: bytes,
                     mime: str, caption: Optional[str], parse_mode: Optional[str]) -> bool:
    data_fields: dict[str, Any] = {"chat_id": chat_id}
    if caption:
        data_fields["caption"] = caption[:1024]  # Telegram's caption limit
        if parse_mode:
            data_fields["parse_mode"] = parse_mode
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            resp = await client.post(_api(method), data=data_fields,
                                     files={field: (filename, content, mime)})
        data = resp.json()
        if not data.get("ok"):
            logger.warning("Telegram %s failed: %s", method, data.get("description"))
            return False
        return True
    except Exception:
        logger.warning("Telegram %s error", method, exc_info=True)
        return False


async def send_photo(chat_id: int, photo_bytes: bytes, caption: Optional[str] = None) -> bool:
    """An apply-failure screenshot. Caption is HTML."""
    return await _send_file("sendPhoto", "photo", chat_id, "screenshot.png", photo_bytes,
                            "image/png", caption, "HTML")


async def send_document(chat_id: int, file_bytes: bytes, filename: str,
                        caption: Optional[str] = None) -> bool:
    """The tailored resume PDF attached to a review. Caption is plain text."""
    return await _send_file("sendDocument", "document", chat_id, filename, file_bytes,
                            "application/pdf", caption, None)


async def call(method: str, payload: Optional[dict[str, Any]] = None,
               timeout: float = TIMEOUT_SECONDS) -> dict[str, Any]:
    """Any Bot API method; returns Telegram's JSON ({"ok": …, "result": …}).
    Network errors propagate (the poller backs off on them)."""
    async with httpx.AsyncClient(timeout=timeout) as client:
        return (await client.post(_api(method), json=payload or {})).json()


async def answer_callback_query(callback_query_id: str, text: str = "") -> None:
    """Stops the button's loading spinner. Best effort."""
    try:
        await call("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})
    except Exception:
        logger.debug("answerCallbackQuery failed", exc_info=True)


async def get_updates(offset: Optional[int], timeout: int) -> dict[str, Any]:
    """Long poll: waits up to `timeout` seconds for new updates."""
    payload: dict[str, Any] = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
    if offset is not None:
        payload["offset"] = offset
    return await call("getUpdates", payload, timeout=timeout + 10)
