"""Hermetic tests for the account model (Phase 2). Pure builders/predicates only — the
async functions are thin Mongo wrappers tested via integration, not here."""
from datetime import datetime, timezone

import pytest

from app.accounts import (
    AccountError,
    editions_to_deliver,
    is_entitled,
    new_account_doc,
    normalize_email,
)

NOW = datetime(2026, 6, 4, tzinfo=timezone.utc)

BIZ = {"role": "founder_exec", "goals": ["strategic_calls"], "depth": "comfortable",
       "interests": ["industry", "analysis"], "industry": "finance"}
TECH = {"role": "ml_engineer", "subfields": ["llms_nlp"], "depth": "deep",
        "stack": ["pytorch"], "wants": ["papers"]}


# --- email --------------------------------------------------------------------
def test_normalize_email_lowercases_and_trims():
    assert normalize_email("  Foo@Bar.COM ") == "foo@bar.com"


@pytest.mark.parametrize("bad", ["", "nope", "@x.com", "a@", "a b@x.com"])
def test_normalize_email_rejects_garbage(bad):
    with pytest.raises(AccountError):
        normalize_email(bad)


# --- new_account_doc ----------------------------------------------------------
def test_new_account_doc_single_edition():
    doc = new_account_doc("A@x.com", ["business"], {"business": BIZ}, now=NOW)
    assert doc["_id"] == "a@x.com" and doc["email"] == "a@x.com"
    assert doc["editions"] == ["business"]
    assert doc["status"] == "pending_telegram"
    assert doc["paid"]["active"] is False and doc["telegram_chat_id"] is None
    assert set(doc["profile"]) == {"business"}
    assert doc["created_at"] == NOW


def test_new_account_doc_both_editions_validates_each_profile():
    doc = new_account_doc("b@x.com", ["tech", "business"],
                          {"tech": TECH, "business": BIZ}, now=NOW)
    assert doc["editions"] == ["tech", "business"]
    assert set(doc["profile"]) == {"tech", "business"}


def test_new_account_requires_profile_for_each_edition():
    with pytest.raises(AccountError):
        new_account_doc("c@x.com", ["tech", "business"], {"tech": TECH}, now=NOW)  # business missing


def test_new_account_rejects_unknown_edition():
    with pytest.raises(AccountError):
        new_account_doc("d@x.com", ["crypto"], {"crypto": {}}, now=NOW)


def test_new_account_requires_at_least_one_edition():
    with pytest.raises(AccountError):
        new_account_doc("e@x.com", [], {}, now=NOW)


def test_new_account_propagates_invalid_profile():
    bad_biz = {**BIZ, "role": "wizard"}
    with pytest.raises(Exception):  # ProfileError subclasses ValueError
        new_account_doc("f@x.com", ["business"], {"business": bad_biz}, now=NOW)


def test_new_account_dedupes_editions():
    doc = new_account_doc("g@x.com", ["business", "business"], {"business": BIZ}, now=NOW)
    assert doc["editions"] == ["business"]


# --- entitlement --------------------------------------------------------------
def _acct(**over):
    base = {"editions": ["business"], "status": "active",
            "paid": {"active": True}, "telegram_chat_id": 123}
    base.update(over)
    return base


def test_is_entitled_true_when_paid_active_and_bound():
    assert is_entitled(_acct()) is True


@pytest.mark.parametrize("over", [
    {"paid": {"active": False}},        # unpaid
    {"status": "pending_telegram"},     # not active
    {"telegram_chat_id": None},         # not bound
    {},                                  # (sanity: base is entitled)
])
def test_is_entitled_requires_all_three(over):
    acct = _acct(**over)
    expected = bool(acct["paid"]["active"] and acct["status"] == "active"
                    and acct["telegram_chat_id"])
    assert is_entitled(acct) is expected


def test_editions_to_deliver_empty_unless_entitled():
    assert editions_to_deliver(_acct(editions=["tech", "business"])) == ["tech", "business"]
    assert editions_to_deliver(_acct(paid={"active": False})) == []
    assert editions_to_deliver(None) == []
