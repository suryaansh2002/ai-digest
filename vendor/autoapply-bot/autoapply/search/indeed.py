"""Indeed job search engine using Playwright. Ported from the forked
AutoApply's bot/search/indeed.py, then rewritten 2026-09-26 against the live
sg.indeed.com page (see docs/decisions.md "Indeed re-enabled"):

- **Watch mode only.** Indeed blocks headless browsers outright ("Blocked -
  Indeed.com") — both Playwright's bundled Chromium and system Chrome in
  either headless mode — while a real, visible Chrome loads results with no
  challenge. The bot loop therefore never runs this searcher headless (it
  doesn't even load the site), since repeated blocked hits are what turned the
  first run's Cloudflare challenge into an IP block.
- **Never opens /viewjob directly.** A direct /viewjob navigation gets
  Cloudflare's "Just a moment..." page even in headed Chrome; clicking a
  result card and reading the detail pane on the results page does not. So
  each card is clicked, like a person would, and the description and apply
  link are read from the pane.
- **Country site from the configured locations** (sg.indeed.com for
  Singapore, not the US www.indeed.com the original always used).
- **A results page is fully read before any job is yielded.** The bot loop
  navigates the shared page away (apply-target resolution, applying) between
  jobs, which detached the original's card handles mid-iteration. Later pages
  are loaded by URL (&start=N), not by clicking "Next".

Randomized pacing and bot-challenge detection (is_bot_challenge) are kept
from the first fix: a challenge stops the whole cycle's Indeed searches.
"""
from __future__ import annotations

import logging
import random
import time
from typing import TYPE_CHECKING, Iterator
from urllib.parse import quote_plus, urljoin

from autoapply.search.base import BaseSearcher, BotChallengeDetected, RawJob, is_bot_challenge

if TYPE_CHECKING:
    from autoapply.config import SearchCriteria

logger = logging.getLogger(__name__)

# Location keyword -> Indeed country site. Checked against the configured
# locations in order; the first match wins, else the US site.
INDEED_COUNTRY_HOSTS = {
    "singapore": "sg.indeed.com",
    "india": "in.indeed.com",
    "united kingdom": "uk.indeed.com",
    "london": "uk.indeed.com",
    "australia": "au.indeed.com",
    "canada": "ca.indeed.com",
    "malaysia": "malaysia.indeed.com",
}
DEFAULT_INDEED_HOST = "www.indeed.com"
# Country sites list neighbourhoods as the location ("Outram", "Queenstown",
# "MacPherson" — all Singapore, seen live), which the location hard-filter in
# filter.score_job would reject. The country is appended for these hosts.
INDEED_HOST_COUNTRY = {
    "sg.indeed.com": "Singapore",
    "in.indeed.com": "India",
    "uk.indeed.com": "United Kingdom",
    "au.indeed.com": "Australia",
    "ca.indeed.com": "Canada",
    "malaysia.indeed.com": "Malaysia",
}
RESULTS_PER_PAGE = 10  # Indeed's &start= step (it shows ~15 cards, incl. sponsored)
MAX_PAGES_PER_SEARCH = 3

# Gap between search combos — a human does not fire 10 searches in under 20
# seconds. Randomized, not fixed, for the same reason.
MIN_SEARCH_GAP_SECONDS = 8
MAX_SEARCH_GAP_SECONDS = 20
# Gap between reading one result card and the next.
MIN_CARD_GAP_SECONDS = 2
MAX_CARD_GAP_SECONDS = 5

# Verified against live sg.indeed.com 2026-09-26.
CARD_SELECTOR = ".job_seen_beacon"
CARD_TITLE_LINK_SELECTOR = "a.jcs-JobTitle[data-jk], h2.jobTitle a[data-jk], h3.jobTitle a[data-jk]"
CARD_COMPANY_SELECTOR = "[data-testid='company-name']"
CARD_LOCATION_SELECTOR = "[data-testid='text-location']"
CARD_SALARY_SELECTOR = "[data-testid='attribute_snippet_testid'], .salary-snippet-container"
PANE_SELECTOR = "#jobsearch-ViewjobPaneWrapper"
PANE_TITLE_SELECTOR = "[data-testid='vj-job-title'], [data-testid='jobsearch-JobInfoHeader-title']"
PANE_DESCRIPTION_SELECTOR = "#jobDescriptionText, [data-testid='viewjob-job-content']"
# "Apply now" (Indeed Apply, smartapply.indeed.com) or "Apply on company site"
# (an indeed.com redirect, or a secure.indeed.com/auth sign-in link when the
# browser isn't signed in to Indeed). Both are plain <a> elements.
PANE_APPLY_SELECTOR = (
    "[data-testid='viewjob-indeed-apply'], [data-testid='viewjob-apply'], "
    "a:has-text('Apply now'), a:has-text('Apply on company site')"
)
# The apply control renders AFTER the pane's title and description (seen
# live 2026-10-02, signed in): read immediately, every "Apply now" job came
# back with no apply link and was misfiled as "no apply button".
APPLY_CONTROL_WAIT_MS = 6000


def indeed_host_for(locations) -> str:
    for location in locations or []:
        loc = location.lower()
        for keyword, host in INDEED_COUNTRY_HOSTS.items():
            if keyword in loc:
                return host
    return DEFAULT_INDEED_HOST


def with_country(location_text: str, host: str) -> str:
    country = INDEED_HOST_COUNTRY.get(host)
    if not country or country.lower() in location_text.lower():
        return location_text
    return f"{location_text}, {country}" if location_text else country


def viewjob_url(host: str, job_id: str) -> str:
    return f"https://{host}/viewjob?jk={job_id}"


class IndeedSearcher(BaseSearcher):
    """Search Indeed jobs via browser automation (headed browser only)."""

    platform = "indeed"

    def __init__(self) -> None:
        # Set when the last search() hit a challenge page — the loop then
        # backs off Indeed (bot_loop.INDEED_CHALLENGE_BACKOFF_SECONDS).
        self.challenged = False

    def search(self, criteria: SearchCriteria, page=None, is_seen=None) -> Iterator[RawJob]:
        self.challenged = False
        if page is None:
            logger.warning("IndeedSearcher requires a Playwright page")
            return

        host = indeed_host_for(criteria.locations)
        self._is_seen = is_seen or (lambda external_id: False)
        max_results = getattr(criteria, "max_results_per_search", 100)
        found = 0
        first = True

        for title in criteria.job_titles:
            for location in criteria.locations:
                if found >= max_results:
                    return

                if not first:
                    time.sleep(random.uniform(MIN_SEARCH_GAP_SECONDS, MAX_SEARCH_GAP_SECONDS))
                first = False

                try:
                    for job in self._search_combo(page, host, title, location, max_results - found):
                        found += 1
                        yield job
                except BotChallengeDetected:
                    self.challenged = True
                    logger.warning(
                        "Indeed: blocked by a bot-detection challenge page — "
                        "stopping this cycle's Indeed searches rather than "
                        "repeating the same block for every remaining combo."
                    )
                    return
                except Exception as e:
                    logger.error(
                        "Indeed search failed for '%s' in '%s': %s",
                        title, location, e,
                    )

    def _search_combo(self, page, host, title, location, remaining) -> Iterator[RawJob]:
        for page_num in range(MAX_PAGES_PER_SEARCH):
            if remaining <= 0:
                return
            url = f"https://{host}/jobs?q={quote_plus(title)}&l={quote_plus(location)}"
            if page_num:
                url += f"&start={page_num * RESULTS_PER_PAGE}"
                time.sleep(random.uniform(MIN_CARD_GAP_SECONDS, MAX_CARD_GAP_SECONDS))

            logger.info("Indeed: searching '%s' in '%s' on %s (page %d)", title, location, host, page_num)
            jobs = self._read_results_page(page, url, host)
            if not jobs:
                return
            for job in jobs[:remaining]:
                yield job
            remaining -= len(jobs)

    def _read_results_page(self, page, url: str, host: str) -> list[RawJob]:
        """Load one results page and read every card on it BEFORE returning
        (see module docstring for why this isn't a lazy generator)."""
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(2)

        if is_bot_challenge(page):
            raise BotChallengeDetected(f"Indeed challenge page at {page.url}")

        try:
            page.wait_for_selector(CARD_SELECTOR, timeout=15000)
        except Exception:
            logger.info("Indeed: no job cards at %s", url)
            return []

        jobs: list[RawJob] = []
        seen: set[str] = set()
        for card in page.query_selector_all(CARD_SELECTOR):
            try:
                job = self._extract_job(page, card, host)
            except Exception as e:
                logger.debug("Indeed: failed to extract job card: %s", e)
                continue
            if job and job.external_id not in seen:
                seen.add(job.external_id)
                jobs.append(job)
            time.sleep(random.uniform(MIN_CARD_GAP_SECONDS, MAX_CARD_GAP_SECONDS))
        logger.info("Indeed: read %d jobs from %s", len(jobs), url)
        return jobs

    def _extract_job(self, page, card, host: str) -> RawJob | None:
        # Hidden cards are skipped, never clicked: a live run turned up a card
        # with a sequential fake-looking id ("789abcdef0123456") whose pane never
        # loaded — the shape of a honeypot, and clicking what a person can't
        # see is exactly the signal it exists to catch.
        if not card.is_visible():
            return None
        title_link = card.query_selector(CARD_TITLE_LINK_SELECTOR)
        if not title_link or not title_link.is_visible():
            return None
        job_id = title_link.get_attribute("data-jk") or ""
        if job_id and getattr(self, "_is_seen", None) and self._is_seen(f"indeed-{job_id}"):
            return None  # known job: don't click it (no pane load, no request)
        title_span = title_link.query_selector("span[title]")
        title = ((title_span.get_attribute("title") if title_span else None)
                 or title_link.inner_text() or "").strip()
        if not job_id or not title:
            return None

        company_el = card.query_selector(CARD_COMPANY_SELECTOR)
        company = company_el.inner_text().strip() if company_el else "Unknown"
        location_el = card.query_selector(CARD_LOCATION_SELECTOR)
        location_text = location_el.inner_text().strip() if location_el else ""
        salary_el = card.query_selector(CARD_SALARY_SELECTOR)
        salary = salary_el.inner_text().strip() if salary_el else None

        description, apply_href = self._read_detail_pane(page, title_link, job_id, title)
        if not description and not apply_href:
            return None  # pane never showed this job — nothing reliable to score on

        return RawJob(
            title=title,
            company=company,
            location=with_country(location_text, host),
            salary=salary,
            description=description,
            # The pane's apply link (smartapply / company-site redirect / sign-in
            # link), resolved by bot_loop._resolve_apply_target. Falls back to
            # the viewjob page when the pane had no apply control.
            apply_url=urljoin(f"https://{host}/", apply_href) if apply_href else viewjob_url(host, job_id),
            platform="indeed",
            external_id=f"indeed-{job_id}",
            posted_at=None,
        )

    def _read_detail_pane(self, page, title_link, job_id: str, title: str) -> tuple[str, str | None]:
        """Click the card and read the detail pane — but only once the pane is
        actually showing THIS job (the URL gains vjk=<id> and the pane title
        matches); otherwise a slow pane load hands back the previous job's
        description and apply link."""
        try:
            title_link.click()
            page.wait_for_function(
                """([jk, title, paneSel, titleSel]) => {
                    if (!location.href.includes('vjk=' + jk)) return false;
                    const pane = document.querySelector(paneSel);
                    const t = pane && pane.querySelector(titleSel);
                    return !!t && t.innerText.trim().startsWith(title.slice(0, 20));
                }""",
                arg=[job_id, title, PANE_SELECTOR, PANE_TITLE_SELECTOR],
                timeout=10000,
            )
        except Exception as e:
            logger.debug("Indeed: detail pane for %s didn't load: %s", job_id, e)
            return "", None

        pane = page.query_selector(PANE_SELECTOR)
        if not pane:
            return "", None
        desc_el = pane.query_selector(PANE_DESCRIPTION_SELECTOR)
        description = desc_el.inner_text().strip() if desc_el else ""
        try:
            apply_el = pane.wait_for_selector(PANE_APPLY_SELECTOR, timeout=APPLY_CONTROL_WAIT_MS)
        except Exception:
            apply_el = None  # genuinely no apply control (closed posting)
        apply_href = apply_el.get_attribute("href") if apply_el else None
        return description, apply_href
