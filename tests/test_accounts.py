"""Hermetic tests for the Telegram-first account model (Phase 2). Pure builders/predicates only —
the async Mongo wrappers are covered by integration, not here. Accounts are keyed by chat_id;
entitlement requires `paid` only when `billing_enabled`."""
from datetime import datetime, timezone

import pytest

from app.users import accounts as A
from app.users.accounts import (
    AccountError,
    editions_to_deliver,
    is_entitled,
    new_account_doc,
    normalize_email,
)

NOW = datetime(2026, 6, 4, tzinfo=timezone.utc)

BIZ = {"role": "founder_exec", "goals": ["strategic_calls"], "depth": "comfortable",
       "interests": ["industry", "analysis"], "industry": "finance"}
TECH = {"role": "ml_engineer", "subfields": ["llms_nlp"], "depth": "deep"}


# --- email --------------------------------------------------------------------
def test_normalize_email_lowercases_and_trims():
    assert normalize_email("  Foo@Bar.COM ") == "foo@bar.com"


@pytest.mark.parametrize("bad", ["", "nope", "@x.com", "a@", "a b@x.com"])
def test_normalize_email_rejects_garbage(bad):
    with pytest.raises(AccountError):
        normalize_email(bad)


# --- new_account_doc (chat_id-keyed) -----------------------------------------
def test_new_account_doc_keyed_by_chat_id():
    doc = new_account_doc(12345, now=NOW, editions=["business"],
                          profiles={"business": BIZ}, email="A@x.com")
    assert doc["_id"] == 12345 and doc["email"] == "a@x.com"
    assert doc["editions"] == ["business"]
    assert doc["status"] == "onboarding"
    assert doc["paid"]["active"] is False and doc["email_verified"] is False
    assert set(doc["profile"]) == {"business"}
    assert doc["created_at"] == NOW


def test_new_account_doc_blank_start():
    # Telegram-first: an account can begin empty and the onboarding FSM fills it in.
    doc = new_account_doc(9, now=NOW)
    assert doc["_id"] == 9 and doc["editions"] == [] and doc["profile"] == {}
    assert doc["email"] is None and doc["status"] == "onboarding"


def test_new_account_doc_both_editions_validates_each_profile():
    doc = new_account_doc(7, now=NOW, editions=["tech", "business"],
                          profiles={"tech": TECH, "business": BIZ})
    assert doc["editions"] == ["tech", "business"]
    assert set(doc["profile"]) == {"tech", "business"}


def test_new_account_rejects_unknown_edition():
    with pytest.raises(AccountError):
        new_account_doc(1, now=NOW, editions=["crypto"], profiles={"crypto": {}})


def test_new_account_dedupes_editions():
    doc = new_account_doc(1, now=NOW, editions=["business", "business"],
                          profiles={"business": BIZ})
    assert doc["editions"] == ["business"]


def test_new_account_propagates_invalid_profile():
    with pytest.raises(Exception):  # ProfileError subclasses ValueError
        new_account_doc(1, now=NOW, editions=["business"],
                        profiles={"business": {**BIZ, "role": "wizard"}})


# --- entitlement (billing-aware) ---------------------------------------------
def _acct(**over):
    base = {"editions": ["business"], "status": "active", "paid": {"active": True}}
    base.update(over)
    return base


def test_is_entitled_no_billing_ignores_paid(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: False)
    assert is_entitled(_acct()) is True
    assert is_entitled(_acct(paid={"active": False})) is True   # paid not required when billing off
    assert is_entitled(_acct(status="onboarding")) is False     # but must be active
    assert is_entitled(None) is False


def test_is_entitled_requires_paid_when_billing_on(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: True)
    assert is_entitled(_acct()) is True
    assert is_entitled(_acct(paid={"active": False})) is False
    assert is_entitled(_acct(status="paused")) is False


def test_editions_to_deliver(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: False)
    assert editions_to_deliver(_acct(editions=["tech", "business"])) == ["tech", "business"]
    assert editions_to_deliver(_acct(status="canceled")) == []
    assert editions_to_deliver(None) == []


def test_disabled_account_never_entitled(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: False)  # even with billing off
    assert is_entitled(_acct(disabled=True)) is False


def test_comp_bypasses_billing(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: True)   # billing ON
    assert is_entitled(_acct(paid={"active": False}, comp=True)) is True    # comp bypasses pay
    assert is_entitled(_acct(paid={"active": False}, comp=False)) is False  # non-comp must pay
    assert is_entitled(_acct(paid={"active": False}, comp=True, disabled=True)) is False


def test_admin_bypasses_billing(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: True)
    assert is_entitled(_acct(paid={"active": False}, admin=True)) is True   # admins never pay


def test_comp_chat_ids_allowlist_bypasses_billing(monkeypatch):
    monkeypatch.setattr(A, "billing_enabled", lambda: True)
    monkeypatch.setattr(A.settings, "comp_chat_ids", "111, 222")
    assert is_entitled({"_id": 111, "status": "active", "paid": {"active": False}}) is True
    assert is_entitled({"_id": 333, "status": "active", "paid": {"active": False}}) is False
