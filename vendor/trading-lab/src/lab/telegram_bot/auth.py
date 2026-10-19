"""Chat-ID allowlist. The bot answers only these chats; everything else is dropped and logged."""

from __future__ import annotations

import os


def allowed_chat_ids(raw: str | None = None) -> frozenset[int]:
    raw = os.environ.get("TRADING_TELEGRAM_ALLOWED_CHAT_IDS", "") if raw is None else raw
    ids = set()
    for part in raw.replace(" ", "").split(","):
        if part.lstrip("-").isdigit():
            ids.add(int(part))
    return frozenset(ids)


def is_allowed(chat_id: int | None, allowed: frozenset[int]) -> bool:
    return chat_id is not None and chat_id in allowed
