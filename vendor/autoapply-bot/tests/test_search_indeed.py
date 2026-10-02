"""Tests for the Indeed searcher rewrite (autoapply/search/indeed.py,
2026-09-26) — built against the live sg.indeed.com markup observed that day:
cards are `.job_seen_beacon` with `h3.jobTitle > a.jcs-JobTitle[data-jk]`,
the job detail loads in `#jobsearch-ViewjobPaneWrapper` on click, and a
direct /viewjob visit gets a Cloudflare page. Also host-based detect_ats.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from autoapply.filter import detect_ats
from autoapply.search import indeed as mod
from autoapply.search.indeed import IndeedSearcher, indeed_host_for, with_country


class _El:
    def __init__(self, text="", attrs=None, children=None, visible=True):
        self._text, self._attrs, self._children, self._visible = text, attrs or {}, children or {}, visible
        self.clicked = False

    def inner_text(self):
        return self._text

    def get_attribute(self, name):
        return self._attrs.get(name)

    def query_selector(self, selector):
        return self._children.get(selector)

    def wait_for_selector(self, selector, timeout=None):
        el = self._children.get(selector)
        if el is None:
            raise TimeoutError(selector)
        return el

    def is_visible(self):
        return self._visible

    def click(self):
        self.clicked = True


def _card(jk, title, company="Acme", location="Singapore", visible=True):
    link = _El(title, {"data-jk": jk}, {"span[title]": _El(title, {"title": title})})
    card = _El(children={
        mod.CARD_TITLE_LINK_SELECTOR: link,
        mod.CARD_COMPANY_SELECTOR: _El(company),
        mod.CARD_LOCATION_SELECTOR: _El(location),
    }, visible=visible)
    return card, link


def _pane(description="We build ML systems.", apply_href="https://smartapply.indeed.com/beta/x"):
    children = {mod.PANE_DESCRIPTION_SELECTOR: _El(description)}
    if apply_href:
        children[mod.PANE_APPLY_SELECTOR] = _El("Apply now", {"href": apply_href})
    return _El(children=children)


def _page(cards, pane):
    page = MagicMock()
    page.url = "https://sg.indeed.com/jobs?q=x"
    page.title.return_value = "AI Engineer Jobs | Indeed"
    page.inner_text.return_value = "results"
    page.query_selector_all.return_value = [c for c, _ in cards]
    page.query_selector.side_effect = lambda sel: pane if sel == mod.PANE_SELECTOR else None
    return page


class _Criteria:
    job_titles = ["AI Engineer"]
    locations = ["Singapore", "Remote"]
    max_results_per_search = 100


def test_country_site_from_locations():
    assert indeed_host_for(["Singapore", "Remote"]) == "sg.indeed.com"
    assert indeed_host_for(["Remote"]) == "www.indeed.com"


def test_neighbourhood_locations_get_the_country():
    """Live: "Outram", "Queenstown", "MacPherson" — all Singapore — would fail
    the location hard-filter without this."""
    assert with_country("Outram", "sg.indeed.com") == "Outram, Singapore"
    assert with_country("Singapore 238891", "sg.indeed.com") == "Singapore 238891"
    assert with_country("Remote", "sg.indeed.com") == "Remote, Singapore"
    assert with_country("Austin, TX", "www.indeed.com") == "Austin, TX"


@patch("autoapply.search.indeed.time.sleep")
def test_card_and_pane_are_read_into_a_job(_sleep):
    card = _card("3d95887dbafa702b", "Research Engineer", location="Queenstown")
    page = _page([card], _pane())
    [job] = IndeedSearcher()._read_results_page(page, "https://sg.indeed.com/jobs?q=x", "sg.indeed.com")
    assert job.external_id == "indeed-3d95887dbafa702b"
    assert job.title == "Research Engineer"
    assert job.location == "Queenstown, Singapore"
    assert job.description == "We build ML systems."
    assert job.apply_url == "https://smartapply.indeed.com/beta/x"
    assert card[1].clicked  # read via the pane, not a /viewjob visit
    assert all("viewjob" not in str(c) for c in page.goto.call_args_list)


@patch("autoapply.search.indeed.time.sleep")
def test_hidden_card_is_never_clicked(_sleep):
    """Live run: a card with a fake-looking sequential id whose pane never
    loaded — a honeypot shape. Clicking what a person can't see is the tell."""
    hidden = _card("789abcdef0123456", "Senior Engineer", visible=False)
    real = _card("3d95887dbafa702b", "Research Engineer")
    page = _page([hidden, real], _pane())
    jobs = IndeedSearcher()._read_results_page(page, "u", "sg.indeed.com")
    assert [j.external_id for j in jobs] == ["indeed-3d95887dbafa702b"]
    assert hidden[1].clicked is False


@patch("autoapply.search.indeed.time.sleep")
def test_job_whose_pane_never_loads_is_dropped(_sleep):
    card = _card("abc", "Research Engineer")
    page = _page([card], _pane())
    page.wait_for_function.side_effect = TimeoutError("pane didn't update")
    assert IndeedSearcher()._read_results_page(page, "u", "sg.indeed.com") == []


@patch("autoapply.search.indeed.time.sleep")
def test_listing_without_apply_link_falls_back_to_viewjob(_sleep):
    card = _card("abc", "Research Engineer")
    page = _page([card], _pane(apply_href=None))
    [job] = IndeedSearcher()._read_results_page(page, "u", "sg.indeed.com")
    assert job.apply_url == "https://sg.indeed.com/viewjob?jk=abc"


@patch("autoapply.search.indeed.time.sleep")
def test_whole_results_page_is_read_before_the_first_job_is_yielded(_sleep):
    """The loop navigates the shared page away between jobs; reading lazily
    detached the remaining card handles."""
    cards = [_card("a", "Engineer A"), _card("b", "Engineer B")]
    page = _page(cards, _pane())
    gen = IndeedSearcher().search(_Criteria(), page=page)
    next(gen)
    assert all(link.clicked for _, link in cards)


@patch("autoapply.search.indeed.time.sleep")
def test_searches_the_country_site(_sleep):
    page = _page([], _pane())
    list(IndeedSearcher().search(_Criteria(), page=page))
    assert page.goto.call_args_list[0].args[0].startswith("https://sg.indeed.com/jobs?q=AI+Engineer&l=Singapore")


def test_detect_ats_ignores_destinations_in_query_strings():
    assert detect_ats("https://secure.indeed.com/auth?continue=https%3A%2F%2Fboards.greenhouse.io%2Fx") == "indeed"
    assert detect_ats("https://www.linkedin.com/safety/go/?url=https://jobs.lever.co/x") == "linkedin"
    assert detect_ats("https://example.com/?ref=greenhouse.io") is None
    assert detect_ats("https://job-boards.greenhouse.io/acme/jobs/1") == "greenhouse"
    assert detect_ats("https://smartapply.indeed.com/beta/x") == "indeed"
    assert detect_ats("https://notgreenhouse.io/x") is None


@patch("autoapply.search.indeed.time.sleep")
def test_apply_link_that_renders_late_is_still_read(_sleep):
    """Live 2026-10-02 (signed in): the pane's title/description render
    before its "Apply now" link — read immediately, every Indeed Apply job was
    misfiled as having no apply button. The searcher now waits for it."""
    card = _card("abc", "AI Software Engineer")
    pane = _pane()
    calls = []
    real = pane.wait_for_selector
    pane.wait_for_selector = lambda sel, timeout=None: calls.append(timeout) or real(sel, timeout)
    page = _page([card], pane)
    [job] = IndeedSearcher()._read_results_page(page, "u", "sg.indeed.com")
    assert job.apply_url == "https://smartapply.indeed.com/beta/x"
    assert calls and calls[0] >= 5000
