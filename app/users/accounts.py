"""Canonical signup account model — Telegram-first (Phase 2 / NEXT_STEPS §8).

One account = one Telegram user, identified by **`chat_id`** (`_id`). The user is known the moment
they open the bot, so there's no web-identity↔Telegram bind step. Email is a *verified delivery
attribute* (for the weekly PDF), not the identity. Separate from the legacy chat_id-keyed `users`
collection (free daily subscribers).

A user may take one OR both editions (`editions` is always an array); each subscribed edition has
its own questionnaire answers under `profile[edition]` (§9), validated here so the stored profile
can't drift from the questionnaire contract.

Entitlement (`is_entitled`) gates delivery: not `disabled`, status `active`, plus `paid.active`
**only when billing is enabled** (a live admin toggle — `runtime_flags.billing_enabled()`) UNLESS
the account is `comp` (an internal/friend account that bypasses billing).

Pure builders/predicates (`new_account_doc`, `normalize_email`, `is_entitled`, `editions_to_deliver`)
are unit-tested; the async functions are thin Mongo wrappers around them.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.config import settings
from app.reports.profiles import EDITIONS, validate_profile
from app.users.runtime_flags import billing_enabled

VALID_STATUSES = ("onboarding", "active", "paused", "canceled")


class AccountError(ValueError):
    """Invalid signup/account input (bad email, edition, or profile)."""


def normalize_email(email: str) -> str:
    e = (email or "").strip().lower()
    if "@" not in e or e.startswith("@") or e.endswith("@") or " " in e:
        raise AccountError(f"invalid email: {email!r}")
    return e


def _clean_editions(editions) -> list[str]:
    eds = list(editions or [])
    bad = [e for e in eds if e not in EDITIONS]
    if bad:
        raise AccountError(f"unknown editions: {bad} (expected {EDITIONS})")
    seen: set[str] = set()
    return [e for e in eds if not (e in seen or seen.add(e))]


def _empty_paid() -> dict:
    return {"active": False, "plan": None, "trial_end": None, "current_period_end": None,
            "stripe_customer_id": None, "stripe_subscription_id": None}


def new_account_doc(chat_id: int, *, now: datetime, editions=None, profiles: dict | None = None,
                    email: str | None = None, username: str | None = None,
                    admin: bool = False) -> dict:
    """Build a fresh account document (pure; pass `now`). New accounts start `onboarding` and
    unpaid; the onboarding FSM fills in editions, per-edition profiles, and the verified email.
    Validates editions and any provided per-edition profile against its schema."""
    editions = _clean_editions(editions)
    profiles = profiles or {}
    validated: dict[str, dict] = {}
    for ed in editions:
        if ed in profiles and profiles[ed] is not None:
            validated[ed] = validate_profile(profiles[ed], edition=ed)
    return {
        "_id": int(chat_id),
        "email": normalize_email(email) if email else None,
        "email_verified": False,
        "telegram_username": username,
        "editions": editions,
        "status": "onboarding",
        "paid": _empty_paid(),
        "comp": False,           # internal/friend account: bypasses billing when enabled
        "comp_note": None,       # optional label (e.g. "founder friend", "beta")
        "disabled": False,       # hard-disabled (banned): blocked from the bot + no deliveries
        "profile": validated,
        "profile_updated_at": now,
        "created_at": now,
        "admin": admin,
    }


def is_entitled(account: dict) -> bool:
    """True if this account should receive deliveries. Disabled accounts never qualify; otherwise
    requires status `active`, plus `paid.active` ONLY when billing is enabled — UNLESS the account is
    `comp` (internal/friend bypass)."""
    if not account or account.get("disabled") or account.get("status") != "active":
        return False
    if bypasses_billing(account):
        return True
    if billing_enabled() and not (account.get("paid") or {}).get("active"):
        return False
    return True


def bypasses_billing(account: dict) -> bool:
    """Internal users / friends who are never asked to pay: an explicit comp flag, an admin
    account, or membership in the COMP_CHAT_IDS allowlist. Used both by is_entitled (delivery
    gate) and onboarding (to skip the pay step)."""
    return bool(account and (account.get("comp") or account.get("admin")
                or account.get("_id") in settings.comp_chat_id_set))


def editions_to_deliver(account: dict) -> list[str]:
    """The editions this account should actually receive right now (empty unless entitled)."""
    return list(account.get("editions", [])) if is_entitled(account) else []


# --- async Mongo wrappers ----------------------------------------------------
async def get_account(chat_id: int) -> dict | None:
    from app.db import accounts
    return await accounts.find_one({"_id": int(chat_id)})


async def get_account_by_email(email: str) -> dict | None:
    from app.db import accounts
    return await accounts.find_one({"email": normalize_email(email)})


async def ensure_account(chat_id: int, username: str | None = None) -> dict:
    """Get the account, creating a blank `onboarding` one if absent (called when a user begins the
    bot flow). Refreshes the username if provided."""
    from app.db import accounts

    acct = await accounts.find_one({"_id": int(chat_id)})
    if acct is None:
        acct = new_account_doc(chat_id, now=datetime.now(timezone.utc), username=username)
        await accounts.insert_one(acct)
        return acct
    if username and acct.get("telegram_username") != username:
        await accounts.update_one({"_id": int(chat_id)}, {"$set": {"telegram_username": username}})
    return acct


async def set_editions(chat_id: int, editions) -> dict | None:
    from app.db import accounts
    await accounts.update_one({"_id": int(chat_id)},
                              {"$set": {"editions": _clean_editions(editions)}})
    return await get_account(chat_id)


async def set_profile(chat_id: int, edition: str, profile: dict) -> dict | None:
    """Overwrite one edition's questionnaire answers (onboarding step or /preferences edit)."""
    from app.db import accounts
    validated = validate_profile(profile, edition=edition)
    await accounts.update_one(
        {"_id": int(chat_id)},
        {"$set": {f"profile.{edition}": validated,
                  "profile_updated_at": datetime.now(timezone.utc)}},
    )
    return await get_account(chat_id)


async def set_email(chat_id: int, email: str) -> dict | None:
    """Record a (not-yet-verified) delivery email."""
    from app.db import accounts
    await accounts.update_one(
        {"_id": int(chat_id)},
        {"$set": {"email": normalize_email(email), "email_verified": False}},
    )
    return await get_account(chat_id)


async def mark_email_verified(chat_id: int) -> dict | None:
    from app.db import accounts
    await accounts.update_one({"_id": int(chat_id)}, {"$set": {"email_verified": True}})
    return await get_account(chat_id)


async def activate(chat_id: int) -> dict | None:
    """Move an onboarded account to `active` (deliveries begin). While billing is OFF this is the
    end of onboarding; with billing ON the Stripe webhook calls set_paid which activates."""
    from app.db import accounts
    await accounts.update_one({"_id": int(chat_id)}, {"$set": {"status": "active"}})
    return await get_account(chat_id)


async def set_status(chat_id: int, status: str) -> dict | None:
    from app.db import accounts
    if status not in VALID_STATUSES:
        raise AccountError(f"invalid status {status!r}")
    await accounts.update_one({"_id": int(chat_id)}, {"$set": {"status": status}})
    return await get_account(chat_id)


async def set_paid(chat_id: int, active: bool, **fields) -> dict | None:
    """Manual entitlement / Stripe-webhook entry point. Flipping to paid on an onboarded account
    activates it; losing paid pauses an active one."""
    from app.db import accounts

    acct = await accounts.find_one({"_id": int(chat_id)})
    if acct is None:
        return None
    paid = {**acct.get("paid", _empty_paid()), "active": active, **fields}
    updates = {"paid": paid}
    if active and acct.get("status") in ("onboarding", "paused"):
        updates["status"] = "active"
    elif not active and acct.get("status") == "active":
        updates["status"] = "paused"
    await accounts.update_one({"_id": int(chat_id)}, {"$set": updates})
    return await get_account(chat_id)


async def set_comp(chat_id: int, comp: bool, note: str | None = None) -> dict | None:
    """Mark an account as comp (bypasses billing) or not — for internal/friend accounts."""
    from app.db import accounts
    updates: dict = {"comp": bool(comp)}
    if note is not None:
        updates["comp_note"] = note or None
    await accounts.update_one({"_id": int(chat_id)}, {"$set": updates})
    return await get_account(chat_id)


async def set_disabled(chat_id: int, disabled: bool) -> dict | None:
    """Hard-disable (ban) or re-enable an account. Disabled accounts are blocked from the bot and
    receive no deliveries (see is_entitled + the telegram guard)."""
    from app.db import accounts
    await accounts.update_one({"_id": int(chat_id)}, {"$set": {"disabled": bool(disabled)}})
    return await get_account(chat_id)


# --- manual billing (PayNow) -------------------------------------------------
async def start_pending_payment(chat_id: int) -> dict | None:
    """Onboarding finished but billing is ON → park the account awaiting payment."""
    from app.db import accounts
    await accounts.update_one({"_id": int(chat_id)}, {"$set": {"status": "pending_payment"}})
    return await get_account(chat_id)


async def activate_subscription(chat_id: int, period_days: int, *, provider: str = "paynow") -> dict | None:
    """Mark a manual payment confirmed: paid.active, a fresh `current_period_end`, status active.
    Used by the admin Activate action (and later a Stripe webhook). Extends from the later of
    now / the existing period_end so an early renewal stacks rather than truncates."""
    from app.db import accounts
    acct = await accounts.find_one({"_id": int(chat_id)})
    if acct is None:
        return None
    now = datetime.now(timezone.utc)
    base = now
    cur = (acct.get("paid") or {}).get("current_period_end")
    if isinstance(cur, datetime):
        cur = cur if cur.tzinfo else cur.replace(tzinfo=timezone.utc)
        base = max(now, cur)
    period_end = base + timedelta(days=period_days)
    paid = {**(acct.get("paid") or {}), "active": True, "plan": provider,
            "current_period_end": period_end, "last_payment_at": now,
            "renewal_nudged": False}   # fresh cycle → eligible for a future renewal nudge
    await accounts.update_one({"_id": int(chat_id)},
                              {"$set": {"paid": paid, "status": "active"}})
    return await get_account(chat_id)


async def grandfather_existing(note: str = "grandfathered") -> int:
    """One-time: comp every existing account (run right before flipping billing ON so current
    users — all friends — keep free access). Returns the number newly comped."""
    from app.db import accounts
    res = await accounts.update_many(
        {"comp": {"$ne": True}}, {"$set": {"comp": True, "comp_note": note}})
    return res.modified_count
