"""Canonical signup account model (Phase 2 / NEXT_STEPS §8).

One account = one paying user, identified by EMAIL (magic-link auth). Distinct from the
legacy chat_id-keyed `users` collection (bot subscribers with no email). The real delivery
key, `telegram_chat_id`, is set later via the /start <token> bind — so a fresh account
starts in `pending_telegram` and only becomes `active` once it's paid AND Telegram-bound.

A user may take one OR both editions (`editions` is always an array). Each subscribed
edition has its own questionnaire answers under `profile[edition]` (§9), validated here so
the stored profile can never drift from the questionnaire contract.

Pure builders/predicates (new_account_doc, normalize_email, is_entitled, editions_to_deliver)
are unit-tested; the async functions are thin Mongo wrappers around them.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.profiles import EDITIONS, validate_profile

VALID_STATUSES = ("pending_telegram", "active", "paused", "canceled")


class AccountError(ValueError):
    """Invalid signup/account input (bad email, edition, or profile)."""


def normalize_email(email: str) -> str:
    e = (email or "").strip().lower()
    if "@" not in e or e.startswith("@") or e.endswith("@") or " " in e:
        raise AccountError(f"invalid email: {email!r}")
    return e


def _clean_editions(editions) -> list[str]:
    eds = list(editions or [])
    if not eds:
        raise AccountError("pick at least one edition")
    bad = [e for e in eds if e not in EDITIONS]
    if bad:
        raise AccountError(f"unknown editions: {bad} (expected {EDITIONS})")
    seen: set[str] = set()
    return [e for e in eds if not (e in seen or seen.add(e))]


def _empty_paid() -> dict:
    return {"active": False, "plan": None, "trial_end": None, "current_period_end": None,
            "stripe_customer_id": None, "stripe_subscription_id": None}


def new_account_doc(email: str, editions, profiles: dict, *, now: datetime,
                    admin: bool = False) -> dict:
    """Build a new account document (pure; pass `now`). Validates the email, that every
    selected edition is real and has a questionnaire profile, and each profile against its
    edition's schema. New accounts start unpaid and `pending_telegram`."""
    email = normalize_email(email)
    editions = _clean_editions(editions)
    profiles = profiles or {}
    validated: dict[str, dict] = {}
    for ed in editions:
        if ed not in profiles or profiles[ed] is None:
            raise AccountError(f"missing questionnaire answers for edition {ed!r}")
        validated[ed] = validate_profile(profiles[ed], edition=ed)
    return {
        "_id": email,
        "email": email,
        "telegram_username": None,
        "telegram_chat_id": None,
        "editions": editions,
        "status": "pending_telegram",
        "paid": _empty_paid(),
        "profile": validated,
        "profile_updated_at": now,
        "created_at": now,
        "admin": admin,
    }


def is_entitled(account: dict) -> bool:
    """True if this account should receive paid deliveries: paid, active, and Telegram-bound."""
    if not account:
        return False
    return bool(account.get("paid", {}).get("active")
                and account.get("status") == "active"
                and account.get("telegram_chat_id"))


def editions_to_deliver(account: dict) -> list[str]:
    """The editions this account should actually receive right now (empty unless entitled)."""
    return list(account.get("editions", [])) if is_entitled(account) else []


# --- async Mongo wrappers ----------------------------------------------------
async def create_or_update_signup(email: str, editions, profiles: dict) -> dict:
    """Upsert a signup. New email -> create (pending_telegram, unpaid). Existing -> update
    its editions + profiles (and re-validate), preserving paid/telegram/status. Returns the
    stored account doc."""
    from app.db import accounts

    now = datetime.now(timezone.utc)
    fresh = new_account_doc(email, editions, profiles, now=now)
    existing = await accounts.find_one({"_id": fresh["_id"]})
    if existing is None:
        await accounts.insert_one(fresh)
        return fresh
    await accounts.update_one(
        {"_id": fresh["_id"]},
        {"$set": {"editions": fresh["editions"], "profile": fresh["profile"],
                  "profile_updated_at": now}},
    )
    return await accounts.find_one({"_id": fresh["_id"]})


async def get_account(email: str) -> dict | None:
    from app.db import accounts
    return await accounts.find_one({"_id": normalize_email(email)})


async def get_account_by_chat_id(chat_id: int) -> dict | None:
    from app.db import accounts
    return await accounts.find_one({"telegram_chat_id": chat_id})


async def bind_telegram(email: str, chat_id: int, username: str | None = None) -> dict | None:
    """Attach a Telegram chat to an account (the /start <token> handshake). Activates the
    account if it's paid and was only waiting on the Telegram bind."""
    from app.db import accounts

    email = normalize_email(email)
    acct = await accounts.find_one({"_id": email})
    if acct is None:
        return None
    updates = {"telegram_chat_id": chat_id, "telegram_username": username}
    if acct.get("status") == "pending_telegram" and acct.get("paid", {}).get("active"):
        updates["status"] = "active"
    await accounts.update_one({"_id": email}, {"$set": updates})
    return await accounts.find_one({"_id": email})


async def set_profile(email: str, edition: str, profile: dict) -> dict | None:
    """Overwrite one edition's questionnaire answers (preferences page save)."""
    from app.db import accounts

    validated = validate_profile(profile, edition=edition)
    await accounts.update_one(
        {"_id": normalize_email(email)},
        {"$set": {f"profile.{edition}": validated,
                  "profile_updated_at": datetime.now(timezone.utc)}},
    )
    return await accounts.find_one({"_id": normalize_email(email)})


async def set_editions(email: str, editions) -> dict | None:
    from app.db import accounts
    await accounts.update_one(
        {"_id": normalize_email(email)}, {"$set": {"editions": _clean_editions(editions)}})
    return await accounts.find_one({"_id": normalize_email(email)})


async def set_paid(email: str, active: bool, **fields) -> dict | None:
    """Manual entitlement now; Stripe webhooks will call this later. Flipping to paid+active
    on a Telegram-bound account moves it to `active`; losing paid moves it to `paused`."""
    from app.db import accounts

    email = normalize_email(email)
    acct = await accounts.find_one({"_id": email})
    if acct is None:
        return None
    paid = {**acct.get("paid", _empty_paid()), "active": active, **fields}
    updates = {"paid": paid}
    if active and acct.get("telegram_chat_id"):
        updates["status"] = "active"
    elif not active and acct.get("status") == "active":
        updates["status"] = "paused"
    await accounts.update_one({"_id": email}, {"$set": updates})
    return await accounts.find_one({"_id": email})
