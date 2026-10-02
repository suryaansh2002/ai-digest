"""Telegram host by long polling: the whole bot on one machine.

The Telegram side of AutoApply normally needs a host: a webhook that hands
`/autoapply` commands, button taps and replies to `autoapply.telegram_bridge`
(the owner's runs inside the to-do bot of a separate service). This module is
a host of its own. It asks Telegram for updates (`getUpdates`, long polling),
so it needs **no public URL, no webhook and no server**, and it can run inside
the runner process on the Mac (`scripts/runner.py --telegram`) or on its own
(`scripts/telegram_poll.py`).

It routes updates exactly like a webhook host would:

- `/autoapply …` (also `/autoapply@YourBot …`) → `handle_command`;
- a button tap → `answerCallbackQuery` (stops the spinner), then
  `handle_callback`;
- a reply to a message → `handle_reply` (typed screening answers);
- `/start`, `/help` or other text from the owner → a short usage hint.
  Messages from anyone else get nothing beyond the bridge's own "Unknown
  command" for `/autoapply`.

Telegram allows either a webhook or getUpdates per bot, never both. If the
bot has a webhook set, polling refuses to start (WebhookSetError) instead of
silently taking the bot over from whatever serves it. Delete the webhook on
purpose with `--delete-webhook`, or use a separate bot. Two pollers on one
bot get "409 Conflict"; that's logged and retried slowly, never fatal.
"""
from __future__ import annotations

import asyncio
import logging

from autoapply import telegram, telegram_bridge as bridge
from autoapply.config import settings

logger = logging.getLogger(__name__)

POLL_TIMEOUT_SECONDS = 25          # how long one getUpdates call waits for news
BACKOFF_SECONDS = (5, 15, 30, 60)  # after 1, 2, 3, 4+ failed calls in a row
CONFLICT_BACKOFF_SECONDS = 30      # another poller (or a webhook) has the bot
HINT = ("Send /autoapply status, or /autoapply help for every command. "
        "Reply to a question message to answer it.")


class WebhookSetError(RuntimeError):
    """The bot has a webhook, so getUpdates can't be used."""


def _command(text: str) -> tuple[str, str]:
    """("/autoapply", "start 5") from "/autoapply@MyBot start 5"."""
    head, _, rest = text.strip().partition(" ")
    return head.split("@", 1)[0].lower(), rest.strip()


async def dispatch(update: dict) -> None:
    """Route one Telegram update to the bridge."""
    if cq := update.get("callback_query"):
        # Acknowledge first: Telegram shows a spinner until it's answered,
        # and only the first answer counts.
        await telegram.answer_callback_query(cq.get("id") or "")
        user_id = (cq.get("from") or {}).get("id")
        if user_id:
            await bridge.handle_callback(user_id, cq.get("data") or "")
        return

    msg = update.get("message") or {}
    text = (msg.get("text") or "").strip()
    chat_id = (msg.get("chat") or {}).get("id")
    user_id = (msg.get("from") or {}).get("id")
    if not (text and chat_id and user_id):
        return  # stickers, photos, joins…: nothing for AutoApply

    command, arg = _command(text)
    if command == "/autoapply":
        await bridge.handle_command(chat_id, user_id, arg)
        return
    reply_to = (msg.get("reply_to_message") or {}).get("message_id")
    if reply_to and await bridge.handle_reply(chat_id, user_id, reply_to, text):
        return
    if settings.is_owner(user_id):
        await telegram.send_message(chat_id, HINT)


async def _check_webhook(delete_webhook: bool) -> None:
    info = await telegram.call("getWebhookInfo")
    url = ((info or {}).get("result") or {}).get("url")
    if not url:
        return
    if not delete_webhook:
        raise WebhookSetError(
            f"This bot has a webhook set ({url}), so it can't be polled: Telegram allows one "
            "or the other. Use a separate bot for AutoApply, or remove the webhook with "
            "--delete-webhook (whatever serves that URL stops receiving this bot's messages).")
    logger.warning("Deleting the bot's webhook (%s) so it can be polled", url)
    await telegram.call("deleteWebhook", {"drop_pending_updates": False})


async def _sleep(stop: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass


async def poll_forever(stop: asyncio.Event | None = None, delete_webhook: bool = False) -> None:
    """Fetch and dispatch updates until `stop` is set. Raises WebhookSetError
    (before polling) if the bot has a webhook and `delete_webhook` is False."""
    stop = stop or asyncio.Event()
    if not settings.telegram_bot_token:
        raise RuntimeError("AUTOAPPLY_TELEGRAM_BOT_TOKEN is not set")
    if not settings.owner_chat_id:
        logger.warning("AUTOAPPLY_OWNER_CHAT_ID is not set: every command will be refused")
    await _check_webhook(delete_webhook)
    logger.info("Telegram polling started")

    offset: int | None = None
    failures = 0
    while not stop.is_set():
        try:
            data = await telegram.get_updates(offset, POLL_TIMEOUT_SECONDS)
        except Exception as e:
            failures += 1
            delay = BACKOFF_SECONDS[min(failures, len(BACKOFF_SECONDS)) - 1]
            logger.warning("Telegram getUpdates failed (%s) — retrying in %ss", e, delay)
            await _sleep(stop, delay)
            continue
        if not data.get("ok"):
            if data.get("error_code") == 409:
                logger.warning("Telegram says another poller or a webhook has this bot "
                               "(409 Conflict) — retrying in %ss", CONFLICT_BACKOFF_SECONDS)
                await _sleep(stop, CONFLICT_BACKOFF_SECONDS)
            else:
                failures += 1
                delay = BACKOFF_SECONDS[min(failures, len(BACKOFF_SECONDS)) - 1]
                logger.warning("Telegram getUpdates error: %s — retrying in %ss",
                               data.get("description"), delay)
                await _sleep(stop, delay)
            continue
        failures = 0
        for update in data.get("result") or []:
            # Advance first: an update that crashes dispatch must not be
            # fetched (and crash) again forever.
            offset = update["update_id"] + 1
            try:
                await dispatch(update)
            except Exception:
                logger.exception("Handling Telegram update %s failed", update.get("update_id"))
    logger.info("Telegram polling stopped")
