"""Tests for the Cloudflare/bot-challenge detection added to
autoapply/search/{base,indeed,linkedin}.py on 2026-09-26, after Indeed's
Cloudflare check blocked every search in the first real run and the code
logged it identically to a legitimate zero-result search. Also covers the
randomized inter-search pacing added alongside it.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from autoapply.search.base import is_bot_challenge
from autoapply.search.indeed import IndeedSearcher
from autoapply.search.linkedin import LinkedInSearcher


class _Criteria:
    job_titles = ["AI Engineer", "Backend Engineer"]
    locations = ["Singapore", "Remote"]
    remote_only = False


def _clean_page(url="https://example.com/apply"):
    page = MagicMock()
    page.url = url
    page.title.return_value = "Real Job Search Results"
    page.inner_text.return_value = "Some Company - AI Engineer - Singapore"
    page.query_selector.return_value = None
    page.query_selector_all.return_value = []
    return page


def test_is_bot_challenge_by_title():
    page = MagicMock()
    page.title.return_value = "Additional Verification Required"
    page.inner_text.return_value = ""
    page.query_selector.return_value = None
    assert is_bot_challenge(page) is True


def test_is_bot_challenge_by_body_text():
    page = MagicMock()
    page.title.return_value = "indeed.com"
    page.inner_text.return_value = "Please wait... Checking your browser before accessing"
    page.query_selector.return_value = None
    assert is_bot_challenge(page) is True


def test_is_bot_challenge_by_dom_marker():
    page = MagicMock()
    page.title.return_value = "indeed.com"
    page.inner_text.return_value = ""
    page.query_selector.side_effect = lambda sel: MagicMock() if "cf-browser-verification" in sel else None
    assert is_bot_challenge(page) is True


def test_is_bot_challenge_false_on_clean_page():
    assert is_bot_challenge(_clean_page()) is False


def test_is_bot_challenge_tolerates_playwright_errors():
    page = MagicMock()
    page.title.side_effect = RuntimeError("page closed")
    page.inner_text.side_effect = RuntimeError("page closed")
    page.query_selector.side_effect = RuntimeError("page closed")
    assert is_bot_challenge(page) is False


@patch("autoapply.search.indeed.time.sleep")
def test_indeed_stops_cycle_on_challenge_without_hammering_every_combo(_sleep):
    page = _clean_page("https://www.indeed.com/jobs?q=x")
    page.title.return_value = "Additional Verification Required"

    searcher = IndeedSearcher()
    results = list(searcher.search(_Criteria(), page=page))

    assert results == []
    # 4 combos configured (2 titles x 2 locations); should stop after the
    # FIRST one hits the challenge, not try all 4.
    assert page.goto.call_count == 1


@patch("autoapply.search.indeed.time.sleep")
def test_indeed_paces_between_combos_when_clean(mock_sleep):
    page = _clean_page("https://www.indeed.com/jobs?q=x")

    searcher = IndeedSearcher()
    list(searcher.search(_Criteria(), page=page))

    # 4 combos: no gap before the first, a randomized gap before each of the
    # other 3 — i.e. at least 3 sleep calls long enough to look human (the
    # short `time.sleep(2)` after each goto is also mocked here, so just
    # assert the search paced at all rather than firing back-to-back).
    assert mock_sleep.call_count >= 3


@patch("autoapply.search.linkedin.time.sleep")
def test_linkedin_stops_cycle_on_challenge(_sleep):
    page = _clean_page("https://www.linkedin.com/jobs/search/")
    page.title.return_value = "Just a moment..."

    searcher = LinkedInSearcher()
    results = list(searcher.search(_Criteria(), page=page))

    assert results == []
    assert page.goto.call_count == 1


@patch("autoapply.search.linkedin.time.sleep")
def test_linkedin_authwall_check_still_takes_priority(_sleep):
    """The pre-existing login-wall check must still work independently of
    the new generic challenge check — a login redirect is not "blocked",
    it's "not logged in", and should keep degrading gracefully (empty
    results, one attempt) rather than being reclassified as a challenge."""
    page = _clean_page("https://www.linkedin.com/authwall?x=1")

    searcher = LinkedInSearcher()
    results = list(searcher.search(_Criteria(), page=page))

    assert results == []
