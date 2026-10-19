"""Tell the owner what happened, via the digest bot's admin chat. Plain text (no parse_mode):
message bodies and error strings contain characters Telegram's HTML mode rejects, and an
alert that fails to parse is silently lost (see CLAUDE.md, "Alerts send as PLAIN TEXT")."""
from __future__ import annotations

import logging

import httpx

from wa_scheduler.config import settings

log = logging.getLogger("wa-scheduler")


def notify(text: str) -> None:
    """Best-effort; never raises."""
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        log.warning("[wa] no Telegram creds; would have said: %s", text)
        return
    try:
        httpx.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": settings.telegram_chat_id, "text": text[:4000],
                  "disable_web_page_preview": True},
            timeout=15,
        )
    except Exception:
        log.warning("[wa] Telegram notify failed", exc_info=True)
