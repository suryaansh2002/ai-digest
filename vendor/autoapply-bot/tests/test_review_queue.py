"""Review queue, active hours / local day, and the applier submit-safety rules
(2026-09-28).

Why: the loop blocked in memory on each review — one unanswered prompt
(MS Capital) stalled it for ~48 hours. Reviews now live in Mongo and the loop
never waits on one. Alongside: the daily limit is keyed to the owner's local
day and rebuilt from Mongo; `ScheduleConfig` is actually enforced; appliers
never retry after clicking Submit, and can dry-run (stop before Submit).
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import bot_loop as loop_mod
from autoapply import db as aa_db
from autoapply import schedule
from autoapply.screening import normalize as schedule_key
from autoapply.apply.base import ApplyResult, BaseApplier
from autoapply.config import ScheduleConfig
from autoapply.filter import ScoredJob
from autoapply.search.base import RawJob
from autoapply.state import bot_state
from autoapply import telegram_bridge as autoapply_bridge
from autoapply.config import settings as todo_settings

OWNER_ID = 111


@pytest.fixture(autouse=True)
async def mock_db(monkeypatch):
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_queue_test"]
    monkeypatch.setattr(todo_settings, "owner_chat_id", OWNER_ID)
    bot_state.start()
    bot_state.reset_daily()
    yield
    bot_state.stop()
    aa_db._client = None
    aa_db._db = None


@pytest.fixture
def sent(monkeypatch):
    calls = []

    async def fake_send_message(chat_id, text, reply_markup=None, parse_mode=None):
        calls.append({"chat_id": chat_id, "text": text, "kb": reply_markup})
        return {"ok": True}

    monkeypatch.setattr(autoapply_bridge.telegram, "send_message", fake_send_message)
    return calls


async def _app(status="pending_review", token="tok1", external_id="linkedin-1", **extra):
    return await aa_db.save_application(
        external_id=external_id, platform="linkedin", job_title="AI Engineer",
        company="MS Capital", location="Singapore", salary=None,
        apply_url="https://www.linkedin.com/jobs/view/1/", match_score=75,
        resume_path=None, cover_letter_path=None, cover_letter_text="Hi",
        status=status, error_message=None,
        extra={"review_token": token, "target_platform": "linkedin",
               "apply_via": "LinkedIn Easy Apply", "description": "Build LLM agents.", **extra},
    )


# ---------------------------------------------------------------------------
# db: the queue itself
# ---------------------------------------------------------------------------

async def test_approve_moves_pending_to_approved_once():
    await _app()
    app = await aa_db.decide_review("tok1", "approve")
    assert app.status == "approved" and app.reviewed_at
    # a double tap / stale button can't act twice
    assert await aa_db.decide_review("tok1", "skip") is None
    assert (await aa_db.get_all_applications())[0].status == "approved"


async def test_unknown_or_missing_token_decides_nothing():
    await _app()
    assert await aa_db.decide_review("other", "approve") is None
    assert await aa_db.decide_review(None, "approve") is None
    assert (await aa_db.get_all_applications())[0].status == "pending_review"


async def test_claim_takes_oldest_approved_first_and_marks_applying():
    a = await _app(token="a", external_id="linkedin-a")
    b = await _app(token="b", external_id="linkedin-b")
    await aa_db.decide_review("b", "approve")
    await asyncio.sleep(0.01)  # Mongo datetimes are millisecond-precision
    await aa_db.decide_review("a", "approve")
    first = await aa_db.claim_next_approved()
    assert first.id == b and first.status == "applying"
    assert (await aa_db.claim_next_approved()).id == a
    assert await aa_db.claim_next_approved() is None


async def test_interrupted_apply_is_never_requeued():
    app_id = await _app(status="applying")
    assert await aa_db.recover_interrupted() == 1
    app = await aa_db.get_application(app_id)
    assert app.status == "unconfirmed"
    assert await aa_db.requeue_application(app_id) is None  # may have been sent


async def test_retry_only_requeues_login_required_or_error():
    ok = await _app(status="login_required", external_id="linkedin-x")
    applied = await _app(status="applied", external_id="linkedin-y")
    assert (await aa_db.requeue_application(ok)).status == "approved"
    assert await aa_db.requeue_application(applied) is None


async def test_applied_count_uses_submission_time():
    app_id = await _app(status="applying")
    await aa_db.finish_application(app_id, "applied", None)
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    assert await aa_db.count_applied_since(since) == 1
    assert await aa_db.count_applied_since(datetime.now(timezone.utc) + timedelta(hours=1)) == 0


# ---------------------------------------------------------------------------
# Telegram bridge: buttons + /autoapply pending|manual|retry
# ---------------------------------------------------------------------------

async def test_owner_approve_queues_and_wakes_the_loop(sent):
    await _app()
    bot_state.wait_for_work(0)  # clear
    assert await autoapply_bridge.handle_callback(OWNER_ID, "aa_review:approve:tok1") is True
    assert (await aa_db.get_all_applications())[0].status == "approved"
    assert bot_state.wait_for_work(0) is True
    assert "Approved" in sent[-1]["text"]


async def test_non_owner_tap_does_nothing(sent):
    await _app()
    assert await autoapply_bridge.handle_callback(222, "aa_review:approve:tok1") is True
    assert (await aa_db.get_all_applications())[0].status == "pending_review"
    assert sent == []


@pytest.mark.parametrize("data", ["aa_review:approve", "aa_review:approve:stale"])
async def test_stale_buttons_do_not_approve_anything(sent, data):
    """The 2026-09-26 bug: an old prompt's Approve approved whatever was pending."""
    await _app()
    await autoapply_bridge.handle_callback(OWNER_ID, data)
    assert (await aa_db.get_all_applications())[0].status == "pending_review"
    assert "no longer active" in sent[-1]["text"]


async def test_skip_is_recorded(sent):
    await _app()
    await autoapply_bridge.handle_callback(OWNER_ID, "aa_review:skip:tok1")
    assert (await aa_db.get_all_applications())[0].status == "skipped"


async def test_stop_button_stops_but_keeps_pending_reviews(sent):
    await _app()
    await autoapply_bridge.handle_callback(OWNER_ID, "aa_review:stop:whatever")
    assert bot_state.stop_flag is True
    assert (await aa_db.get_all_applications())[0].status == "pending_review"


async def test_pending_resends_each_review_with_working_buttons(sent):
    """A review whose prompt never arrived must still be answerable."""
    await _app()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "pending")
    assert "1 review(s) waiting" in sent[-2]["text"]
    assert "MS Capital" in sent[-1]["text"]
    approve = sent[-1]["kb"]["inline_keyboard"][0][0]["callback_data"]
    assert approve == "aa_review:approve:tok1"
    await autoapply_bridge.handle_callback(OWNER_ID, approve)
    assert (await aa_db.get_all_applications())[0].status == "approved"


async def test_approve_and_skip_by_id(sent):
    a = await _app(token="a", external_id="linkedin-a")
    b = await _app(token="b", external_id="linkedin-b")
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"approve {a}")
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"skip #{b}")
    assert (await aa_db.get_application(a)).status == "approved"
    assert (await aa_db.get_application(b)).status == "skipped"
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"approve {a}")  # already decided
    assert "isn't waiting" in sent[-1]["text"]


async def test_manual_command_lists_links_escaped(sent):
    await aa_db.save_application(
        external_id="linkedin-9", platform="linkedin", job_title="ML <Eng>", company="R&D",
        location="Singapore", salary=None, apply_url="https://jobs.apple.com/x?a=1&b=2",
        match_score=70, resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="manual_required", error_message="Apply manually: external application on jobs.apple.com",
    )
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "manual")
    text = sent[-1]["text"]
    assert 'href="https://jobs.apple.com/x?a=1&amp;b=2"' in text
    assert "ML &lt;Eng&gt; @ R&amp;D" in text and "jobs.apple.com" in text


async def test_retry_command(sent):
    app_id = await _app(status="login_required")
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"retry {app_id}")
    assert (await aa_db.get_application(app_id)).status == "approved"
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "retry nope")
    assert "Usage" in sent[-1]["text"]


# ---------------------------------------------------------------------------
# Loop: tailoring queues a review and moves on; approvals get applied
# ---------------------------------------------------------------------------

def _config(apply_mode="review", max_pending=10, max_per_day=3, schedule_cfg=None):
    return SimpleNamespace(
        bot=SimpleNamespace(
            apply_mode=apply_mode, max_pending_reviews=max_pending,
            auto_apply_platforms=["linkedin", "indeed"],
            max_applications_per_day=max_per_day, delay_between_applications_seconds=0,
            timezone="Asia/Singapore", schedule=schedule_cfg or ScheduleConfig(),
            cover_letter_enabled=True, cover_letter_template="",
        ),
        profile=MagicMock(fallback_resume_path=None),
        company_blacklist=[],
    )


def _raw(external_id="linkedin-42"):
    return RawJob(title="AI Engineer", company="MS Capital", location="Singapore", salary=None,
                  description="LLM agents", apply_url="https://www.linkedin.com/jobs/view/42/",
                  platform="linkedin", external_id=external_id, posted_at=None)


def _passing(raw, config, already_applied=False):
    ok = not already_applied
    return ScoredJob(id="x", raw=raw, score=75, pass_filter=ok,
                     skip_reason=None if ok else "Already applied or skipped")


class _FakeBrowser:
    """BrowserManager stand-in: records the mode of every launch."""

    def __init__(self, headless=True):
        self.headless, self.launches = headless, []

    def use_mode(self, headless):
        self.headless = headless

    def get_page(self):
        self.launches.append("headless" if self.headless else "window")
        page = MagicMock()
        page.is_closed.return_value = False
        return page

    def close(self):
        pass


@pytest.fixture
def loop_env(monkeypatch, tmp_path):
    resume = tmp_path / "r.pdf"
    resume.write_bytes(b"%PDF")
    monkeypatch.setattr(loop_mod, "score_job", _passing)
    monkeypatch.setattr(loop_mod, "_resolve_apply_target",
                        lambda page, scored: ("linkedin", scored.raw.apply_url, ""))
    monkeypatch.setattr(loop_mod, "_prepare_docs",
                        lambda scored, config, profile_dir: (resume, None, "Dear team"))
    monkeypatch.setattr(loop_mod, "_notify_telegram", lambda *a, **k: None)
    events = []
    return SimpleNamespace(tmp=tmp_path, events=events,
                           emit=lambda t, **k: events.append((t, k)))


async def test_found_job_is_queued_for_review_without_blocking(loop_env):
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    outcome = await asyncio.to_thread(
        loop_mod._handle_found_job, _raw(), _config(), MagicMock(), call_async,
        loop_env.emit, loop_env.tmp,
    )
    assert outcome == loop_mod.QUEUED  # returned straight away — nothing waited on the owner
    [app] = await aa_db.get_all_applications()
    assert app.status == "pending_review" and app.review_token and app.target_platform == "linkedin"
    review = [k for t, k in loop_env.events if t == "REVIEW"][0]
    assert review["review_token"] == app.review_token and review["application_id"] == app.id


async def test_queue_cap_stops_tailoring_before_any_page_visit(loop_env, monkeypatch):
    await _app(token="p1", external_id="linkedin-p1")
    resolve = MagicMock()
    monkeypatch.setattr(loop_mod, "_resolve_apply_target", resolve)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    outcome = await asyncio.to_thread(
        loop_mod._handle_found_job, _raw(), _config(max_pending=1), MagicMock(), call_async,
        loop_env.emit, loop_env.tmp,
    )
    assert outcome == loop_mod.QUEUE_FULL
    resolve.assert_not_called()
    assert len(await aa_db.get_all_applications()) == 1  # the new job isn't recorded


async def test_full_auto_goes_straight_to_approved(loop_env):
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(
        loop_mod._handle_found_job, _raw(), _config(apply_mode="full_auto"), MagicMock(),
        call_async, loop_env.emit, loop_env.tmp,
    )
    [app] = await aa_db.get_all_applications()
    assert app.status == "approved" and not any(t == "REVIEW" for t, _ in loop_env.events)


@pytest.mark.parametrize("result,status", [
    (ApplyResult(success=True, submit_clicked=True), "applied"),
    (ApplyResult(success=False, submit_clicked=True, error_message="no confirmation"), "unconfirmed"),
    (ApplyResult(success=False, manual_required=True, error_message="Easy Apply button not found"),
     "manual_required"),
    (ApplyResult(success=False, error_message="timeout"), "error"),
])
async def test_process_queue_applies_and_records_outcome(loop_env, monkeypatch, result, status):
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    calls = []
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: calls.append(k) or result)
    monkeypatch.setattr(loop_mod, "_capture_failure_screenshot", lambda *a, **k: None)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)

    assert n == 1 and calls[0]["platform"] == "linkedin"
    assert (await aa_db.get_application(app_id)).status == status
    # "unconfirmed" = Submit clicked: counts toward the daily limit (2026-10-02)
    assert bot_state.applied_today == (1 if status in ("applied", "unconfirmed") else 0)


async def test_daily_limit_leaves_approved_in_the_queue(loop_env, monkeypatch):
    done = await _app(status="applying", token="d", external_id="linkedin-done")
    await aa_db.finish_application(done, "applied", None)  # already 1 applied today
    queued = await _app()
    await aa_db.decide_review("tok1", "approve")
    apply = MagicMock()
    monkeypatch.setattr(loop_mod, "_apply_to_job", apply)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._process_queue, _config(max_per_day=1), MagicMock(),
                                call_async, loop_env.emit)

    assert n == 0 and apply.call_count == 0
    assert bot_state.applied_today == 1  # rebuilt from Mongo, not reset to 0
    assert (await aa_db.get_application(queued)).status == "approved"


async def test_login_not_completed_is_recorded_with_retry_hint(loop_env, monkeypatch):
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(
        success=False, login_required=True, login_domain="indeed.com"))
    monkeypatch.setattr(loop_mod, "LOGIN_WAIT_SECONDS", 0.01)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)
    app = await aa_db.get_application(app_id)
    assert app.status == "login_required" and f"retry {app_id}" in app.error_message


async def test_outside_active_hours_nothing_is_applied(loop_env, monkeypatch):
    await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_in_window", lambda config: False)
    apply = MagicMock()
    monkeypatch.setattr(loop_mod, "_apply_to_job", apply)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    assert await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async,
                                   loop_env.emit) == 0
    apply.assert_not_called()


# ---------------------------------------------------------------------------
# schedule.py
# ---------------------------------------------------------------------------

SGT = "Asia/Singapore"


def _sgt(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=timezone(timedelta(hours=8))).astimezone(timezone.utc)


def test_disabled_schedule_is_always_active():
    assert schedule.in_active_window(ScheduleConfig(enabled=False), SGT) is True


def test_daytime_window_and_days():
    cfg = ScheduleConfig(enabled=True, days_of_week=["mon", "tue", "wed", "thu", "fri"],
                         start_time="09:00", end_time="21:00")
    assert schedule.in_active_window(cfg, SGT, _sgt(2026, 9, 28, 10)) is True   # Mon 10:00
    assert schedule.in_active_window(cfg, SGT, _sgt(2026, 9, 28, 21, 30)) is False
    assert schedule.in_active_window(cfg, SGT, _sgt(2026, 9, 27, 10)) is False  # Sunday


def test_overnight_window_belongs_to_the_day_it_started():
    cfg = ScheduleConfig(enabled=True, days_of_week=["fri"], start_time="22:00", end_time="02:00")
    assert schedule.in_active_window(cfg, SGT, _sgt(2026, 10, 2, 23)) is True   # Fri 23:00
    assert schedule.in_active_window(cfg, SGT, _sgt(2026, 10, 3, 1)) is True    # Sat 01:00
    assert schedule.in_active_window(cfg, SGT, _sgt(2026, 10, 4, 1)) is False   # Sun 01:00


def test_local_day_start_in_utc():
    now = _sgt(2026, 9, 28, 7, 30)  # 23:30 UTC on the 27th
    assert schedule.local_day(SGT, now) == date(2026, 9, 28)
    assert schedule.day_start_utc(SGT, now) == datetime(2026, 9, 27, 16, 0, tzinfo=timezone.utc)


def test_roll_day_resets_counters_only_on_a_new_day():
    bot_state.increment_found()
    assert bot_state.roll_day(date(2026, 9, 28), applied_today=2) is True
    assert bot_state.applied_today == 2 and bot_state.jobs_found_today == 0
    bot_state.increment_found()
    assert bot_state.roll_day(date(2026, 9, 28), applied_today=0) is False
    assert bot_state.jobs_found_today == 1 and bot_state.applied_today == 2


# ---------------------------------------------------------------------------
# Applier submit safety (apply/base.py)
# ---------------------------------------------------------------------------

class _Applier(BaseApplier):
    def __init__(self, page, outcome, dry_run=False):
        super().__init__(page, dry_run=dry_run)
        self.outcome, self.calls = outcome, 0

    def _do_apply(self, job, resume_pdf_path, cover_letter_text, profile):
        self.calls += 1
        button = MagicMock()
        stopped = self._final_submit(button)
        if stopped:
            return stopped
        if self.outcome == "raise":
            raise RuntimeError("page crashed after submit")
        return self._after_submit("Test", confirmed=False)


@patch("autoapply.apply.base.time.sleep")
def test_dry_run_never_clicks_submit(_sleep):
    applier = _Applier(MagicMock(), "unconfirmed", dry_run=True)
    result = applier.apply(MagicMock(), None, "", MagicMock())
    assert result.dry_run is True and result.success is False and applier.calls == 1


@patch("autoapply.apply.base.time.sleep")
def test_unconfirmed_submit_is_not_retried(_sleep):
    """Before: 'no confirmation' was a plain failure, and apply() retried it —
    up to three submissions of one application."""
    applier = _Applier(MagicMock(), "unconfirmed")
    result = applier.apply(MagicMock(), None, "", MagicMock())
    assert result.submit_clicked is True and applier.calls == 1


@patch("autoapply.apply.base.time.sleep")
def test_crash_after_submit_is_not_retried(_sleep):
    applier = _Applier(MagicMock(), "raise")
    result = applier.apply(MagicMock(), None, "", MagicMock())
    assert result.submit_clicked is True and applier.calls == 1
    assert "may have been submitted" in result.error_message


# ---------------------------------------------------------------------------
# Screening answers: never guessed — asked for, saved, reused (2026-09-28)
# ---------------------------------------------------------------------------

async def _seed_config():
    from autoapply.config import AppConfig, SearchCriteria, UserProfile
    await aa_db.save_config(AppConfig(
        profile=UserProfile(first_name="S", last_name="R", email="s@x.com", phone="91234567",
                            city="Singapore", state="", bio="b"),
        search_criteria=SearchCriteria(job_titles=["AI Engineer"], locations=["Singapore"]),
    ))


SPONSOR_Q = "Will you now or in the future require sponsorship for employment visa status?"
PYTHON_Q = "How many years of work experience do you have with Python (Programming Language)?"


@pytest.fixture
def prompts(monkeypatch):
    """Captures what autoapply.screening sends to the owner (worker thread)."""
    from autoapply import telegram as todo_telegram
    calls = []

    async def fake_send(chat_id, text, reply_markup=None, parse_mode=None):
        calls.append({"text": text, "kb": reply_markup})
        return {"ok": True, "result": {"message_id": 1000 + len(calls)}}

    monkeypatch.setattr(todo_telegram, "send_message", fake_send)
    return calls


async def _needs_answers(loop_env, monkeypatch, questions):
    await _seed_config()
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(
        success=False, needs_answers=questions))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)
    return app_id


async def test_missing_answers_are_asked_one_message_per_question(loop_env, monkeypatch, prompts):
    app_id = await _needs_answers(loop_env, monkeypatch, [
        {"text": SPONSOR_Q, "kind": "choice", "options": ["Yes", "No"]},
        {"text": PYTHON_Q, "kind": "number", "options": []},
    ])
    assert (await aa_db.get_application(app_id)).status == "needs_answers"
    header, choice, number = prompts
    assert f"#{app_id}" in header["text"] and "Nothing was submitted" in header["text"]
    # choice question: the form's real options as buttons
    labels = [b["text"] for row in choice["kb"]["inline_keyboard"] for b in row]
    assert labels == ["Yes", "No"] and choice["kb"]["inline_keyboard"][0][0]["callback_data"].startswith("aa_q:")
    # number question: a force-reply prompt
    assert number["kb"]["force_reply"] is True and "number" in number["text"]


async def test_tapping_an_option_saves_it_and_requeues_when_complete(loop_env, monkeypatch, prompts):
    app_id = await _needs_answers(loop_env, monkeypatch, [
        {"text": SPONSOR_Q, "kind": "choice", "options": ["Yes", "No"]},
        {"text": PYTHON_Q, "kind": "number", "options": []},
    ])
    tap_no = prompts[1]["kb"]["inline_keyboard"][0][1]["callback_data"]
    await autoapply_bridge.handle_callback(OWNER_ID, tap_no)
    assert (await aa_db.get_screening_answers())[schedule_key(SPONSOR_Q)] == "No"
    assert (await aa_db.get_application(app_id)).status == "needs_answers"  # Python still open

    handled = await autoapply_bridge.handle_reply(OWNER_ID, OWNER_ID, 1003, "4")  # reply to the Python prompt
    assert handled is True
    assert (await aa_db.get_application(app_id)).status == "approved"
    assert "re-queued" in prompts[-1]["text"]


async def test_reply_validation_and_non_question_replies(loop_env, monkeypatch, prompts):
    await _needs_answers(loop_env, monkeypatch, [{"text": PYTHON_Q, "kind": "number", "options": []}])
    assert await autoapply_bridge.handle_reply(OWNER_ID, OWNER_ID, 1002, "about four") is True
    assert "needs a number" in prompts[-1]["text"]
    # a reply to some other message is NOT ours — the to-do bot must get it
    assert await autoapply_bridge.handle_reply(OWNER_ID, OWNER_ID, 5555, "buy milk") is False
    # and a non-owner's reply is never ours
    assert await autoapply_bridge.handle_reply(222, 222, 1002, "4") is False


async def test_an_answered_question_is_reused_across_applications():
    from autoapply.screening import find_answer
    await aa_db.save_screening_answer(schedule_key(PYTHON_Q), "4", question=PYTHON_Q)
    answers = await aa_db.get_screening_answers()
    assert find_answer(PYTHON_Q + "*", answers) == "4"   # same question on another job's form
    assert find_answer("How many years of work experience do you have with Git?", answers) is None


async def test_a_rejected_saved_answer_is_reasked_and_blocks_requeue(loop_env, monkeypatch, prompts):
    await _seed_config()
    await aa_db.save_screening_answer("sponsorship", "Yes")
    app_id = await _needs_answers(loop_env, monkeypatch, [
        {"text": SPONSOR_Q, "kind": "choice", "options": ["Yes", "No"]}])
    assert "wasn't accepted" in prompts[1]["text"]
    assert await aa_db.requeue_answered_applications() == []   # same answer: not re-queued
    assert (await aa_db.get_screening_answers())["sponsorship"] == "Yes"  # kept for other questions
    await aa_db.save_screening_answer(schedule_key(SPONSOR_Q), "No", question=SPONSOR_Q)
    assert [a.id for a in await aa_db.requeue_answered_applications()] == [app_id]


def test_profile_fields_answer_only_exact_labels():
    from autoapply.screening import find_answer
    profile = SimpleNamespace(city="Singapore", country="Singapore", zip_code="")
    assert find_answer("City*", {}, profile) == "Singapore"
    assert find_answer("Country", {}, profile) == "Singapore"
    assert find_answer("Postal Code*", {}, profile) is None          # not in the profile -> ask
    assert find_answer("Are you willing to relocate to another city?", {}, profile) is None


async def test_answer_command_saves_and_removes(sent):
    await _seed_config()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answer Sponsorship = No")
    assert (await aa_db.get_screening_answers()) == {"sponsorship": "No"}
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answers")
    assert "sponsorship → No" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answer sponsorship=")
    assert (await aa_db.get_screening_answers()) == {}


async def test_answer_keys_cannot_inject_mongo_paths(sent):
    await _seed_config()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answer a.b=1")
    assert (await aa_db.get_screening_answers()) == {}


async def test_answers_given_mid_run_are_used_for_the_next_application(loop_env, monkeypatch):
    await _seed_config()
    await aa_db.set_screening_answer("sponsorship", "No")
    await _app()
    await aa_db.decide_review("tok1", "approve")
    seen = {}

    def fake_apply(scored, resume, cl, config, page, call_async, **k):
        seen.update(config.profile.screening_answers)
        return ApplyResult(success=True, submit_clicked=True)

    monkeypatch.setattr(loop_mod, "_apply_to_job", fake_apply)
    config = _config()
    config.profile = MagicMock(screening_answers={})
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._process_queue, config, MagicMock(), call_async, loop_env.emit)
    assert seen == {"sponsorship": "No"}


async def test_closed_posting_is_recorded_as_closed(loop_env, monkeypatch):
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(
        success=False, closed=True, error_message="Posting closed"))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)
    assert (await aa_db.get_application(app_id)).status == "closed"


async def test_non_linkedin_indeed_appliers_go_to_manual_for_now(loop_env, monkeypatch):
    monkeypatch.setattr(loop_mod, "_resolve_apply_target",
                        lambda page, scored: ("greenhouse", "https://boards.greenhouse.io/a/jobs/1", ""))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._handle_found_job, _raw(), _config(), MagicMock(), call_async,
                            loop_env.emit, loop_env.tmp)
    [app] = await aa_db.get_all_applications()
    assert app.status == "manual_required" and "limited to linkedin, indeed" in app.error_message
    assert not any(t == "REVIEW" for t, _ in loop_env.events)


def test_linkedin_resume_upload_name_is_distinct_per_company():
    from autoapply.apply.linkedin import _resume_upload_name
    profile = SimpleNamespace(first_name="Jane", last_name="Doe")
    assert _resume_upload_name(profile, "MS Capital Singapore") == \
        "Jane_Doe_Resume_MS_Capital_Singapore.pdf"
    assert _resume_upload_name(profile, "R&D / Co.") == "Jane_Doe_Resume_R_D_Co.pdf"


async def test_run_cap_stops_tailoring_after_n_jobs(loop_env):
    """Trial runs (2026-10-02, "run the actual flow for 5 posts"): the pending
    cap alone isn't a limit once the owner starts approving."""
    config = _config()
    config.bot.max_reviews_per_run = 2
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    def distinct(i):  # different companies: the same role twice is now a duplicate
        raw = _raw(f"linkedin-{i}")
        raw.company = f"Company {i}"
        return raw

    outcomes = [
        await asyncio.to_thread(loop_mod._handle_found_job, distinct(i), config,
                                MagicMock(), call_async, loop_env.emit, loop_env.tmp)
        for i in range(3)
    ]
    assert outcomes == [loop_mod.QUEUED, loop_mod.QUEUED, loop_mod.RUN_CAP_REACHED]
    assert len(await aa_db.get_all_applications()) == 2


@patch("autoapply.apply.base.time.sleep")
def test_confirmation_survives_a_rerender_after_submit(_sleep):
    """LinkedIn re-renders after Submit; the destroyed context used to count
    as "no confirmation" (MS Capital and Hays were sent but reported
    unconfirmed, 2026-10-02)."""
    page = MagicMock()
    page.wait_for_function.side_effect = [RuntimeError("Execution context was destroyed"), None]
    assert _Applier(page, "x")._wait_for_confirmation(("your application was sent",)) is True


@patch("autoapply.apply.base.time.sleep")
def test_confirmation_timeout_is_still_a_no(_sleep):
    page = MagicMock()
    page.wait_for_function.side_effect = TimeoutError("not found")
    assert _Applier(page, "x")._wait_for_confirmation(("your application was sent",)) is False
    assert page.wait_for_function.call_count == 1


# ---------------------------------------------------------------------------
# Run settings from Telegram (2026-10-02): start N, config, set
# ---------------------------------------------------------------------------

def test_start_arguments():
    from autoapply.telegram_bridge import _parse_start
    assert _parse_start("5") == ({"max_reviews_per_run": 5}, None)
    assert _parse_start("3 linkedin") == ({"max_reviews_per_run": 3, "enabled_platforms": ["linkedin"]}, None)
    assert _parse_start("")[0] == {}
    assert _parse_start("lots")[1] and _parse_start("500")[1]


async def test_start_passes_run_overrides_to_the_runner(sent):
    from autoapply import control
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "start 5 linkedin")
    ctl = await control.get_control()
    assert ctl["overrides"] == {"max_reviews_per_run": 5, "enabled_platforms": ["linkedin"]}
    assert "up to 5 job(s)" in sent[-1]["text"]


def test_run_overrides_change_only_allowed_keys():
    config = _config()
    loop_mod._apply_overrides(config, {"max_reviews_per_run": 5, "enabled_platforms": ["linkedin"],
                                       "max_applications_per_day": 999})
    assert config.bot.max_reviews_per_run == 5 and config.bot.enabled_platforms == ["linkedin"]
    assert config.bot.max_applications_per_day == 3  # not overridable per run


async def test_set_changes_are_saved_and_validated(sent):
    await _seed_config()
    for cmd in ("set titles AI Engineer, Machine Learning Engineer", "set per_day 5",
                "set headless off", "set schedule 09:00-21:00", "set blacklist add Acme Corp"):
        await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, cmd)
        assert sent[-1]["text"].startswith("✅"), (cmd, sent[-1]["text"])
    c = await aa_db.load_config()
    assert c.search_criteria.job_titles == ["AI Engineer", "Machine Learning Engineer"]
    assert c.bot.max_applications_per_day == 5 and c.bot.headless is False
    assert c.bot.schedule.enabled and c.bot.schedule.start_time == "09:00"
    assert "Acme Corp" in c.company_blacklist
    for bad in ("set per_day 500", "set platforms greenhouse", "set headless maybe", "set schedule 9am"):
        await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, bad)
        assert sent[-1]["text"].startswith("⚠️"), bad
    assert (await aa_db.load_config()).bot.max_applications_per_day == 5


async def test_set_posted_within_for_linkedin(sent):
    await _seed_config()
    for cmd, expected in (("set posted week", "week"), ("set posted 24h", "day"),
                          ("set posted 1m", "month"), ("set posted off", "any")):
        await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, cmd)
        assert sent[-1]["text"].startswith("✅"), (cmd, sent[-1]["text"])
        assert (await aa_db.load_config()).search_criteria.posted_within == expected
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set posted yesterday")
    assert sent[-1]["text"].startswith("⚠️") and "day | week | month | any" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set posted week")
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "config")
    assert "LinkedIn posted within: last week" in sent[-1]["text"]


async def test_config_command_shows_settings(sent):
    await _seed_config()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "config")
    assert "AutoApply settings" in sent[-1]["text"] and "Per day" in sent[-1]["text"]


async def test_set_and_config_are_owner_only(sent):
    await _seed_config()
    before = (await aa_db.load_config()).bot.max_applications_per_day
    await autoapply_bridge.handle_command(222, 222, "set per_day 42")
    assert sent[-1]["text"] == "Unknown command. Try /help."
    assert (await aa_db.load_config()).bot.max_applications_per_day == before


# ---------------------------------------------------------------------------
# Resilience + search coverage (2026-10-02)
# ---------------------------------------------------------------------------

class _Searcher:
    def __init__(self, jobs):
        self.jobs = jobs

    def search(self, criteria, page=None, is_seen=None):
        yield from self.jobs


async def test_one_bad_job_no_longer_aborts_the_platform(loop_env, monkeypatch):
    handled = []

    def handle(raw_job, *a, **k):
        if raw_job.external_id == "linkedin-bad":
            raise RuntimeError("page.goto timeout")
        handled.append(raw_job.external_id)
        return loop_mod.QUEUED

    monkeypatch.setattr(loop_mod, "_handle_found_job", handle)
    monkeypatch.setattr(loop_mod, "_process_queue", lambda *a, **k: 0)
    config = _config()
    config.bot.max_reviews_per_run = None
    config.search_criteria = MagicMock()
    page = MagicMock()
    page.is_closed.return_value = False
    skip = set()
    def not_paused(coro):  # stands in for call_async: every Mongo call answers "no"
        coro.close()
        return False

    await asyncio.to_thread(loop_mod._run_cycle, config,
                            [_Searcher([_raw("linkedin-bad"), _raw("linkedin-ok")])],
                            _FakeBrowser(), page, not_paused, loop_env.emit, loop_env.tmp,
                            lambda e: False, skip)
    assert handled == ["linkedin-ok"] and skip == {"linkedin-bad"}


def test_dead_browser_is_relaunched():
    browser, dead, fresh = MagicMock(), MagicMock(), MagicMock()
    dead.is_closed.return_value = True
    browser.get_page.return_value = fresh
    assert loop_mod._healthy_page(browser, dead) is fresh
    browser.close.assert_called_once()
    alive = MagicMock()
    alive.is_closed.return_value = False
    assert loop_mod._healthy_page(browser, alive) is alive


@patch("autoapply.search.linkedin.time.sleep")
def test_seen_jobs_cost_no_request_and_dont_count(_sleep):
    from autoapply.search.linkedin import LinkedInSearcher
    searcher = LinkedInSearcher()
    drafts = [{"job_id": str(i), "href": f"https://www.linkedin.com/jobs/view/{i}/", "title": "AI Engineer",
               "company": "Acme", "location": "Singapore", "salary": None} for i in range(10)]
    page = MagicMock(url="https://www.linkedin.com/jobs-guest/x")
    page.title.return_value = "Jobs"
    page.inner_text.return_value = "jobs"
    page.query_selector.return_value = None
    monkey = patch.object(LinkedInSearcher, "_collect_page_drafts", side_effect=[drafts, []])
    hydrate = patch.object(LinkedInSearcher, "_hydrate_job", side_effect=lambda p, d: _raw(f"linkedin-{d['job_id']}"))
    criteria = SimpleNamespace(job_titles=["AI Engineer"], locations=["Singapore"])
    with monkey, hydrate as h:
        jobs = list(searcher.search(criteria, page=page, is_seen=lambda e: e != "linkedin-7"))
    assert [j.external_id for j in jobs] == ["linkedin-7"]
    assert h.call_count == 1  # the 9 seen jobs were never fetched


def test_combos_rotate_and_remote_uses_the_remote_filter():
    from autoapply.search.linkedin import LinkedInSearcher, search_location
    assert search_location("Remote", ["Singapore", "Remote"]) == ("Singapore", True)
    assert search_location("Singapore", ["Singapore", "Remote"]) == ("Singapore", False)
    searcher = LinkedInSearcher()
    order = []
    searcher._search_combo = lambda page, t, l, c, is_seen=None, remaining=10: order.append((t, l)) or iter(())
    criteria = SimpleNamespace(job_titles=["A", "B"], locations=["X"])
    with patch("autoapply.search.linkedin.time.sleep"):
        list(searcher.search(criteria, page=MagicMock()))
        list(searcher.search(criteria, page=MagicMock()))
    assert order == [("A", "X"), ("B", "X"), ("B", "X"), ("A", "X")]


# ---------------------------------------------------------------------------
# Cloud run (2026-10-02): one loop across machines, LinkedIn session, files
# ---------------------------------------------------------------------------

async def test_only_one_loop_can_hold_the_lock():
    assert await aa_db.acquire_loop_lock("render:1") is None
    assert await aa_db.acquire_loop_lock("render:1") is None          # renewal
    holder = await aa_db.acquire_loop_lock("mac:2")
    assert holder["owner"] == "render:1"
    await aa_db.release_loop_lock("render:1")
    assert await aa_db.acquire_loop_lock("mac:2") is None


async def test_an_expired_lock_can_be_taken_over():
    from datetime import datetime, timedelta, timezone
    await aa_db.acquire_loop_lock("crashed:1")
    await aa_db._col("locks").update_one({"_id": aa_db.LOOP_LOCK_ID},
                                         {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    assert await aa_db.acquire_loop_lock("render:2") is None


async def test_linkedin_applies_wait_while_the_session_is_expired(loop_env, monkeypatch):
    li = await _app(token="li", external_id="linkedin-1")
    ind = await _app(token="in", external_id="indeed-1", target_platform="indeed")
    await aa_db._col("applications").update_one({"_id": ind}, {"$set": {"target_platform": "indeed"}})
    for t in ("li", "in"):
        await aa_db.decide_review(t, "approve")
    bot_state.linkedin_session_ok = False
    assert await aa_db.count_appliable(exclude_targets=["linkedin"]) == 1
    applied = []
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda scored, *a, **k: applied.append(k["platform"])
                        or ApplyResult(success=True, submit_clicked=True))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    config = _config()
    config.bot.headless = False      # a visible-window run, so Indeed can apply
    await asyncio.to_thread(loop_mod._process_queue, config, MagicMock(), call_async, loop_env.emit)
    assert applied == ["indeed"]
    assert (await aa_db.get_application(li)).status == "approved"   # still queued, not failed


async def test_headless_linkedin_login_wall_sends_the_session_message(loop_env, monkeypatch):
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(
        success=False, login_required=True, login_domain="www.linkedin.com"))
    gate = MagicMock()
    monkeypatch.setattr(bot_state, "begin_login_gate", gate)
    config = _config()
    config.bot.headless = True
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._process_queue, config, MagicMock(), call_async, loop_env.emit)
    gate.assert_not_called()                               # no 15-minute wait for a window
    assert bot_state.linkedin_session_ok is False
    assert any("scripts/login.py linkedin" in (k.get("message") or "") for t, k in loop_env.events)
    app = await aa_db.get_application(app_id)
    assert app.status == "login_required" and f"retry {app_id}" in app.error_message


def test_linkedin_session_check():
    events = []
    emit = lambda t, **k: events.append(k.get("message"))
    page = MagicMock()
    bot_state.start()
    page.url = "https://www.linkedin.com/login?session_redirect=feed"
    assert loop_mod._check_linkedin_session(page, emit) is False
    assert "session expired" in events[-1]
    page.url = "https://www.linkedin.com/feed/"
    assert loop_mod._check_linkedin_session(page, emit) is True
    assert "valid again" in events[-1]


def test_base_resume_falls_back_to_the_restored_copy(tmp_path):
    (tmp_path / "base_resume.pdf").write_bytes(b"%PDF")
    config = SimpleNamespace(profile=SimpleNamespace(fallback_resume_path="/Users/someone/Mac/only.pdf"))
    assert loop_mod._base_resume(config, tmp_path) == tmp_path / "base_resume.pdf"


async def test_tailored_resume_is_restored_from_mongo_when_the_file_is_gone(monkeypatch, tmp_path):
    async def fake_load(app_id):
        return b"%PDF-tailored"
    monkeypatch.setattr(loop_mod.session_store, "load_tailored_resume", fake_load)
    monkeypatch.setattr(loop_mod, "LOCAL_DATA_DIR", tmp_path)
    app = SimpleNamespace(id=7, resume_path="/gone/7.pdf")
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    path = await asyncio.to_thread(loop_mod._resume_for, app, call_async)
    assert path.read_bytes() == b"%PDF-tailored"


def test_saved_session_only_fills_a_missing_one(tmp_path):
    from autoapply.browser import BrowserManager
    li = {"name": "li_at", "value": "x", "domain": ".www.linkedin.com", "path": "/"}
    other = {"name": "foo", "value": "y", "domain": ".example.com", "path": "/"}
    bm = BrowserManager(SimpleNamespace(bot=SimpleNamespace(apply_mode="review", headless=True)),
                        profile_dir=tmp_path, seed_cookies=[li, other])
    bm._context = MagicMock()
    bm._context.cookies.return_value = []                      # fresh profile
    bm._seed_session()
    bm._context.add_cookies.assert_called_once_with([li])
    bm._context.reset_mock()
    bm._context.cookies.return_value = [{"name": "li_at", "value": "live", "domain": ".www.linkedin.com"}]
    bm._seed_session()
    bm._context.add_cookies.assert_not_called()                # a local session is never overwritten



# ---------------------------------------------------------------------------
# Cross-platform duplicates (autoapply/dedup.py)
# ---------------------------------------------------------------------------

async def test_same_role_found_again_is_recorded_as_duplicate(loop_env):
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    first = _raw("linkedin-1")
    await asyncio.to_thread(loop_mod._handle_found_job, first, _config(), MagicMock(), call_async,
                            loop_env.emit, loop_env.tmp)
    again = _raw("indeed-abc")
    again.platform, again.company = "indeed", "MS Capital Singapore Pte. Ltd."
    outcome = await asyncio.to_thread(loop_mod._handle_found_job, again, _config(), MagicMock(),
                                      call_async, loop_env.emit, loop_env.tmp)
    assert outcome is None
    statuses = {a.external_id: a.status for a in await aa_db.get_all_applications()}
    assert statuses == {"linkedin-1": "pending_review", "indeed-abc": "duplicate"}


async def test_similar_role_is_reviewed_with_a_warning(loop_env):
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    li = _raw("linkedin-1")
    li.company, li.title = "Unison Group", "AI Engineer (Generative AI / AI-ML / Microsoft Copilot)"
    await asyncio.to_thread(loop_mod._handle_found_job, li, _config(), MagicMock(), call_async,
                            loop_env.emit, loop_env.tmp)
    ind = _raw("indeed-2")
    ind.platform, ind.company, ind.title = "indeed", "Unison Group", "AI Engineer (GenAI)"
    await asyncio.to_thread(loop_mod._handle_found_job, ind, _config(), MagicMock(), call_async,
                            loop_env.emit, loop_env.tmp)
    reviews = [k for t, k in loop_env.events if t == "REVIEW"]
    assert len(reviews) == 2 and reviews[0]["similar_to"] is None
    assert "Microsoft Copilot" in reviews[1]["similar_to"]


def test_title_similarity_rules():
    from autoapply.dedup import normalize_company, title_similarity
    assert normalize_company("Unison Group Pte. Ltd.") == normalize_company("unison group")
    assert title_similarity("Senior AI Engineer", "Sr. AI Engineer") == 1.0
    assert title_similarity("AI Engineer Intern", "AI Engineer") < 0.8      # never auto-skipped
    assert title_similarity("Data Engineer", "AI Engineer (GenAI)") < 0.4


async def test_indeed_approvals_wait_in_a_headless_browser_then_apply_in_the_window(loop_env, monkeypatch):
    """Indeed blocks headless browsers on the application form too (verified
    2026-10-02): a headless page leaves Indeed approvals queued, and the
    cycle then applies them in the Indeed window."""
    monkeypatch.setattr(bot_state, "indeed_backoff_until", 0.0)
    ind = await _app(token="in", external_id="indeed-1", target_platform="indeed")
    await aa_db._col("applications").update_one({"_id": ind}, {"$set": {"target_platform": "indeed"}})
    await aa_db.decide_review("in", "approve")
    applied = []
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda scored, *a, **k: applied.append(k["platform"])
                        or ApplyResult(success=True, submit_clicked=True))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    config = _config()
    config.bot.headless = True
    await asyncio.to_thread(loop_mod._process_queue, config, MagicMock(), call_async, loop_env.emit, True)
    assert applied == [] and (await aa_db.get_application(ind)).status == "approved"

    browser = _FakeBrowser(headless=True)
    await asyncio.to_thread(loop_mod._apply_waiting_indeed, config, browser, None, call_async, loop_env.emit)
    assert applied == ["indeed"] and browser.launches == ["window"]


async def test_a_cycle_searches_linkedin_headless_and_indeed_in_a_window(loop_env, monkeypatch):
    monkeypatch.setattr(bot_state, "indeed_backoff_until", 0.0)
    monkeypatch.setattr(loop_mod, "_handle_found_job", lambda *a, **k: None)
    config = _config()
    config.bot.headless = True
    config.bot.max_reviews_per_run = None
    config.search_criteria = SimpleNamespace()
    browser = _FakeBrowser(headless=True)
    modes = {}

    class Searcher:
        def __init__(self, platform):
            self.platform, self.challenged = platform, False

        def search(self, criteria, page=None, is_seen=None):
            modes[self.platform] = "headless" if browser.headless else "window"
            return iter(())

    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._run_cycle, config, [Searcher("linkedin"), Searcher("indeed")],
                            browser, None, call_async, loop_env.emit, loop_env.tmp, lambda _id: False, set())
    assert modes == {"linkedin": "headless", "indeed": "window"}


class _ChallengedIndeed:
    """An Indeed searcher whose results page is a "Verify you are human" check."""
    platform = "indeed"

    def __init__(self):
        self.challenged, self.calls = False, 0

    def search(self, criteria, page=None, is_seen=None):
        self.calls += 1
        self.challenged = True
        return iter(())


async def test_indeed_challenge_backs_off_searches_and_applications(loop_env, monkeypatch):
    """Live 2026-10-02: after a challenge, every 30-min cycle hitting Indeed
    again is what escalates the flag on the IP. One notice, then hands off."""
    monkeypatch.setattr(bot_state, "indeed_backoff_until", 0.0)
    config = _config()
    config.bot.headless = False
    config.bot.max_reviews_per_run = None
    config.search_criteria = SimpleNamespace()
    searcher = _ChallengedIndeed()
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    for _ in range(2):
        await asyncio.to_thread(loop_mod._run_cycle, config, [searcher], _FakeBrowser(), None,
                                call_async, loop_env.emit, loop_env.tmp, lambda _id: False, set())
    assert searcher.calls == 1                                   # the second cycle left Indeed alone
    notices = [k["message"] for t, k in loop_env.events if t == "NOTICE_ONCE"]
    assert len(notices) == 1 and "Verify you are human" in notices[0]
    assert "indeed" in loop_mod._unappliable_targets(config, headless=False)  # even in a window


@pytest.mark.parametrize("target,expected", [("indeed", ["window"]), ("linkedin", ["headless"]), (None, [])])
async def test_idle_opens_the_right_browser_for_what_was_approved(loop_env, monkeypatch, target, expected):
    monkeypatch.setattr(bot_state, "indeed_backoff_until", 0.0)
    monkeypatch.setattr(bot_state, "linkedin_session_ok", None)
    if target:
        app_id = await _app(token="t", external_id=f"{target}-1", target_platform=target)
        await aa_db._col("applications").update_one({"_id": app_id}, {"$set": {"target_platform": target}})
        await aa_db.decide_review("t", "approve")
    monkeypatch.setattr(loop_mod, "IDLE_SLICE_SECONDS", 0.01)
    monkeypatch.setattr(loop_mod, "_process_queue", lambda *a, **k: bot_state.stop())
    config = _config()
    config.bot.headless = True
    config.bot.search_interval_seconds = 0.3
    browser = _FakeBrowser(headless=True)
    bot_state.start()
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._idle_until_next_cycle, config, browser, call_async, loop_env.emit)
    assert browser.launches == expected


async def test_unconfirmed_linkedin_applications_are_reverified_read_only(loop_env, monkeypatch):
    """Live: #38, #41 and #59 were really submitted but left "unconfirmed" by
    a slow job page. The next cycle re-checks the page; never resubmits."""
    from datetime import timedelta
    from autoapply.apply.linkedin import LinkedInApplier
    ids = {}
    for name in ("sent", "unclear", "old"):
        app_id = await _app(token=name, external_id=f"linkedin-{name}")
        ids[name] = app_id
        await aa_db._col("applications").update_one({"_id": app_id}, {"$set": {
            "status": "unconfirmed", "apply_url": f"https://www.linkedin.com/jobs/view/{name}/"}})
    await aa_db._col("applications").update_one(
        {"_id": ids["old"]}, {"$set": {"updated_at": aa_db._now() - timedelta(days=30)}})
    checked = []

    def fake_confirm(self, url, attempts=2):
        checked.append(url)
        return "sent" in url
    monkeypatch.setattr(LinkedInApplier, "confirm_on_job_page", fake_confirm)
    monkeypatch.setattr(bot_state, "_stop_flag", False, raising=False)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._reverify_unconfirmed, MagicMock(), call_async, loop_env.emit)
    assert n == 1 and not any("old" in u for u in checked)
    assert (await aa_db.get_application(ids["sent"])).status == "applied"
    assert (await aa_db.get_application(ids["unclear"])).status == "unconfirmed"
    assert (await aa_db.get_application(ids["old"])).status == "unconfirmed"
    assert any(t == "APPLIED" and "Confirmed after all" in k["message"] for t, k in loop_env.events)


# ---------------------------------------------------------------------------
# 2026-10-12 live findings: a restart mid-gap, a Mongo write failing right
# after a Submit, a Mongo blip at startup, an LLM outage, and the manual list.
# ---------------------------------------------------------------------------

async def _two_approved():
    first = await _app(token="a", external_id="linkedin-a")
    second = await _app(token="b", external_id="linkedin-b")
    await aa_db.decide_review("a", "approve")
    await asyncio.sleep(0.01)
    await aa_db.decide_review("b", "approve")
    return first, second


async def test_a_stop_during_the_gap_between_applications_leaves_the_next_one_approved(loop_env, monkeypatch):
    """The next application was CLAIMED (`applying`) before the gap, so a
    restart during the gap made recover_interrupted turn a never-attempted
    application into a non-retryable `unconfirmed`."""
    first, second = await _two_approved()
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(success=True))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    during_gap = []

    def killed_mid_gap(seconds):
        during_gap.append(call_async(aa_db.get_application(second)).status)
        bot_state.stop()

    monkeypatch.setattr(loop_mod, "_interruptible_sleep", killed_mid_gap)
    config = _config()
    config.bot.delay_between_applications_seconds = 60

    n = await asyncio.to_thread(loop_mod._process_queue, config, MagicMock(), call_async, loop_env.emit)

    assert n == 1 and (await aa_db.get_application(first)).status == "applied"
    assert during_gap == ["approved"]                       # not claimed until the gap is over
    assert (await aa_db.get_application(second)).status == "approved"
    assert await aa_db.recover_interrupted() == 0           # a restart finds nothing to mark


async def test_a_failed_outcome_write_after_submit_is_retried(loop_env, monkeypatch):
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(success=True))
    monkeypatch.setattr(loop_mod, "FINISH_RETRY_SECONDS", 0)
    real_finish, attempts = aa_db.finish_application, []

    async def flaky_finish(application_id, status, error_message):
        attempts.append(status)
        if len(attempts) == 1:
            raise RuntimeError("No primary available for writes")
        await real_finish(application_id, status, error_message)

    monkeypatch.setattr(aa_db, "finish_application", flaky_finish)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)

    assert n == 1 and attempts == ["applied", "applied"]
    assert (await aa_db.get_application(app_id)).status == "applied"
    assert bot_state.applied_today == 1
    assert [t for t, _ in loop_env.events if t == "APPLIED"]


async def test_an_outcome_write_that_keeps_failing_still_counts_and_notifies(loop_env, monkeypatch):
    """Live: "No primary available for writes" right after a real Submit left
    the doc `applying`, the count at 0 and the owner uninformed."""
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(success=True))
    monkeypatch.setattr(loop_mod, "FINISH_RETRY_SECONDS", 0)

    async def mongo_down(*args):
        raise RuntimeError("No primary available for writes")

    monkeypatch.setattr(aa_db, "finish_application", mongo_down)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)

    assert n == 1
    assert bot_state.applied_today == 1                               # counted in memory first
    assert [t for t, _ in loop_env.events if t == "APPLIED"]          # the owner still hears
    assert (await aa_db.get_application(app_id)).status == "applying"
    # The next cycle's recovery marks it, and it counts toward the limit
    # after a restart too (submitted_at).
    assert await aa_db.recover_interrupted() == 1
    app = await aa_db.get_application(app_id)
    assert app.status == "unconfirmed" and app.submitted_at
    assert await aa_db.count_applied_since(datetime.now(timezone.utc) - timedelta(hours=1)) == 1


async def test_a_failed_daily_count_is_treated_as_limit_reached(loop_env, monkeypatch):
    """Fail closed: when Mongo can't say how many went out today, nothing
    more goes out."""
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    apply = MagicMock()
    monkeypatch.setattr(loop_mod, "_apply_to_job", apply)

    async def mongo_down(since):
        raise RuntimeError("No primary available for writes")

    monkeypatch.setattr(aa_db, "count_applied_since", mongo_down)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)

    assert n == 0 and apply.call_count == 0
    assert (await aa_db.get_application(app_id)).status == "approved"


async def test_the_daily_count_is_reread_before_every_application(loop_env, monkeypatch):
    """Another process (or an earlier run today) submitted meanwhile: the
    in-memory counter alone would have handed out one too many."""
    first, second = await _two_approved()
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(success=True))
    real_count = aa_db.count_applied_since

    async def counts_one_more(since):
        return await real_count(since) + 1

    monkeypatch.setattr(aa_db, "count_applied_since", counts_one_more)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    n = await asyncio.to_thread(loop_mod._process_queue, _config(max_per_day=2), MagicMock(),
                                call_async, loop_env.emit)

    assert n == 1 and (await aa_db.get_application(second)).status == "approved"


async def test_the_loop_lock_is_renewed_while_applying_a_queue(loop_env, monkeypatch):
    """A queue of applications can outlast the 10-minute loop lease."""
    await _two_approved()
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(success=True))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    renewals = []

    n = await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async,
                                loop_env.emit, renew_lock=lambda: renewals.append(1))

    assert n == 2 and len(renewals) >= 2


async def test_a_mongo_blip_at_startup_doesnt_end_the_run(loop_env, monkeypatch, tmp_path):
    """recover_interrupted and the browser launch sat before the retrying
    loop: one failed call in the first seconds ended the run, and the runner
    then marked it stopped."""
    from unittest.mock import AsyncMock
    await _seed_config()
    real_recover, calls = aa_db.recover_interrupted, {"recover": 0, "cycles": 0}

    async def flaky_recover():
        calls["recover"] += 1
        if calls["recover"] == 1:
            raise RuntimeError("No primary available for writes")
        return await real_recover()

    def one_cycle(config, searchers, browser, page, *a, **k):
        calls["cycles"] += 1
        bot_state.stop()
        return page

    monkeypatch.setattr(aa_db, "recover_interrupted", flaky_recover)
    monkeypatch.setattr(loop_mod, "BrowserManager", lambda *a, **k: _FakeBrowser())
    monkeypatch.setattr(loop_mod, "CYCLE_BACKOFF_SECONDS", [0])
    monkeypatch.setattr(loop_mod, "_check_linkedin_session", lambda page, emit: False)
    monkeypatch.setattr(loop_mod, "_run_cycle", one_cycle)
    monkeypatch.setattr(loop_mod.session_store, "restore_profile_files", AsyncMock(return_value=[]))
    monkeypatch.setattr(loop_mod.session_store, "load_session_cookies", AsyncMock(return_value=[]))

    await asyncio.to_thread(loop_mod.run_bot, asyncio.get_running_loop(), tmp_path)

    assert calls == {"recover": 2, "cycles": 1}
    assert (await aa_db.get_heartbeat())["status"] == "stopped"


async def test_an_llm_outage_leaves_the_job_for_the_next_cycle(loop_env, monkeypatch):
    """Live: a Groq 429 queued the job for review with no cover letter."""
    def groq_down(scored, config, profile_dir):
        raise loop_mod.CoverLetterUnavailable("RuntimeError: groq API error (429)")

    monkeypatch.setattr(loop_mod, "_prepare_docs", groq_down)
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())

    outcome = await asyncio.to_thread(loop_mod._handle_found_job, _raw(), _config(), MagicMock(),
                                      call_async, loop_env.emit, loop_env.tmp)

    assert outcome == loop_mod.RETRY_LATER
    assert await aa_db.get_all_applications() == []            # not queued letterless, not recorded
    assert not [t for t, _ in loop_env.events if t == "REVIEW"]
    assert any("429" in k.get("message", "") for t, k in loop_env.events if t == "JOB_ERROR")


async def _manual(external_id="linkedin-9", description="Build LLM agents in Python.", **kw):
    extra = {"description": description} if description is not None else None
    return await aa_db.save_application(
        external_id=external_id, platform="linkedin", job_title="ML <Eng>", company="R&D Co",
        location="Singapore", salary=None, apply_url="https://jobs.apple.com/x?a=1&b=2",
        match_score=70, resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="manual_required", error_message="Apply manually: external application on jobs.apple.com",
        extra=extra, **kw)


async def test_manual_listing_shows_score_and_location_and_done_removes_it(sent):
    from autoapply import dedup
    app_id = await _manual()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "manual")
    text = sent[-1]["text"]
    assert f"#{app_id}" in text and "score 70" in text and "Singapore" in text

    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"done #{app_id}")
    assert "applied by hand" in sent[-1]["text"]
    assert (await aa_db.get_application(app_id)).status == "applied_manually"
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "manual")
    assert "Nothing waiting" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"done {app_id}")
    assert "isn't on the manual list" in sent[-1]["text"]
    # Applied by hand = active: the same role found again is a duplicate.
    assert "applied_manually" in dedup.ACTIVE_STATUSES
    [active] = await aa_db.get_active_at_company("R&D Co", dedup.ACTIVE_STATUSES)
    assert active.id == app_id
    # Not a bot submission: it doesn't use up the daily limit.
    assert await aa_db.count_applied_since(datetime.now(timezone.utc) - timedelta(hours=1)) == 0


async def test_letter_writes_a_cover_letter_for_a_manual_job_on_demand(sent, monkeypatch, tmp_path):
    from unittest.mock import AsyncMock
    from autoapply import ai_engine, session_store
    await _seed_config()
    app_id = await _manual()
    calls = []

    def fake_letter(**kwargs):
        calls.append(kwargs)
        path = kwargs["output_dir"] / "9.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Dear team, I build <agents> & ship them.")
        return path

    monkeypatch.setattr(ai_engine, "generate_cover_letter", fake_letter)
    monkeypatch.setattr(session_store, "restore_profile_files", AsyncMock(return_value=[]))
    monkeypatch.setattr(loop_mod, "LOCAL_DATA_DIR", tmp_path)

    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"letter {app_id}")

    assert calls[0]["job"].raw.description == "Build LLM agents in Python."
    assert calls[0]["experience_dir"] == tmp_path / "profile" / "experiences"
    assert "Writing a cover letter" in sent[-2]["text"]
    assert "Dear team, I build &lt;agents&gt; &amp; ship them." in sent[-1]["text"]
    assert (await aa_db.get_application(app_id)).cover_letter_text.startswith("Dear team")


async def test_letter_needs_a_stored_description_and_a_manual_job(sent, monkeypatch):
    from unittest.mock import AsyncMock
    from autoapply import ai_engine, session_store
    await _seed_config()
    monkeypatch.setattr(session_store, "restore_profile_files", AsyncMock(return_value=[]))
    no_description = await _manual(external_id="linkedin-8", description=None)
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"letter {no_description}")
    assert "no stored job description" in sent[-1]["text"]
    pending = await _app()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"letter {pending}")
    assert "isn't on the manual list" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "letter nope")
    assert "Usage" in sent[-1]["text"]

    rejected = await _manual()
    monkeypatch.setattr(ai_engine, "generate_cover_letter",
                        lambda **kw: (_ for _ in ()).throw(ai_engine.GenerationRejected("rejected after 2 attempts")))
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, f"letter {rejected}")
    assert "No letter" in sent[-1]["text"] and "rejected after 2 attempts" in sent[-1]["text"]


async def test_set_easy_apply_only_for_linkedin(sent):
    await _seed_config()
    assert (await aa_db.load_config()).search_criteria.easy_apply_only is True
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set easy_apply_only off")
    assert sent[-1]["text"].startswith("✅")
    assert (await aa_db.load_config()).search_criteria.easy_apply_only is False
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "config")
    assert "Easy Apply only: off" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set easy_apply_only maybe")
    assert sent[-1]["text"].startswith("⚠️")
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set easy_apply on")
    assert (await aa_db.load_config()).search_criteria.easy_apply_only is True


async def test_set_says_which_settings_a_running_loop_picks_up(sent, monkeypatch):
    from autoapply import control
    await _seed_config()
    await control._col("control").update_one(
        {"_id": control.RUNNER_ID},
        {"$set": {"host": "mac:1", "last_seen": control._now(), "loop_running": True}}, upsert=True)
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set per_day 4")
    assert "within a minute" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "set min_score 60")
    assert "next /autoapply start" in sent[-1]["text"] and "per_day" in sent[-1]["text"]
