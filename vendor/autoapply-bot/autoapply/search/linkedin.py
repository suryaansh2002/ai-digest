"""LinkedIn job search — rewritten 2026-09-26 to use LinkedIn's "guest" jobs
API (`jobs-guest/jobs/api/seeMoreJobPostings/search` +
`jobs-guest/jobs/api/jobPosting/{id}`) instead of scraping the authenticated
member app's search UI.

Why: the original approach (navigate `/jobs/search/?keywords=...`, scrape
`.job-card-container`-style elements) broke completely — LinkedIn now
redirects that URL into a new single-job "AI job search" experience with
zero of the old semantic class names (everything is hashed/auto-generated,
e.g. `_263bbd74`), and separately, the authenticated app only renders real
content for a HEADED browser; headless requests got a sign-up wall even with
a valid, fresh session cookie.

The guest endpoints sidestep both problems: they're server-rendered,
semantic HTML (`.base-card`, `data-entity-urn="urn:li:jobPosting:<id>"`, a
direct `<a href>` to `/jobs/view/...`), work the same in headless as headed,
and don't require a login at all for search/description (Easy Apply itself
still needs the authenticated session, which `bot/apply/linkedin.py` already
handles by navigating the same `apply_url` this yields in the real,
logged-in browser context).

Two request types per search combo, both paced like the rest of this
package: one page-list request per 10 results, then one description
request per job actually found (not per raw hit) — real API surface, so
keep the same human-like spacing as the search combos themselves, not a
tight loop.
"""
from __future__ import annotations

import logging
import random
import time
from typing import TYPE_CHECKING, Iterator
from urllib.parse import quote_plus

from autoapply.config import POSTED_WITHIN_SECONDS
from autoapply.search.base import BaseSearcher, BotChallengeDetected, RawJob, is_bot_challenge

if TYPE_CHECKING:
    from autoapply.config import SearchCriteria

logger = logging.getLogger(__name__)

GUEST_SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
GUEST_DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
PAGE_SIZE = 10

MIN_SEARCH_GAP_SECONDS = 8
MAX_SEARCH_GAP_SECONDS = 20
MIN_DETAIL_GAP_SECONDS = 3
MAX_DETAIL_GAP_SECONDS = 8


# Coverage (2026-10-02). The original paged ONE title/location combo until
# 100 results — counting jobs already seen — so both live runs only ever
# searched "AI Engineer" in Singapore; the other 7 combos (ML Engineer,
# Backend, Full-Stack, Remote) were never reached. And every seen job still
# cost a description request before the loop's dedup check. Now each combo
# gets a bounded share, seen jobs are skipped BEFORE any request and don't
# count, and the starting combo rotates per cycle.
MAX_PAGES_PER_COMBO = 3       # 30 listings per title/location per cycle
MAX_NEW_PER_COMBO = 10        # then move on to the next combo
REMOTE_WORK_TYPE = "2"        # LinkedIn f_WT: 1 on-site, 2 remote, 3 hybrid


def search_location(location: str, all_locations) -> tuple[str, bool]:
    """("Singapore", remote?) for one configured location. "Remote" means
    LinkedIn's remote filter applied to the owner's real location — searching
    for a place literally called "Remote" returns noise."""
    if location.strip().lower() != "remote":
        return location, False
    base = next((l for l in all_locations if l.strip().lower() != "remote"), "Worldwide")
    return base, True


class LinkedInSearcher(BaseSearcher):
    """Search LinkedIn jobs via the guest jobs API."""

    def __init__(self) -> None:
        self._cycle = 0  # rotates which combo goes first

    def search(self, criteria: SearchCriteria, page=None, is_seen=None) -> Iterator[RawJob]:
        """Yield NEW jobs across every title x location combo. `is_seen(
        external_id) -> bool` (from the bot loop: already recorded, or
        filtered earlier this run) is checked before a job's description is
        fetched; seen jobs cost nothing and count toward nothing."""
        if page is None:
            logger.warning("LinkedInSearcher requires a Playwright page")
            return
        is_seen = is_seen or (lambda external_id: False)
        max_new = getattr(criteria, "max_results_per_search", 100)
        combos = [(t, l) for t in criteria.job_titles for l in criteria.locations]
        if not combos:
            return
        offset = self._cycle % len(combos)
        self._cycle += 1
        combos = combos[offset:] + combos[:offset]

        found = 0
        for i, (title, location) in enumerate(combos):
            if found >= max_new:
                return
            if i:
                time.sleep(random.uniform(MIN_SEARCH_GAP_SECONDS, MAX_SEARCH_GAP_SECONDS))
            try:
                for raw_job in self._search_combo(page, title, location, criteria, is_seen=is_seen,
                                                  remaining=min(MAX_NEW_PER_COMBO, max_new - found)):
                    found += 1
                    yield raw_job
            except BotChallengeDetected:
                logger.warning("LinkedIn: blocked by a bot-detection challenge page — "
                               "stopping this cycle's LinkedIn searches.")
                return
            except Exception as e:
                logger.error("LinkedIn search failed for '%s' in '%s': %s", title, location, e)

    def _search_combo(self, page, title: str, location: str, criteria, is_seen=None,
                      remaining: int = MAX_NEW_PER_COMBO) -> Iterator[RawJob]:
        is_seen = is_seen or (lambda external_id: False)
        where, remote = search_location(location, criteria.locations)
        remote = remote or getattr(criteria, "remote_only", False)
        found = seen = 0
        for page_num in range(MAX_PAGES_PER_COMBO):
            if found >= remaining:
                break
            if page_num:
                time.sleep(random.uniform(2, 5))
            start = page_num * PAGE_SIZE
            url = (f"{GUEST_SEARCH_URL}?keywords={quote_plus(title)}"
                   f"&location={quote_plus(where)}&sortBy=DD&start={start}")
            if remote:
                url += f"&f_WT={REMOTE_WORK_TYPE}"
            posted = getattr(criteria, "posted_within", "any")
            if posted in POSTED_WITHIN_SECONDS:
                url += f"&f_TPR=r{POSTED_WITHIN_SECONDS[posted]}"
            easy_apply = getattr(criteria, "easy_apply_only", True)
            if easy_apply:
                url += "&f_AL=true"  # LinkedIn's "Easy Apply" filter

            logger.info("LinkedIn: searching '%s' in '%s'%s%s%s (start=%d)",
                        title, where, " [remote]" if remote else "",
                        f" [posted: last {posted}]" if posted in POSTED_WITHIN_SECONDS else "",
                        " [easy apply]" if easy_apply else "", start)
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)

            if "login" in page.url or "authwall" in page.url:
                logger.warning("LinkedIn requires login. Please log in via the browser "
                               "and restart the bot.")
                return
            if is_bot_challenge(page):
                raise BotChallengeDetected(f"LinkedIn challenge page at {page.url}")

            drafts = self._collect_page_drafts(page)
            if not drafts:
                break
            page_seen = 0
            for draft in drafts:
                if found >= remaining:
                    break
                if is_seen(f"linkedin-{draft['job_id']}"):
                    seen += 1
                    page_seen += 1
                    continue
                raw_job = self._hydrate_job(page, draft)
                if raw_job:
                    found += 1
                    yield raw_job
            if page_seen == len(drafts):
                # Newest first (sortBy=DD): once a whole page is already
                # seen, the next pages are older still — stop paging.
                logger.info("LinkedIn: every job on page %d of '%s' in '%s' was already seen — "
                            "not fetching older pages", page_num + 1, title, where)
                break
        logger.info("LinkedIn: '%s' in '%s'%s — %d new, %d already seen",
                    title, where, " [remote]" if remote else "", found, seen)

    def _collect_page_drafts(self, page) -> list[dict]:
        """Extract every field available on the RESULTS page itself (title,
        company, location, salary, apply link, job id) — done in one pass
        while these elements are still attached, since fetching each job's
        description (`_hydrate_job`) navigates `page` away from this results
        listing and would invalidate any element handles kept across that."""
        drafts: list[dict] = []
        for card in page.query_selector_all("li"):
            base = card.query_selector(".base-card")
            if not base:
                continue
            entity_urn = base.get_attribute("data-entity-urn") or ""
            job_id = entity_urn.split(":")[-1] if entity_urn else None
            if not job_id or not job_id.isdigit():
                continue

            link_el = card.query_selector("a.base-card__full-link")
            href = link_el.get_attribute("href") if link_el else None
            if not href:
                continue

            title_el = card.query_selector("h3, .base-search-card__title")
            title = title_el.inner_text().strip() if title_el else None
            if not title:
                continue

            company_el = card.query_selector(
                "h4, .base-search-card__subtitle, a.hidden-nested-link"
            )
            company = company_el.inner_text().strip() if company_el else "Unknown"

            loc_el = card.query_selector(".job-search-card__location")
            location_text = loc_el.inner_text().strip() if loc_el else ""

            salary_el = card.query_selector(".job-search-card__salary-info")
            salary = salary_el.inner_text().strip() if salary_el else None

            drafts.append({
                "job_id": job_id,
                # Canonical www URL, NOT the guest API's href: that points at a
                # country subdomain (sg.linkedin.com/...), while the session
                # cookie (li_at) is scoped to .www.linkedin.com — Easy Apply on
                # the subdomain can render logged-out. `href` is only used to
                # confirm the card is a real job link.
                "href": f"https://www.linkedin.com/jobs/view/{job_id}/",
                "title": title,
                "company": company,
                "location": location_text,
                "salary": salary,
            })
        return drafts

    def _hydrate_job(self, page, draft: dict) -> RawJob | None:
        """Fetch the full description for one draft via the guest detail
        endpoint. Paced independently of the search-page requests — this is
        one extra request per job actually found, not per raw hit, so it
        adds real but bounded traffic."""
        time.sleep(random.uniform(MIN_DETAIL_GAP_SECONDS, MAX_DETAIL_GAP_SECONDS))
        description = ""
        try:
            page.goto(
                GUEST_DETAIL_URL.format(job_id=draft["job_id"]),
                wait_until="domcontentloaded", timeout=20000,
            )
            time.sleep(1.5)
            if is_bot_challenge(page):
                raise BotChallengeDetected(f"LinkedIn challenge page at {page.url}")
            desc_el = page.query_selector(
                ".description__text, .show-more-less-html__markup, section.description"
            )
            if desc_el:
                description = desc_el.inner_text().strip()
        except BotChallengeDetected:
            raise
        except Exception as e:
            logger.debug("LinkedIn: failed to fetch description for job %s: %s", draft["job_id"], e)

        return RawJob(
            title=draft["title"],
            company=draft["company"],
            location=draft["location"],
            salary=draft["salary"],
            description=description,
            apply_url=draft["href"],
            platform="linkedin",
            external_id=f"linkedin-{draft['job_id']}",
            posted_at=None,
        )
