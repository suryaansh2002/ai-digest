"""Manual-billing payment records — one doc per pending/confirmed subscription cycle.

The flow (see docs/PAYMENTS.md): onboarding creates a `pending` payment + shows the PayNow QR →
the subscriber taps "I've paid" → admin Activate sets it `active` and stamps `paid_at` (the account
gets its `current_period_end` via accounts.activate_subscription). Cancel/unmatched close it out.

Thin async wrappers over the `payments` collection; ids are Mongo ObjectIds passed around as strings.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _oid(pid):
    from bson import ObjectId
    try:
        return ObjectId(str(pid))
    except Exception:  # noqa: BLE001
        return None


async def create_pending(chat_id: int, *, handle: str | None, email: str | None,
                         amount, currency: str, provider: str = "paynow") -> dict:
    from app.db import payments
    doc = {
        "chat_id": int(chat_id), "handle": handle, "email": email,
        "amount": amount, "currency": currency, "provider": provider,
        "status": "pending", "link_sent_at": datetime.now(timezone.utc),
        "paid_at": None, "period_end": None,
    }
    res = await payments.insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


async def get_payment(pid) -> dict | None:
    from app.db import payments
    oid = _oid(pid)
    return await payments.find_one({"_id": oid}) if oid else None


async def set_status(pid, status: str, **fields) -> dict | None:
    from app.db import payments
    oid = _oid(pid)
    if not oid:
        return None
    await payments.update_one({"_id": oid}, {"$set": {"status": status, **fields}})
    return await payments.find_one({"_id": oid})


async def latest_pending_for(chat_id: int) -> dict | None:
    from app.db import payments
    return await payments.find_one({"chat_id": int(chat_id), "status": "pending"},
                                   sort=[("link_sent_at", -1)])


async def list_by_status(status: str, limit: int = 100) -> list[dict]:
    from app.db import payments
    cur = payments.find({"status": status}).sort("link_sent_at", -1).limit(limit)
    return [d async for d in cur]


async def recent(limit: int = 50) -> list[dict]:
    from app.db import payments
    cur = payments.find({}).sort("link_sent_at", -1).limit(limit)
    return [d async for d in cur]
