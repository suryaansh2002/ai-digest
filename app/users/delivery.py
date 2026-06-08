"""Per-account daily delivery routing (Phase 2 / PR-B).

Replaces the daily's broadcast-all (tech) and admin-only (business) with account-based
routing, but ADDITIVELY so nothing that's delivered today stops being delivered:

  recipients(edition) =
      entitled accounts subscribed to `edition`   (paid + active + Telegram-bound)
    ∪ tech: legacy `users` subscribers (grace period — keeps the existing free audience)
      business: admins (the current trial behavior)

The daily digest is SHARED per edition (not personalized — only the weekly is), so this just
fans the one rendered markdown out to the right chat_ids and counts real deliveries (so the
pipeline's deliver-then-mark-sent guard still works). The personalized weekly lives in
app/weekly_run.py.

Cutover: once the web signup exists (PR-C), set LEGACY_SUBSCRIBER_NUDGE to gently point legacy
tech subscribers at signup, then later drop the legacy union entirely (hard cutover). Until then
it's None so we don't nudge people toward a site that isn't live yet.
"""
from __future__ import annotations

import logging

from app.bot import telegram
from app.config import settings

log = logging.getLogger(__name__)

# Set to a short HTML string at launch to append a signup nudge for legacy tech subscribers
# who haven't converted to a paid account. None = no footer (current behavior).
LEGACY_SUBSCRIBER_NUDGE: str | None = None


async def _entitled_chat_ids(edition: str) -> set[int]:
    """Telegram chat_ids (= account `_id`) entitled to `edition`: subscribed to the edition AND
    `accounts.is_entitled` (status active, not disabled, paid-or-comp ONLY when billing is on — the
    LIVE `runtime_flags.billing_enabled()` toggle). Filtered through `is_entitled` rather than a
    hand-built query so it can't drift from the canonical rule (and respects comp/disabled)."""
    from app.users.accounts import is_entitled
    from app.db import accounts
    return {a["_id"] async for a in accounts.find({"status": "active", "editions": edition})
            if is_entitled(a)}


async def _legacy_subscriber_chat_ids() -> set[int]:
    """Active subscribers in the legacy chat_id-keyed `users` collection (the free tech daily's
    current audience)."""
    from app.db import users
    return {u["_id"] async for u in users.find({"active": True}, {"_id": 1})}


async def _admin_chat_ids() -> set[int]:
    from app.db import users
    ids = {u["_id"] async for u in users.find({"admin": True, "active": True}, {"_id": 1})}
    if not ids and settings.telegram_chat_id:  # fallback so business always reaches the admin
        try:
            ids = {int(settings.telegram_chat_id)}
        except (TypeError, ValueError):
            pass
    return ids


async def daily_recipients(edition: str) -> tuple[set[int], set[int]]:
    """Return (entitled, extra) chat_id sets for an edition's daily. `extra` is the additive,
    non-entitled audience kept during the trial/grace: legacy subscribers for tech, admins for
    business. Disjoint from `entitled` is enforced by the caller."""
    entitled = await _entitled_chat_ids(edition)
    if edition == "tech":
        extra = await _legacy_subscriber_chat_ids()
    else:  # business stays admin-reachable during the trial
        extra = await _admin_chat_ids()
    return entitled, extra


def _deepread_kb(edition: str, date: str | None, n_items: int) -> dict | None:
    """Inline deep-read row for a delivered digest: one button per item labelled '🔎 N', callback
    `read:<edition>:<date>:<idx>` (unambiguous across editions). Tapping deep-reads that item.
    None if we lack date/count."""
    if not date or n_items <= 0:
        return None
    btns = [{"text": f"🔎 {i}", "callback_data": f"read:{edition}:{date}:{i}"}
            for i in range(1, n_items + 1)]
    rows = [btns[i:i + 5] for i in range(0, len(btns), 5)]
    return {"inline_keyboard": rows}


async def deliver_daily(edition: str, markdown: str, *, date: str | None = None,
                        n_items: int = 0) -> int:
    """Fan the shared daily digest to every recipient for `edition`, with a 🔎 Deep-read keyboard.
    Entitled accounts get the clean digest; legacy/admin extras (not yet entitled) optionally get
    the signup nudge (tech only). Returns the count of chats that actually received it."""
    entitled, extra = await daily_recipients(edition)
    kb = _deepread_kb(edition, date, n_items)
    delivered = 0
    for cid in entitled:
        if await telegram.send_long(markdown, chat_id=cid, reply_markup=kb):
            delivered += 1
    footer = LEGACY_SUBSCRIBER_NUDGE if edition == "tech" else None
    for cid in extra - entitled:
        body = markdown + footer if footer else markdown
        if await telegram.send_long(body, chat_id=cid, reply_markup=kb):
            delivered += 1
    log.info("deliver_daily[%s]: entitled=%d extra=%d delivered=%d",
             edition, len(entitled), len(extra - entitled), delivered)
    return delivered
