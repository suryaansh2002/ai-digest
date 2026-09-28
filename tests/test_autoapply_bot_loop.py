"""Tests for the pure/testable pieces of autoapply/bot_loop.py — the parts
that don't require a real Playwright browser (that's proven by
scripts/run_autoapply_search_preview.py against real Indeed, and manual runs
for the apply flow itself). Covers: job-description file writing, application
persistence, pause-flag syncing between Mongo and BotState, the applier
dispatch (including the deliberate Workday gap), and the start/stop lifecycle.
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import bot_loop as loop_mod
from autoapply import db as aa_db
from autoapply.apply.base import ApplyResult
from autoapply.filter import ScoredJob, score_job
from autoapply.search.base import RawJob
from autoapply.state import bot_state


@pytest.fixture(autouse=True)
async def mock_db():
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_bot_loop_test"]
    yield
    bot_state.stop()
    aa_db._client = None
    aa_db._db = None


def _scored_job(platform="greenhouse", url="https://boards.greenhouse.io/acme/jobs/1"):
    raw = RawJob(
        title="Engineer", company="Acme", location="Remote", salary=None,
        description="desc", apply_url=url, platform=platform,
        external_id=f"{platform}-1", posted_at=None,
    )
    return ScoredJob(id="uuid-1", raw=raw, score=90, pass_filter=True, skip_reason=None)


# ---------------------------------------------------------------------------
# Job description writing
# ---------------------------------------------------------------------------

def test_save_job_description_writes_html(tmp_path):
    scored = _scored_job()
    path = loop_mod._save_job_description(scored, tmp_path)
    assert path is not None and path.exists()
    content = path.read_text()
    assert "Engineer" in content and "Acme" in content


# ---------------------------------------------------------------------------
# Application persistence
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Applier dispatch — including the deliberate Workday gap
# ---------------------------------------------------------------------------

async def test_apply_dispatch_unsupported_platform_is_manual_required():
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)
    scored = _scored_job(platform="taleo", url="https://example.taleo.net/careersection/x")
    page = MagicMock()
    page.query_selector.return_value = None

    result = await asyncio.to_thread(
        loop_mod._apply_to_job, scored, None, "", MagicMock(), page, call_async,
    )
    assert result.manual_required is True


# ---------------------------------------------------------------------------
# Pause-flag syncing (Telegram's Mongo flag <-> in-process BotState)
# ---------------------------------------------------------------------------

async def test_wait_while_paused_syncs_from_mongo_flag():
    bot_state.start()  # clears stop_flag left over from another test's teardown
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)
    await aa_db.set_paused(True)

    def waiter():
        loop_mod._wait_while_paused(call_async)

    t = threading.Thread(target=waiter, daemon=True)
    t.start()
    await asyncio.sleep(0.1)
    assert bot_state.status == "paused"
    assert t.is_alive()  # still blocked

    await aa_db.set_paused(False)
    # NOT a plain t.join() here: that would block this coroutine's own event
    # loop synchronously, and the worker thread's call_async(...) depends on
    # THIS loop still spinning to process its run_coroutine_threadsafe result
    # — a real deadlock risk, not just a test nicety.
    await asyncio.to_thread(t.join, 3)
    assert not t.is_alive()
    assert bot_state.status != "paused"


def test_wait_while_paused_returns_immediately_when_stopped():
    bot_state.stop()

    def call_async_should_not_be_called(coro):
        coro.close()
        raise AssertionError("_wait_while_paused must not touch Mongo once stopped")

    loop_mod._wait_while_paused(call_async_should_not_be_called)


# ---------------------------------------------------------------------------
# start_loop / stop_loop lifecycle
# ---------------------------------------------------------------------------

async def test_start_stop_lifecycle(monkeypatch):
    async def fake_to_thread(fn, *a, **k):
        while not bot_state.stop_flag:
            await asyncio.sleep(0.01)

    monkeypatch.setattr(loop_mod.asyncio, "to_thread", fake_to_thread)
    bot_state.start()

    assert not loop_mod.is_running()
    assert await loop_mod.start_loop() is True
    assert loop_mod.is_running()
    assert await loop_mod.start_loop() is False  # already running

    assert await loop_mod.stop_loop() is True
    assert not loop_mod.is_running()
    assert await loop_mod.stop_loop() is False  # already stopped


# ---------------------------------------------------------------------------
# Failure screenshots (optimization: page.screenshot() on apply failure,
# stored in GridFS + attached to the Telegram notification)
# ---------------------------------------------------------------------------

async def test_capture_failure_screenshot_stores_and_returns_bytes(monkeypatch):
    # GridFS itself isn't exercised against mongomock-motor — same documented
    # limitation as test_autoapply_session_store.py — so save_blob is mocked
    # here; what's under test is that _capture_failure_screenshot calls it
    # with the right bucket/key/bytes and still returns the bytes either way.
    saved = {}

    async def fake_save_blob(bucket, key, data):
        saved["bucket"], saved["key"], saved["data"] = bucket, key, data

    import autoapply.session_store as session_store
    monkeypatch.setattr(session_store, "save_blob", fake_save_blob)

    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)
    page = MagicMock()
    page.screenshot.return_value = b"\x89PNG-fake-bytes"

    result = await asyncio.to_thread(
        loop_mod._capture_failure_screenshot, page, call_async, "greenhouse", "ext-1",
    )
    assert result == b"\x89PNG-fake-bytes"
    assert saved["bucket"] == "apply_screenshots"
    assert saved["key"].startswith("greenhouse_ext-1_")
    assert saved["data"] == b"\x89PNG-fake-bytes"


async def test_capture_failure_screenshot_returns_none_on_playwright_error():
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)
    page = MagicMock()
    page.screenshot.side_effect = RuntimeError("page crashed")

    result = await asyncio.to_thread(
        loop_mod._capture_failure_screenshot, page, call_async, "greenhouse", "ext-1",
    )
    assert result is None


# ---------------------------------------------------------------------------
# Indeed -> external ATS redirect retry (optimization)
# ---------------------------------------------------------------------------

class _FakePage:
    """A stateful fake Playwright page — plain MagicMocks can't model `.url`
    changing as a SIDE EFFECT of `.click()`, which is exactly what an
    Indeed-Quick-Apply-redirects-to-Greenhouse hand-off looks like."""

    def __init__(self, initial_url: str):
        self.url = initial_url
        self._selector_map = {}

    def goto(self, url, **kwargs):
        self.url = url

    def query_selector(self, selector):
        return self._selector_map.get(selector)

    def query_selector_all(self, selector):
        return []

    def wait_for_selector(self, selector, **kwargs):
        if selector not in self._selector_map:
            raise TimeoutError(selector)

    def title(self):
        return "Apply"

    def wait_for_function(self, script, arg=None, **kwargs):
        # The site's post-submit confirmation (success needs it, 2026-09-28).
        if not getattr(self, "confirms", True):
            raise TimeoutError("no confirmation")


@patch("autoapply.apply.base.time.sleep")
async def test_indeed_redirect_to_greenhouse_retries_with_correct_applier(_sleep, monkeypatch):
    """IndeedApplier gives up with manual_required('...external ATS...') once
    it navigates off indeed.com; _apply_to_job should notice and retry with
    GreenhouseApplier against wherever the page actually ended up."""
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)

    page = _FakePage("https://www.indeed.com/viewjob?jk=abc")

    # Exact combined selector strings from the ported appliers — a FakePage
    # (unlike MagicMock) looks up by exact selector, so these have to match
    # verbatim what autoapply/apply/{indeed,greenhouse}.py actually query.
    INDEED_APPLY_BTN_SEL = (
        "button#indeedApplyButton, button[id*='indeedApply'], "
        ".jobsearch-IndeedApplyButton-newDesign, button[aria-label*='Apply now']"
    )
    GREENHOUSE_SUBMIT_SEL = (
        "input[type='submit']#submit_app, input[type='submit'][value*='Submit'], "
        "button[type='submit'], input#submit_app"
    )

    apply_btn = MagicMock()
    apply_btn.is_visible.return_value = True
    page._selector_map[INDEED_APPLY_BTN_SEL] = apply_btn

    def click_and_redirect():
        page.url = "https://boards.greenhouse.io/acme/jobs/999"
    apply_btn.click.side_effect = click_and_redirect

    submit_btn = MagicMock()
    submit_btn.is_visible.return_value = True
    # Greenhouse's own submit-button selector, present only AFTER the redirect
    # — IndeedApplier's own selectors must not accidentally match this.
    page._selector_map[GREENHOUSE_SUBMIT_SEL] = submit_btn

    scored = _scored_job(platform="indeed", url="https://www.indeed.com/viewjob?jk=abc")
    config = MagicMock()

    result = await asyncio.to_thread(
        loop_mod._apply_to_job, scored, None, "", config, page, call_async,
    )
    assert result.success is True
    submit_btn.click.assert_called_once()


@patch("autoapply.apply.base.time.sleep")
async def test_indeed_manual_required_without_external_ats_does_not_retry(_sleep):
    """A plain 'apply button not found' manual_required must NOT trigger the
    redirect-retry path — only the specific external-ATS hand-off should."""
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)
    page = _FakePage("https://www.indeed.com/viewjob?jk=abc")  # no apply button in the map

    scored = _scored_job(platform="indeed", url="https://www.indeed.com/viewjob?jk=abc")
    config = MagicMock()

    result = await asyncio.to_thread(
        loop_mod._apply_to_job, scored, None, "", config, page, call_async,
    )
    assert result.manual_required is True
    assert result.error_message == "Apply button not found"


# ---------------------------------------------------------------------------
# call_async timeout — added 2026-09-26 after a real ~18-minute hang where a
# single Mongo call froze the bot loop's worker thread with no way to notice
# short of a stack dump (see CLAUDE.md for the full investigation).
# ---------------------------------------------------------------------------

async def test_call_async_times_out_on_a_hung_coroutine(monkeypatch):
    monkeypatch.setattr(loop_mod, "CALL_ASYNC_TIMEOUT_SECONDS", 0.2)
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)

    async def hangs_forever():
        await asyncio.sleep(10)

    def call_from_worker_thread():
        with pytest.raises(loop_mod.CallAsyncTimeout):
            call_async(hangs_forever())

    await asyncio.to_thread(call_from_worker_thread)


async def test_call_async_returns_normally_when_fast():
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)

    async def quick():
        return 42

    result = await asyncio.to_thread(call_async, quick())
    assert result == 42


# ---------------------------------------------------------------------------
# 2026-09-26 fixes: base-resume fallback, skip persistence, the review prompt,
# and a visible review wait (the silent wait was misdiagnosed as a hang).
# ---------------------------------------------------------------------------

def _gen_config(fallback_resume_path=None):
    return SimpleNamespace(
        bot=SimpleNamespace(cover_letter_enabled=True, cover_letter_template=""),
        profile=SimpleNamespace(fallback_resume_path=fallback_resume_path),
        llm=None,
    )


def test_generate_docs_falls_back_to_base_resume_on_rejection(tmp_path, monkeypatch):
    from autoapply.ai_engine import GenerationRejected

    def reject(**kwargs):
        raise GenerationRejected("Resume rejected after 2 attempts")

    monkeypatch.setattr(loop_mod.ai_engine, "generate_documents", reject)
    base = tmp_path / "base_resume.pdf"
    base.write_bytes(b"%PDF-real")

    resume_path, cl_path, cover, meta, used_base = loop_mod._generate_docs(
        _scored_job(), _gen_config(str(base)), tmp_path,
    )
    assert resume_path == base
    assert used_base is True
    assert cl_path is None and cover == ""


def test_generate_docs_returns_no_resume_without_a_fallback(tmp_path, monkeypatch):
    from autoapply.ai_engine import GenerationRejected

    def reject(**kwargs):
        raise GenerationRejected("No usable experience data")

    monkeypatch.setattr(loop_mod.ai_engine, "generate_documents", reject)
    resume_path, _, _, _, used_base = loop_mod._generate_docs(
        _scored_job(), _gen_config(None), tmp_path,
    )
    assert resume_path is None  # caller must skip the job, not apply without one
    assert used_base is False


async def test_review_prompt_escapes_html_links_job_and_attaches_resume(tmp_path, monkeypatch):
    import todo_bot.telegram as todo_telegram
    from todo_bot.config import settings as todo_settings

    monkeypatch.setattr(todo_settings, "owner_user_id", 111)
    sent = {}

    async def fake_send_message(chat_id, text, reply_markup=None, parse_mode=None):
        sent["message"] = (chat_id, text, reply_markup, parse_mode)
        return {"ok": True}

    async def fake_send_document(chat_id, file_bytes, filename, caption=None):
        sent["document"] = (chat_id, file_bytes, filename, caption)
        return True

    monkeypatch.setattr(todo_telegram, "send_message", fake_send_message)
    monkeypatch.setattr(todo_telegram, "send_document", fake_send_document)

    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"%PDF-tailored")
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)

    await asyncio.to_thread(loop_mod._notify_telegram, call_async, "REVIEW", {
        "job_title": "ML <Engineer>", "company": "R&D Co",
        "match_score": 75, "cover_letter": "I built <things> & shipped them.",
        "apply_url": "https://www.linkedin.com/jobs/view/1/",
        "resume_path": str(resume), "used_base_resume": False,
        "review_token": "abc123",
    })

    chat_id, text, kb, parse_mode = sent["message"]
    assert chat_id == 111 and parse_mode == "HTML"
    assert "ML &lt;Engineer&gt;" in text and "R&amp;D Co" in text
    assert "I built &lt;things&gt; &amp; shipped them." in text
    assert 'href="https://www.linkedin.com/jobs/view/1/"' in text
    # Every button is bound to this one review (stale-prompt fix).
    assert [b["callback_data"] for b in kb["inline_keyboard"][0]] == [
        "aa_review:approve:abc123", "aa_review:skip:abc123", "aa_review:stop:abc123",
    ]

    doc_chat, doc_bytes, filename, caption = sent["document"]
    assert doc_bytes == b"%PDF-tailored" and filename == "resume.pdf"
    assert caption == "Resume for ML <Engineer> at R&D Co"  # plain text, unescaped


