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
from autoapply.apply.base import ApplyResult, BaseApplier
from autoapply.config import ScheduleConfig
from autoapply.filter import ScoredJob
from autoapply.search.base import RawJob
from autoapply.state import bot_state
from todo_bot import autoapply_bridge
from todo_bot.config import settings as todo_settings

OWNER_ID = 111


@pytest.fixture(autouse=True)
async def mock_db(monkeypatch):
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_queue_test"]
    monkeypatch.setattr(todo_settings, "owner_user_id", OWNER_ID)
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


async def test_pending_command_lists_waiting_reviews(sent):
    await _app()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "pending")
    assert "1 review(s) waiting" in sent[-1]["text"] and "MS Capital" in sent[-1]["text"]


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


@pytest.fixture
def loop_env(monkeypatch, tmp_path):
    resume = tmp_path / "r.pdf"
    resume.write_bytes(b"%PDF")
    monkeypatch.setattr(loop_mod, "score_job", _passing)
    monkeypatch.setattr(loop_mod, "_resolve_apply_target",
                        lambda page, scored: ("linkedin", scored.raw.apply_url, ""))
    monkeypatch.setattr(loop_mod, "_generate_docs",
                        lambda scored, config, profile_dir: (resume, None, "Dear team", None, False))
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
    assert outcome is None  # returned straight away — nothing waited on the owner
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
    assert bot_state.applied_today == (1 if status == "applied" else 0)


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
        profile=UserProfile(first_name="S", last_name="R", email="s@x.com", phone="82782863",
                            city="Singapore", state="", bio="b"),
        search_criteria=SearchCriteria(job_titles=["AI Engineer"], locations=["Singapore"]),
    ))


async def test_needs_answers_is_recorded_retryable_and_notified(loop_env, monkeypatch):
    await _seed_config()
    app_id = await _app()
    await aa_db.decide_review("tok1", "approve")
    question = "Will you now or in the future require sponsorship for employment visa status?"
    monkeypatch.setattr(loop_mod, "_apply_to_job", lambda *a, **k: ApplyResult(
        success=False, needs_answers=[question]))
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(loop_mod._process_queue, _config(), MagicMock(), call_async, loop_env.emit)

    assert (await aa_db.get_application(app_id)).status == "needs_answers"
    event = [k for t, k in loop_env.events if t == "NEEDS_ANSWERS"][0]
    assert event["questions"] == [question] and event["application_id"] == app_id
    assert (await aa_db.requeue_application(app_id)).status == "approved"


async def test_answer_command_saves_and_removes(sent):
    await _seed_config()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answer Sponsorship = No")
    assert (await aa_db.load_config()).profile.screening_answers == {"sponsorship": "No"}
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answers")
    assert "sponsorship → No" in sent[-1]["text"]
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answer sponsorship=")
    assert (await aa_db.load_config()).profile.screening_answers == {}


async def test_answer_keys_cannot_inject_mongo_paths(sent):
    await _seed_config()
    await autoapply_bridge.handle_command(OWNER_ID, OWNER_ID, "answer a.b=1")
    assert (await aa_db.load_config()).profile.screening_answers == {}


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


def test_linkedin_resume_upload_name_is_distinct_per_company():
    from autoapply.apply.linkedin import _resume_upload_name
    profile = SimpleNamespace(first_name="Suryaansh", last_name="Rathinam")
    assert _resume_upload_name(profile, "MS Capital Singapore") == \
        "Suryaansh_Rathinam_Resume_MS_Capital_Singapore.pdf"
    assert _resume_upload_name(profile, "R&D / Co.") == "Suryaansh_Rathinam_Resume_R_D_Co.pdf"
