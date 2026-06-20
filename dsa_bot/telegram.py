"""Telegram Bot API transport: send / edit messages, inline keyboards,
callback answers, the 4096-char auto-split, and webhook-secret validation.

Network calls go through a shared httpx.AsyncClient. Tests mock these functions
rather than hitting the network. Tokens are never logged.
"""
from __future__ import annotations

import html
from typing import Any

import httpx

from .config import get_settings

TELEGRAM_MAX = 4096  # hard message length limit

_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(20.0))
    return _client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None


def validate_webhook_secret(header_value: str | None) -> bool:
    """Constant-ish comparison of the X-Telegram-Bot-Api-Secret-Token header."""
    expected = get_settings().telegram_webhook_secret
    if not expected:
        # Misconfiguration: refuse rather than accept everything.
        return False
    return bool(header_value) and header_value == expected


# --- low-level API ---

async def _api(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.telegram_api_base}/{method}"
    resp = await get_client().post(url, json=payload)
    data = resp.json()
    if not data.get("ok"):
        # Never include the token (it's only in the URL, not logged here).
        raise RuntimeError(f"Telegram API {method} failed: {data.get('description')}")
    return data["result"]


# --- escaping & formatting (HTML parse mode) ---

def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


def link(title: str, url: str) -> str:
    return f'<a href="{html.escape(url, quote=True)}">{esc(title)}</a>'


# --- inline keyboards ---

def button(text: str, callback_data: str) -> dict[str, str]:
    if len(callback_data.encode("utf-8")) > 64:
        raise ValueError(f"callback_data too long (>64 bytes): {callback_data!r}")
    return {"text": text, "callback_data": callback_data}


def keyboard(rows: list[list[dict[str, str]]]) -> dict[str, Any]:
    return {"inline_keyboard": rows}


# --- sending ---

def _split(text: str, limit: int = TELEGRAM_MAX) -> list[str]:
    """Split into <=limit chunks, preferring line boundaries."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    buf = ""
    for line in text.split("\n"):
        candidate = line if not buf else f"{buf}\n{line}"
        if len(candidate) <= limit:
            buf = candidate
            continue
        if buf:
            chunks.append(buf)
            buf = ""
        # a single line longer than the limit: hard-wrap it
        while len(line) > limit:
            chunks.append(line[:limit])
            line = line[limit:]
        buf = line
    if buf:
        chunks.append(buf)
    return chunks


async def send_message(
    chat_id: int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
    parse_mode: str = "HTML",
    disable_preview: bool = True,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_preview,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    return await _api("sendMessage", payload)


async def send_long(
    chat_id: int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
    parse_mode: str = "HTML",
    disable_preview: bool = True,
) -> list[dict[str, Any]]:
    """Send a possibly-long message, splitting at the 4096 limit. The keyboard,
    if any, is attached to the final chunk only."""
    parts = _split(text)
    results = []
    for i, part in enumerate(parts):
        markup = reply_markup if i == len(parts) - 1 else None
        results.append(
            await send_message(chat_id, part, markup, parse_mode, disable_preview)
        )
    return results


async def edit_message_text(
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
    parse_mode: str = "HTML",
    disable_preview: bool = True,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_preview,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    return await _api("editMessageText", payload)


async def answer_callback_query(
    callback_query_id: str, text: str | None = None
) -> dict[str, Any]:
    payload: dict[str, Any] = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text
    return await _api("answerCallbackQuery", payload)
