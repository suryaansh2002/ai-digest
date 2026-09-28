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


def html_escape(text: str) -> str:
    """Escape the three characters Telegram's HTML parse_mode cares about.

    Any user-supplied string interpolated into a parse_mode="HTML" message MUST go
    through this. Telegram rejects the WHOLE message with "can't parse entities" on
    a stray "<", so one odd display name would silently blank an entire reply.
    """
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def send_long(
    chat_id: int,
    text: str,
    parse_mode: Optional[str] = None,
    reply_markup: Optional[dict[str, Any]] = None,
) -> None:
    """Send text, splitting on the 4096-char limit at line boundaries.

    NOTE: splitting happens at newlines, so with parse_mode="HTML" every tag must
    open and close within a single line or a split could orphan one.

    A reply_markup is attached to the LAST chunk only — a keyboard repeated on every
    part would give the user several stale copies of the same buttons.
    """
    if len(text) <= MAX_MESSAGE_LEN:
        await send_message(chat_id, text, parse_mode=parse_mode, reply_markup=reply_markup)
        return

    chunk = ""
    for line in text.split("\n"):
        # +1 for the newline we re-add.
        if len(chunk) + len(line) + 1 > MAX_MESSAGE_LEN:
            if chunk:
                await send_message(chat_id, chunk, parse_mode=parse_mode)
            # A single oversized line: hard-split it.
            while len(line) > MAX_MESSAGE_LEN:
                await send_message(chat_id, line[:MAX_MESSAGE_LEN], parse_mode=parse_mode)
                line = line[MAX_MESSAGE_LEN:]
            chunk = line
        else:
            chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        await send_message(chat_id, chunk, parse_mode=parse_mode, reply_markup=reply_markup)


async def answer_callback_query(callback_query_id: str, text: str = "") -> None:
    await _post("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})


async def send_photo(
    chat_id: int,
    photo_bytes: bytes,
    caption: Optional[str] = None,
) -> bool:
    """Send an image (used by autoapply_bridge.py for apply-failure
    screenshots — see autoapply/bot_loop.py's _capture_failure_screenshot).
    Returns True only on a confirmed 2xx. Caption truncated to Telegram's
    ~1024-char photo-caption limit (shorter than a text message's 4096)."""
    payload_data = {"chat_id": chat_id}
    if caption:
        payload_data["caption"] = caption[:1024]
        payload_data["parse_mode"] = "HTML"
    files = {"photo": ("screenshot.png", photo_bytes, "image/png")}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(f"{API_BASE}/sendPhoto", data=payload_data, files=files)
            data = resp.json()
            if not data.get("ok"):
                log.warning("Telegram sendPhoto failed: %s", data.get("description"))
                return False
            return True
    except Exception:
        log.warning("Telegram sendPhoto error", exc_info=True)
        return False


async def send_document(
    chat_id: int,
    file_bytes: bytes,
    filename: str,
    caption: Optional[str] = None,
) -> bool:
    """Send a file (used by autoapply's review prompt to attach the generated
    resume PDF, so the owner reviews what will actually be submitted rather
    than approving blind). Same contract as send_photo."""
    payload_data = {"chat_id": chat_id}
    if caption:
        payload_data["caption"] = caption[:1024]
    files = {"document": (filename, file_bytes, "application/pdf")}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(f"{API_BASE}/sendDocument", data=payload_data, files=files)
            data = resp.json()
            if not data.get("ok"):
                log.warning("Telegram sendDocument failed: %s", data.get("description"))
                return False
            return True
    except Exception:
        log.warning("Telegram sendDocument error", exc_info=True)
        return False


async def edit_message_text(
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Replace a message's text and keyboard in place.

    Returns Telegram's raw response so callers can fall back to sending a new
    message: editing fails for messages older than 48h, and _post never raises.
    Omitting reply_markup REMOVES any existing keyboard, which is what we want when
    the last task goes and there is nothing left to act on.
    """
    payload: dict[str, Any] = {
        "chat_id": chat_id, "message_id": message_id, "text": text,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    return await _post("editMessageText", payload)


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


# Telegram allows 100 buttons, but a keyboard taller than the message it is attached
# to is unusable on a phone, so only the first TASK_BUTTON_LIMIT tasks get buttons.
# Tasks past the cap still appear in the message text and are still actionable by
# voice or typing.
TASK_BUTTON_LIMIT = 10
_PER_ROW = 8  # Telegram renders more than this per row as unreadably narrow


def task_keyboard(tasks: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Compact action buttons keyed to the row numbers in the message text.

    The buttons carry ONLY the number and the action - never the task text. The
    message above already lists each task in full, with its due date and priority
    star; repeating a truncated copy inside a button would show every item twice and
    make the truncated one the thing people read.

    Rows are emitted in ✅/🗑️ pairs per chunk so the two actions for the same
    group of numbers stay adjacent, and the destructive one sits on its own row
    rather than beside the button most people mean to press.

    callback_data is "d:<sid>" / "x:<sid>". The sid is stable per task, so a button
    keeps working after the list is reordered - unlike the displayed number, which is
    positional. Both stay far inside Telegram's 64-byte callback_data limit.
    """
    shown = tasks[:TASK_BUTTON_LIMIT]
    if not shown:
        return None

    rows: list[list[dict[str, str]]] = []
    for offset in range(0, len(shown), _PER_ROW):
        chunk = shown[offset:offset + _PER_ROW]
        base = offset + 1
        rows.append([
            {"text": f"✅ {base + i}", "callback_data": f"d:{t['sid']}"}
            for i, t in enumerate(chunk)
        ])
        rows.append([
            {"text": f"🗑️ {base + i}", "callback_data": f"x:{t['sid']}"}
            for i, t in enumerate(chunk)
        ])
    return {"inline_keyboard": rows}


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
    # This is the list Telegram shows when a user types "/". It is the canonical
    # command surface, so the onboarding message points here instead of repeating it.
    # /tz and /cost are deliberately absent: everyone is assumed to be in one timezone
    # and per-user spend is not something a normal user needs. Both still work if
    # typed. /users is owner-only and stays unlisted on purpose.
    commands = [
        {"command": "start", "description": "What I do and how to use me"},
        {"command": "help", "description": "Examples of what you can say"},
        {"command": "list", "description": "Show your open tasks"},
        {"command": "habits", "description": "Today's habits and your consistency"},
        {"command": "done", "description": "Show recently completed tasks"},
        {"command": "undo", "description": "Reverse the last change"},
        {"command": "clear", "description": "Remove all completed tasks"},
        {"command": "reminders", "description": "Daily reminders: /reminders on|off"},
    ]
    await _post("setMyCommands", {"commands": commands})
