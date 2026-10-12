"""Tests for LinkedIn apply-target resolution and routing (2026-09-26).

Every LinkedIn result's apply_url is a linkedin.com page, so everything
dispatched to the Easy Apply applier — even postings that hand off to
Greenhouse/Lever/Ashby, making those appliers unreachable once Indeed was
disabled. And for a posting the bot can't submit at all (the first real job
found was "Apply on company website" → careers-page.com), the review prompt
offered an Approve button that could only ever fail.

The page markup used here mirrors what was observed on live LinkedIn that day.
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import bot_loop as loop_mod
from autoapply import db as aa_db
from autoapply.apply.linkedin import (
    EASY_APPLY_SELECTOR,
    EXTERNAL_APPLY_SELECTOR,
    _unwrap_safety_redirect,
    resolve_apply_target,
)
from autoapply.filter import ScoredJob
from autoapply.search.base import RawJob

JOB_URL = "https://www.linkedin.com/jobs/view/4458378051/"
# Verbatim shape of the live "Apply on company website" href (dots encoded as %2E).
SAFETY_HREF = ("https://www.linkedin.com/safety/go/?url=https%3A%2F%2Fwww%2Ecareers-page"
               "%2Ecom%2Funravel-carbon%2Fjob%2FABC123&urlhash=Xy1z&isSdui=true")


def _linkedin_page(*, easy_apply=False, external_href=None, url=JOB_URL):
    page = MagicMock()
    page.url = url
    easy_btn = MagicMock() if easy_apply else None
    ext_link = None
    if external_href is not None:
        ext_link = MagicMock()
        ext_link.get_attribute.return_value = external_href

    def qs(selector):
        if selector == EASY_APPLY_SELECTOR:
            return easy_btn
        if selector == EXTERNAL_APPLY_SELECTOR:
            return ext_link
        return None

    page.query_selector.side_effect = qs
    if not easy_apply and external_href is None:
        page.wait_for_selector.side_effect = TimeoutError("nothing found")
    return page


# ---------------------------------------------------------------------------
# apply/linkedin.py: resolve_apply_target / _unwrap_safety_redirect
# ---------------------------------------------------------------------------

def test_unwrap_safety_redirect_decodes_the_real_target():
    assert _unwrap_safety_redirect(SAFETY_HREF) == \
        "https://www.careers-page.com/unravel-carbon/job/ABC123"


def test_unwrap_leaves_plain_links_alone():
    url = "https://boards.greenhouse.io/acme/jobs/1"
    assert _unwrap_safety_redirect(url) == url


def test_easy_apply_posting():
    assert resolve_apply_target(_linkedin_page(easy_apply=True), JOB_URL) == ("easy_apply", JOB_URL)


def test_external_posting_returns_the_unwrapped_destination():
    kind, url = resolve_apply_target(_linkedin_page(external_href=SAFETY_HREF), JOB_URL)
    assert kind == "external"
    assert url == "https://www.careers-page.com/unravel-carbon/job/ABC123"


def test_external_button_without_a_link_is_unresolved():
    assert resolve_apply_target(_linkedin_page(external_href=""), JOB_URL)[0] == "external_unresolved"


def test_login_wall_is_reported_not_misread_as_no_apply_button():
    page = _linkedin_page(url="https://www.linkedin.com/authwall?trk=x")
    assert resolve_apply_target(page, JOB_URL) == ("login_required", JOB_URL)


def test_no_apply_control_is_unknown():
    assert resolve_apply_target(_linkedin_page(), JOB_URL) == ("unknown", JOB_URL)


# ---------------------------------------------------------------------------
# bot_loop: _resolve_apply_target routing + _record_manual
# ---------------------------------------------------------------------------

def _scored(platform="linkedin", url=JOB_URL):
    raw = RawJob(title="ML Engineer", company="Unravel Carbon", location="Singapore",
                 salary=None, description="d", apply_url=url, platform=platform,
                 external_id=f"{platform}-4458378051", posted_at=None)
    return ScoredJob(id="u", raw=raw, score=75, pass_filter=True, skip_reason=None)


@pytest.mark.parametrize("target,expected_platform", [
    ("https://boards.greenhouse.io/acme/jobs/1", "greenhouse"),
    ("https://job-boards.greenhouse.io/acme/jobs/1", "greenhouse"),
    ("https://jobs.lever.co/acme/123", "lever"),
    ("https://jobs.ashbyhq.com/acme/abc", "ashby"),
])
@patch("autoapply.bot_loop.time.sleep")
def test_linkedin_external_handoff_routes_to_the_real_ats(_sleep, target, expected_platform):
    page = _linkedin_page(external_href=f"https://www.linkedin.com/safety/go/?url={target}")
    platform, url, reason = loop_mod._resolve_apply_target(page, _scored())
    assert (platform, url, reason) == (expected_platform, target, "")
    assert platform in loop_mod.APPLIERS


@patch("autoapply.bot_loop.time.sleep")
def test_unsupported_external_site_is_manual_with_its_domain(_sleep):
    platform, url, reason = loop_mod._resolve_apply_target(
        _linkedin_page(external_href=SAFETY_HREF), _scored(),
    )
    assert platform not in loop_mod.APPLIERS
    assert url == "https://www.careers-page.com/unravel-carbon/job/ABC123"
    assert "www.careers-page.com" in reason


@patch("autoapply.bot_loop.time.sleep")
def test_workday_handoff_routes_to_the_workday_applier(_sleep):
    page = _linkedin_page(external_href="https://acme.wd1.myworkdayjobs.com/en-US/careers/job/1")
    platform, _, reason = loop_mod._resolve_apply_target(page, _scored())
    assert platform == "workday" and platform in loop_mod.APPLIERS and reason == ""


@patch("autoapply.bot_loop.time.sleep")
def test_smartrecruiters_handoff_is_manual_and_says_why(_sleep):
    page = _linkedin_page(external_href="https://jobs.smartrecruiters.com/Grab/744000150614295-x")
    platform, _, reason = loop_mod._resolve_apply_target(page, _scored())
    assert platform == "smartrecruiters" and platform not in loop_mod.APPLIERS
    assert "bot-protected" in reason


@patch("autoapply.bot_loop.time.sleep")
def test_easy_apply_routes_to_linkedin(_sleep):
    platform, url, reason = loop_mod._resolve_apply_target(_linkedin_page(easy_apply=True), _scored())
    assert (platform, url, reason) == ("linkedin", JOB_URL, "")


# ---------------------------------------------------------------------------
# Indeed: apply_url is the detail pane's apply link (autoapply/search/indeed.py)
# ---------------------------------------------------------------------------

SMARTAPPLY = ("https://smartapply.indeed.com/beta/indeedapply/applybyapplyablejobid"
              "?indeedApplyableJobId=f470a7c5-bnJ0cHJvZDE&iaUid=1k3f0dkuaht6h80")
# Verbatim shape of the live logged-out "Apply on company site" href.
INDEED_SIGNIN = ("https://secure.indeed.com/auth?hl=en_SG&co=SG&continue=https%3A%2F%2Fsg"
                 "%2Eindeed%2Ecom%2Fthirdpartysignin%3Fjk%3Db21d830d35b34472")


def _indeed(url):
    return _scored(platform="indeed", url=url)


def test_indeed_apply_now_routes_to_the_indeed_applier_without_a_page_visit():
    page = MagicMock()
    assert loop_mod._resolve_apply_target(page, _indeed(SMARTAPPLY)) == ("indeed", SMARTAPPLY, "")
    page.goto.assert_not_called()
    page.context.new_page.assert_not_called()


def test_indeed_signin_link_is_flagged_not_recorded_as_manual():
    platform, _, reason = loop_mod._resolve_apply_target(MagicMock(), _indeed(INDEED_SIGNIN))
    assert platform == loop_mod.INDEED_SIGNIN_NEEDED
    assert platform not in loop_mod.APPLIERS
    assert "signed in" in reason


def test_indeed_listing_without_apply_button_is_manual():
    platform, _, reason = loop_mod._resolve_apply_target(
        MagicMock(), _indeed("https://sg.indeed.com/viewjob?jk=1"),
    )
    assert platform not in loop_mod.APPLIERS and "no apply button" in reason


def _page_with_tab(final_url):
    page = MagicMock()
    tab = MagicMock()
    tab.url = final_url
    page.context.new_page.return_value = tab
    return page, tab


@patch("autoapply.bot_loop.time.sleep")
def test_indeed_company_site_link_is_followed_in_a_new_tab(_sleep):
    page, tab = _page_with_tab("https://boards.greenhouse.io/acme/jobs/1")
    result = loop_mod._resolve_apply_target(page, _indeed("https://sg.indeed.com/applystart?jk=abc"))
    assert result == ("greenhouse", "https://boards.greenhouse.io/acme/jobs/1", "")
    tab.goto.assert_called_once()
    tab.close.assert_called_once()
    page.goto.assert_not_called()  # the shared page stays on the results


@patch("autoapply.bot_loop.time.time", side_effect=[0, 0, 100])
@patch("autoapply.bot_loop.time.sleep")
def test_indeed_redirect_that_never_leaves_indeed_is_manual(_sleep, _time):
    page, tab = _page_with_tab("https://sg.indeed.com/applystart?jk=abc")
    platform, _, reason = loop_mod._resolve_apply_target(
        page, _indeed("https://sg.indeed.com/applystart?jk=abc"),
    )
    assert platform not in loop_mod.APPLIERS and "didn't leave indeed.com" in reason
    tab.close.assert_called_once()


def test_indeed_direct_external_link_is_classified_by_host():
    platform, _, _ = loop_mod._resolve_apply_target(
        MagicMock(), _indeed("https://jobs.lever.co/acme/123"),
    )
    assert platform == "lever"


def test_other_platforms_are_decided_from_the_url_without_a_page_visit():
    page = MagicMock()
    platform, _, _ = loop_mod._resolve_apply_target(
        page, _scored(platform="greenhouse", url="https://boards.greenhouse.io/acme/jobs/1"),
    )
    assert platform == "greenhouse"
    page.goto.assert_not_called()


# ---------------------------------------------------------------------------
# Indeed always gets a visible window (it blocks headless browsers)
# ---------------------------------------------------------------------------

def _config(platforms, headless=True):
    return MagicMock(bot=MagicMock(enabled_platforms=platforms, headless=headless, apply_mode="review"))


def test_indeed_is_searched_even_when_headless():
    assert loop_mod._searchable_platforms(_config(["linkedin", "indeed"])) == ["linkedin", "indeed"]


def test_indeed_gets_a_window_and_the_rest_follow_the_setting():
    assert loop_mod._headless_for(_config(["linkedin", "indeed"]), "indeed") is False
    assert loop_mod._headless_for(_config(["linkedin", "indeed"]), "linkedin") is True
    assert loop_mod._headless_for(_config(["linkedin"], headless=False), "linkedin") is False


@pytest.fixture
async def mock_db():
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_routing_test"]
    yield
    aa_db._client = None
    aa_db._db = None


async def test_record_manual_saves_link_and_dedups(mock_db):
    loop = asyncio.get_running_loop()
    call_async = loop_mod._call_async_factory(loop)
    scored = _scored()
    target = "https://www.careers-page.com/unravel-carbon/job/ABC123"

    await asyncio.to_thread(loop_mod._record_manual, call_async, scored, target,
                            "external application on www.careers-page.com")

    apps = await aa_db.get_all_applications()
    assert apps[0].status == "manual_required"
    assert apps[0].apply_url == target
    assert "careers-page.com" in apps[0].error_message
    assert await aa_db.exists(scored.raw.external_id, scored.raw.platform) is True


async def test_record_manual_keeps_the_description_for_a_letter_later(mock_db):
    """/autoapply letter <id> writes a cover letter from the stored
    description; manual jobs used to be recorded without one."""
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    scored = _scored()
    await asyncio.to_thread(loop_mod._record_manual, call_async, scored,
                            "https://jobs.example.com/1", "external application on jobs.example.com")
    [app] = await aa_db.get_all_applications()
    assert app.description == scored.raw.description and app.location == "Singapore" and app.match_score == 75
