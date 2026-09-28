"""Tests for autoapply/portal_auth.py — domain extraction, login-wall
detection, and credential storage (encrypted at rest) against mongomock-motor.

PortalAuthManager's credential methods are sync and call back into async
Mongo via a `call_async` bridge (they're designed to run on the bot loop's
worker thread) — tests exercise that for real via `asyncio.to_thread` +
`run_coroutine_threadsafe` against the test's own running loop, the same
pattern autoapply/bot_loop.py uses in production.
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import asyncio
from unittest.mock import MagicMock

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import db as aa_db
from autoapply.bot_loop import _call_async_factory
from autoapply.portal_auth import PortalAuthManager


@pytest.fixture(autouse=True)
async def mock_db():
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_portal_auth_test"]
    yield
    aa_db._client = None
    aa_db._db = None


@pytest.fixture
async def manager():
    loop = asyncio.get_running_loop()
    return PortalAuthManager(call_async=_call_async_factory(loop))


@pytest.mark.parametrize("url,expected", [
    ("https://adobe.myworkdayjobs.com/en-US/adobe/job/123", "adobe.myworkdayjobs.com"),
    ("https://boards.greenhouse.io/stripe/jobs/456", "boards.greenhouse.io/stripe"),
    ("https://jobs.lever.co/openai/789", "jobs.lever.co/openai"),
    ("https://careers.google.com/apply", "careers.google.com"),
])
def test_extract_domain(url, expected):
    assert PortalAuthManager.extract_domain(url) == expected


def test_detect_portal_type():
    assert PortalAuthManager.detect_portal_type("https://boards.greenhouse.io/x") == "greenhouse"
    assert PortalAuthManager.detect_portal_type("https://careers.mycompany.com/x") == "generic"


def test_detect_login_wall_by_url():
    page = MagicMock()
    page.url = "https://example.com/login"
    page.query_selector.return_value = None
    assert PortalAuthManager.detect_login_wall(page) is True


def test_detect_login_wall_by_dom():
    page = MagicMock()
    page.url = "https://example.com/apply"

    def qs(selector):
        return MagicMock() if "password" in selector else None

    page.query_selector.side_effect = qs
    assert PortalAuthManager.detect_login_wall(page) is True


def test_no_login_wall_when_clean():
    page = MagicMock()
    page.url = "https://example.com/apply"
    page.query_selector.return_value = None
    assert PortalAuthManager.detect_login_wall(page) is False


async def test_credential_round_trip_is_encrypted(manager):
    domain = "boards.greenhouse.io/acme"

    await asyncio.to_thread(
        manager.store_credential, domain, "me@example.com", "s3cret", "greenhouse",
    )

    raw = await aa_db.get_portal_credential_by_domain(domain)
    assert raw["password_hash"] != "s3cret"  # encrypted at rest

    cred = await asyncio.to_thread(manager.get_credential, domain)
    assert cred == ("me@example.com", "s3cret")  # decrypted on read


async def test_get_credential_returns_none_when_absent(manager):
    assert await asyncio.to_thread(manager.get_credential, "nowhere.example.com") is None


async def test_delete_credential(manager):
    domain = "jobs.lever.co/acme"
    await asyncio.to_thread(manager.store_credential, domain, "me@x.com", "pw")
    assert await asyncio.to_thread(manager.delete_credential, domain) is True
    assert await asyncio.to_thread(manager.get_credential, domain) is None


async def test_try_auto_login_generic_success(manager, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *a, **k: None)
    domain = "careers.example.com"
    await asyncio.to_thread(manager.store_credential, domain, "me@x.com", "pw")

    page = MagicMock()
    email_input = MagicMock()
    email_input.is_visible.return_value = True
    pw_input = MagicMock()
    submit_btn = MagicMock()
    submit_btn.is_visible.return_value = True

    # `input[type="password"]:visible` is used BOTH by _login_generic (to find
    # the field to fill) and by detect_login_wall's post-submit re-check — the
    # exact same selector string, so a real page would differ (field gone once
    # navigated away); this mock instead returns it once, then None, to model
    # "the password field is gone after a successful login". Matched by EXACT
    # selector string (not substring) — a substring match on "email" would
    # wrongly also match detect_login_wall's Workday selector
    # '[data-automation-id="signIn-email"]'.
    password_lookups = {"count": 0}

    def qs(selector):
        if selector == 'input[type="email"]':
            return email_input
        if selector == 'input[type="password"]:visible':
            password_lookups["count"] += 1
            return pw_input if password_lookups["count"] == 1 else None
        if selector == 'button[type="submit"]':
            return submit_btn
        return None

    page.query_selector.side_effect = qs
    # After "submitting", no more login wall (URL changed away from login).
    page.url = "https://careers.example.com/dashboard"

    ok = await asyncio.to_thread(manager.try_auto_login, page, domain, "generic")
    assert ok is True

    cred_doc = await aa_db.get_portal_credential_by_domain(domain)
    assert cred_doc["login_success_count"] == 1


async def test_try_auto_login_no_credentials_returns_false(manager):
    page = MagicMock()
    ok = await asyncio.to_thread(
        manager.try_auto_login, page, "no-creds.example.com", "generic",
    )
    assert ok is False
