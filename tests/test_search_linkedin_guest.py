"""Tests for the rewritten LinkedInSearcher (2026-09-26) — using LinkedIn's
guest jobs API instead of scraping the authenticated app's search UI, after
that UI changed to a single-job "AI job search" redirect with hashed class
names and a headless-specific auth issue. See autoapply/search/linkedin.py's
module docstring and docs/decisions.md's "Planned: AutoApply merge" section for the
full investigation.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from autoapply.search.base import BotChallengeDetected
from autoapply.search.linkedin import LinkedInSearcher


def _card(job_id: str, title: str, company: str, location: str, salary=None):
    """A fake <li> card matching the real guest-API markup this searcher
    parses: a nested .base-card carrying data-entity-urn, plus title/company/
    location/salary sub-elements."""
    card = MagicMock()
    base = MagicMock()
    base.get_attribute.return_value = f"urn:li:jobPosting:{job_id}"
    link = MagicMock()
    link.get_attribute.return_value = f"https://sg.linkedin.com/jobs/view/{title}-{job_id}?trk=x"
    title_el = MagicMock()
    title_el.inner_text.return_value = title
    company_el = MagicMock()
    company_el.inner_text.return_value = company
    loc_el = MagicMock()
    loc_el.inner_text.return_value = location
    salary_el = None
    if salary:
        salary_el = MagicMock()
        salary_el.inner_text.return_value = salary

    def qs(selector):
        if selector == ".base-card":
            return base
        if selector == "a.base-card__full-link":
            return link
        if selector in ("h3, .base-search-card__title",):
            return title_el
        if selector in ("h4, .base-search-card__subtitle, a.hidden-nested-link",):
            return company_el
        if selector == ".job-search-card__location":
            return loc_el
        if selector == ".job-search-card__salary-info":
            return salary_el
        return None

    card.query_selector.side_effect = qs
    return card


def _search_page(cards):
    page = MagicMock()
    page.url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    page.title.return_value = ""
    page.inner_text.return_value = ""
    page.query_selector_all.return_value = cards
    page.query_selector.return_value = None  # not a challenge page
    return page


def _detail_page(description: str):
    page = MagicMock()
    page.url = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/123"
    page.title.return_value = ""
    page.inner_text.return_value = description

    desc_el = MagicMock()
    desc_el.inner_text.return_value = description

    def qs(selector):
        if "description__text" in selector:
            return desc_el
        return None  # challenge-marker selectors etc. must not match

    page.query_selector.side_effect = qs
    return page


class _Criteria:
    job_titles = ["AI Engineer"]
    locations = ["Singapore"]
    remote_only = False


@patch("autoapply.search.linkedin.time.sleep")
def test_extracts_real_fields_from_guest_api_cards(_sleep):
    """A single page.goto is used for BOTH the search-list request and each
    job's description request — the mock's return value must serve both, so
    this test verifies the drafts themselves parse correctly, independent of
    hydration (covered separately below)."""
    cards = [_card("111", "Machine Learning Engineer", "Unravel Carbon", "Singapore, Singapore")]
    page = _search_page(cards)

    searcher = LinkedInSearcher()
    drafts = searcher._collect_page_drafts(page)

    assert len(drafts) == 1
    d = drafts[0]
    assert d["job_id"] == "111"
    assert d["title"] == "Machine Learning Engineer"
    assert d["company"] == "Unravel Carbon"
    assert d["location"] == "Singapore, Singapore"
    # Canonical www URL, not the card's sg.linkedin.com href — the li_at
    # session cookie is scoped to .www.linkedin.com.
    assert d["href"] == "https://www.linkedin.com/jobs/view/111/"


@patch("autoapply.search.linkedin.time.sleep")
def test_skips_cards_missing_required_fields(_sleep):
    good = _card("111", "AI Engineer", "Acme", "Singapore")
    no_link = _card("222", "AI Engineer", "Acme", "Singapore")
    no_link.query_selector.side_effect = lambda sel: None if sel == "a.base-card__full-link" else (
        MagicMock(get_attribute=MagicMock(return_value="urn:li:jobPosting:222"))
        if sel == ".base-card" else None
    )
    page = _search_page([good, no_link])

    searcher = LinkedInSearcher()
    drafts = searcher._collect_page_drafts(page)

    assert len(drafts) == 1
    assert drafts[0]["job_id"] == "111"


@patch("autoapply.search.linkedin.time.sleep")
def test_hydrate_job_fetches_description(_sleep):
    draft = {
        "job_id": "111", "href": "https://sg.linkedin.com/jobs/view/x-111",
        "title": "AI Engineer", "company": "Acme", "location": "Singapore", "salary": None,
    }
    page = _detail_page("Full job description text here.")

    searcher = LinkedInSearcher()
    raw_job = searcher._hydrate_job(page, draft)

    assert raw_job is not None
    assert raw_job.description == "Full job description text here."
    assert raw_job.external_id == "linkedin-111"
    assert raw_job.apply_url == draft["href"]
    assert raw_job.platform == "linkedin"


@patch("autoapply.search.linkedin.time.sleep")
def test_hydrate_job_challenge_page_raises(_sleep):
    draft = {
        "job_id": "111", "href": "https://sg.linkedin.com/jobs/view/x-111",
        "title": "AI Engineer", "company": "Acme", "location": "Singapore", "salary": None,
    }
    page = MagicMock()
    page.url = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/111"
    page.title.return_value = "Additional Verification Required"
    page.inner_text.return_value = ""
    page.query_selector.return_value = None

    searcher = LinkedInSearcher()
    try:
        searcher._hydrate_job(page, draft)
        assert False, "expected BotChallengeDetected"
    except BotChallengeDetected:
        pass


@patch("autoapply.search.linkedin.time.sleep")
def test_no_drafts_stops_pagination_for_this_combo(_sleep):
    """An empty results page (page.query_selector_all returns []) must stop
    that combo, not loop forever incrementing `start`."""
    page = _search_page([])
    searcher = LinkedInSearcher()
    results = list(searcher._search_combo(page, "AI Engineer", "Singapore", _Criteria(), remaining=50))
    assert results == []


@patch("autoapply.search.linkedin.time.sleep")
def test_authwall_url_stops_gracefully(_sleep):
    page = MagicMock()
    page.url = "https://www.linkedin.com/authwall?x=1"
    page.title.return_value = ""
    page.inner_text.return_value = ""
    page.query_selector.return_value = None
    page.query_selector_all.return_value = []

    searcher = LinkedInSearcher()
    results = list(searcher._search_combo(page, "AI Engineer", "Singapore", _Criteria(), remaining=50))
    assert results == []


@pytest.mark.parametrize("posted,expected", [
    ("day", "&f_TPR=r86400"), ("week", "&f_TPR=r604800"), ("month", "&f_TPR=r2592000"), ("any", None)])
@patch("autoapply.search.linkedin.time.sleep")
def test_posted_within_adds_linkedins_date_posted_filter(_sleep, posted, expected):
    page = _search_page([])                       # an empty results page ends the combo
    criteria = type("C", (_Criteria,), {"posted_within": posted})()
    list(LinkedInSearcher()._search_combo(page, "AI Engineer", "Singapore", criteria))
    url = page.goto.call_args_list[0].args[0]
    if expected:
        assert expected in url
    else:
        assert "f_TPR" not in url


@pytest.mark.parametrize("easy_apply,expected", [(True, True), (False, False), (None, True)])
@patch("autoapply.search.linkedin.time.sleep")
def test_easy_apply_filter_is_on_by_default_and_can_be_turned_off(_sleep, easy_apply, expected):
    """Live 2026-10-12: without f_AL, about 60% of results handed off to
    company sites, each costing a job-page visit to find out."""
    page = _search_page([])
    attrs = {} if easy_apply is None else {"easy_apply_only": easy_apply}
    criteria = type("C", (_Criteria,), attrs)()
    list(LinkedInSearcher()._search_combo(page, "AI Engineer", "Singapore", criteria))
    url = page.goto.call_args_list[0].args[0]
    assert ("&f_AL=true" in url) is expected


@patch("autoapply.search.linkedin.time.sleep")
def test_a_page_of_already_seen_jobs_stops_paging_the_query(_sleep):
    """Results are newest first: once a whole page is already seen, the next
    pages are older still. Live, every cycle fetched all 3 pages of a query
    whose 30 results had all been seen for days."""
    drafts = lambda ids: [{"job_id": i, "href": f"https://www.linkedin.com/jobs/view/{i}/",
                           "title": "AI Engineer", "company": "Acme", "location": "Singapore",
                           "salary": None} for i in ids]
    page = _search_page([])
    searcher = LinkedInSearcher()
    with patch.object(LinkedInSearcher, "_collect_page_drafts",
                      side_effect=[drafts(["1", "2"]), drafts(["3", "4"]), drafts(["5", "6"])]):
        results = list(searcher._search_combo(page, "AI Engineer", "Singapore", _Criteria(),
                                              is_seen=lambda e: True, remaining=50))
    assert results == []
    assert page.goto.call_count == 1                 # pages 2 and 3 were never requested

    page = _search_page([])
    with patch.object(LinkedInSearcher, "_collect_page_drafts",
                      side_effect=[drafts(["1", "2"]), drafts(["3", "4"]), []]), \
            patch.object(LinkedInSearcher, "_hydrate_job", side_effect=lambda p, d: d["job_id"]):
        results = list(searcher._search_combo(page, "AI Engineer", "Singapore", _Criteria(),
                                              is_seen=lambda e: e == "linkedin-1", remaining=50))
    assert results == ["2", "3", "4"]                # a page with one new job keeps paging
    assert page.goto.call_count == 3
