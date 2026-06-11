"""Renewal / expiry job (W4) — manual-billing upkeep, runs daily on the scheduler.

Only does anything when billing is enabled. For each paid account with a `current_period_end`
(skipping comp/admin — they're never charged):
  - **Lapse**: period already ended → drop `paid.active` (set_paid False → status paused → deliveries
    stop via is_entitled), DM the subscriber, and send a fresh pay prompt to renew.
  - **Nudge**: period ends within `renewal_lead_days` and not yet nudged this cycle → DM a renewal
    pay prompt and mark `paid.renewal_nudged` (reset on the next activate, so one nudge per cycle).

No auto-charge — each renewal is a fresh PayNow push + a manual Activate, same as the first cycle.
`preview=True` reports what WOULD happen without writing or messaging (safe to run anytime).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from app.config import settings

log = logging.getLogger(__name__)


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def run_renewals(preview: bool = False, now: datetime | None = None) -> dict:
    from app.users.runtime_flags import billing_enabled
    if not billing_enabled():
        return {"status": "billing_off", "lapsed": 0, "nudged": 0}

    from app.bot import onboarding, telegram
    from app.db import accounts as acc_coll
    from app.users import accounts

    now = now or datetime.now(timezone.utc)
    horizon = now + timedelta(days=settings.renewal_lead_days)
    price = f"{settings.sub_currency} {settings.sub_price:g}"
    lapsed = nudged = 0

    cur = acc_coll.find({"paid.active": True, "paid.current_period_end": {"$ne": None}})
    async for a in cur:
        if a.get("comp") or a.get("admin"):
            continue  # never charged
        pe = _aware(a["paid"]["current_period_end"])
        cid = a["_id"]
        if pe < now:                                   # lapsed
            lapsed += 1
            if preview:
                continue
            await accounts.set_paid(cid, False)        # → status paused, deliveries stop
            await telegram.send(
                f"⏳ Your AI Digest subscription has expired — deliveries are paused. "
                f"Renew ({price}) to resume.", chat_id=cid)
            await onboarding.prompt_pay_region(cid, a, intro="Renew to resume your digests:")
        elif pe <= horizon and not a["paid"].get("renewal_nudged"):  # renewal nudge
            nudged += 1
            if preview:
                continue
            days = max((pe - now).days, 0)
            await onboarding.prompt_pay_region(
                cid, a, intro=f"🔔 Your subscription renews in <b>{days} day(s)</b>. Renew to keep it active:")
            await acc_coll.update_one({"_id": cid}, {"$set": {"paid.renewal_nudged": True}})

    log.info("[renewals] preview=%s lapsed=%d nudged=%d", preview, lapsed, nudged)
    return {"status": "ok", "preview": preview, "lapsed": lapsed, "nudged": nudged}
