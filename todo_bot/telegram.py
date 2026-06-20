"""Telegram Bot API helpers: send messages, download files, inline keyboards."""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from todo_bot.config import settings

log = logging.getLogger(__name__)

API_BASE = f"https://api.telegram.org/bot{settings.telegram_bot_token}"
FILE_BASE = f"https://api.telegram.org/file/bot{settings.telegram_bot_token}"

# Telegram hard limit per message.
MAX_MESSAGE_LEN = 4096


async def _post(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{API_BASE}/{method}", json=payload)
        data = resp.json()
        if not data.get("ok"):
            log.warning("Telegram %s failed: %s", method, data.get("description"))
        return data


async def send_message(
    chat_id: int,
    text: str,
    reply_markup: Optional[dict[str, Any]] = None,
    parse_mode: Optional[str] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    if parse_mode is not None:
        payload["parse_mode"] = parse_mode
    return await _post("sendMessage", payload)


async def send_long(chat_id: int, text: str) -> None:
    """Send text, splitting on the 4096-char limit at line boundaries."""
    if len(text) <= MAX_MESSAGE_LEN:
        await send_message(chat_id, text)
        return

    chunk = ""
    for line in text.split("\n"):
        # +1 for the newline we re-add.
        if len(chunk) + len(line) + 1 > MAX_MESSAGE_LEN:
            if chunk:
                await send_message(chat_id, chunk)
            # A single oversized line: hard-split it.
            while len(line) > MAX_MESSAGE_LEN:
                await send_message(chat_id, line[:MAX_MESSAGE_LEN])
                line = line[MAX_MESSAGE_LEN:]
            chunk = line
        else:
            chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        await send_message(chat_id, chunk)


async def answer_callback_query(callback_query_id: str, text: str = "") -> None:
    await _post("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})


async def edit_message_text(chat_id: int, message_id: int, text: str) -> None:
    await _post(
        "editMessageText",
        {"chat_id": chat_id, "message_id": message_id, "text": text},
    )


async def download_file(file_id: str) -> bytes:
    """Resolve a file_id to its path, then download the raw bytes."""
    async with httpx.AsyncClient(timeout=60) as client:
        info = await client.get(f"{API_BASE}/getFile", params={"file_id": file_id})
        info.raise_for_status()
        data = info.json()
        if not data.get("ok"):
            raise RuntimeError(f"getFile failed: {data.get('description')}")
        file_path = data["result"]["file_path"]

        resp = await client.get(f"{FILE_BASE}/{file_path}")
        resp.raise_for_status()
        return resp.content


def yes_no_keyboard(yes_data: str, no_data: str) -> dict[str, Any]:
    """An inline keyboard with Yes / No buttons carrying callback data."""
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Yes", "callback_data": yes_data},
                {"text": "❌ No", "callback_data": no_data},
            ]
        ]
    }


async def set_my_commands() -> None:
    """Register the slash-command menu shown in the Telegram client."""
    commands = [
        {"command": "start", "description": "Greeting + how-to"},
        {"command": "help", "description": "How to use the bot"},
        {"command": "list", "description": "Show the current open list"},
        {"command": "done", "description": "Show recently completed items"},
        {"command": "undo", "description": "Reverse the last change"},
        {"command": "clear", "description": "Remove all completed items"},
        {"command": "tz", "description": "Set timezone, e.g. /tz Asia/Singapore"},
        {"command": "cost", "description": "Show estimated Groq usage cost"},
        {"command": "reminders", "description": "Toggle daily reminders: /reminders on|off"},
    ]
    await _post("setMyCommands", {"commands": commands})
