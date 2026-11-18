"""Telegram update handling: who may talk, and which Claude Code session a message is for.

Routing rules are the table in claude-telegram-bridge-spec.md section 6. Everything that can
reach a session is gated on the owner's chat id first; everything else is dropped silently.
"""
from __future__ import annotations

import hmac
import logging

from claude_bridge import store, telegram as tg
from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

NO_WAITING = "No sessions are waiting for a reply right now."
UNKNOWN_TARGET = "I can't tell which session that's for. Reply to one of my session messages."
TEXT_ONLY = "Only text replies are supported for now."
GONE = "That session isn't waiting anymore."
HELP = ("Reply to one of my session messages to answer that session. If only one session is "
        "waiting you can just type. Send <code>local</code> to handle it at the laptop. "
        "/status lists waiting sessions.")


def secrets_match(supplied: str | None, expected: str) -> bool:
    """Constant-time compare. Fails closed when the expected secret is unset."""
    if not expected or not supplied:
        return False
    return hmac.compare_digest(supplied.encode(), expected.encode())


def _is_owner(chat_id, from_id) -> bool:
    """Both the chat and the sender must be the configured owner id. In a private chat the two
    are the same number; checking both means a group the owner happens to be in can't be used."""
    owner = settings.chat_id.strip()
    if not owner or chat_id is None or from_id is None:
        return False
    return str(chat_id) == owner and str(from_id) == owner


def _label(sess: dict) -> str:
    return f"#{sess['short_tag']} {sess.get('project') or 'unknown'}"


async def _deliver(session: dict, text: str) -> str:
    """Queue the text for the session's hook. Returns the confirmation to show."""
    text = text.strip()
    if text.lower() == "local":
        await store.add_reply(session["_id"], "local", "")
        what = f"↪️ Sent to #{session['short_tag']} (handle it at the laptop)"
    else:
        await store.add_reply(session["_id"], "message", text)
        what = f"↪️ Sent to #{session['short_tag']}"
    log.info("[bridge] reply queued for #%s", session["short_tag"])
    return what


async def handle_update(update: dict) -> None:
    if "callback_query" in update:
        await _handle_callback(update["callback_query"])
    elif "message" in update:
        await _handle_message(update["message"])
    # anything else (edited messages, channel posts, ...) is ignored


async def _handle_message(msg: dict) -> None:
    chat_id = (msg.get("chat") or {}).get("id")
    if not _is_owner(chat_id, (msg.get("from") or {}).get("id")):
        return  # strangers get nothing, not even an error

    text = msg.get("text")
    if text is None:  # photo, voice note, file, sticker...
        await tg.send(chat_id, TEXT_ONLY)
        return
    stripped = text.strip()
    if not stripped:
        return

    command = stripped.split()[0].split("@")[0].lower() if stripped.startswith("/") else ""
    if command == "/status":
        waiting = await store.waiting_sessions()
        if not waiting:
            await tg.send(chat_id, "No sessions are waiting.")
        else:
            lines = []
            for s in waiting:
                line = f"#{s['short_tag']} {tg.esc(s.get('project') or 'unknown')}"
                if s.get("branch"):
                    line += f" ({tg.esc(s['branch'])})"
                lines.append(line)
            await tg.send(chat_id, "\n".join(lines))
        return
    if command in ("/start", "/help"):
        await tg.send(chat_id, HELP)
        return

    replied_to = msg.get("reply_to_message")
    if replied_to:
        session_id = await store.session_for_message(replied_to.get("message_id"))
        if session_id is None:
            await tg.send(chat_id, UNKNOWN_TARGET)
            return
        session = await store.get_waiting_session(session_id)
        if session is None:
            known = await store.get_session(session_id)
            who = f"#{known['short_tag']}" if known else "That session"
            await tg.send(chat_id, f"{who} isn't waiting for a reply right now.")
            return
        await tg.send(chat_id, await _deliver(session, stripped))
        return

    waiting = await store.waiting_sessions()
    if not waiting:
        await tg.send(chat_id, NO_WAITING)
    elif len(waiting) == 1:
        await tg.send(chat_id, await _deliver(waiting[0], stripped))
    else:
        pending_id = await store.create_pending(stripped)
        keyboard = {"inline_keyboard": [
            [{"text": _label(s)[:60], "callback_data": f"r:{pending_id}:{s['short_tag']}"}]
            for s in waiting]}
        await tg.send(chat_id, "Which session?", reply_markup=keyboard)


async def _handle_callback(cq: dict) -> None:
    message = cq.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if not _is_owner(chat_id, (cq.get("from") or {}).get("id")):
        return
    cq_id = cq.get("id")

    parts = (cq.get("data") or "").split(":")
    if len(parts) != 3 or parts[0] != "r":
        await tg.answer_callback(cq_id, GONE)
        return
    _, pending_id, tag = parts

    session = await store.get_waiting_by_tag(tag)
    if session is None:
        await tg.answer_callback(cq_id, GONE)
        return
    # Claim (fetch + delete) only after the session checks out, so a stale tap doesn't eat the
    # text; and claim atomically so a double tap can't route it twice.
    pending = await store.claim_pending(pending_id)
    if pending is None:
        await tg.answer_callback(cq_id, GONE)
        return

    await _deliver(session, pending["text"])
    await tg.answer_callback(cq_id, f"Sent to #{session['short_tag']}")
    if message.get("message_id") is not None:
        await tg.edit(chat_id, message["message_id"], f"↪️ Sent to #{session['short_tag']}")
