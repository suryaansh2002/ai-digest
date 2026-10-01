"""Base classes for job search engines. Ported unchanged from the forked
AutoApply's bot/search/base.py."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    from autoapply.config import SearchCriteria


@dataclass
class RawJob:
    """A job listing scraped from a platform, before scoring."""

    title: str
    company: str
    location: str
    salary: str | None
    description: str
    apply_url: str
    platform: str  # "linkedin" | "indeed"
    external_id: str  # Platform-specific ID for deduplication
    posted_at: str | None


class BaseSearcher(ABC):
    """Abstract base for platform-specific job searchers."""

    @abstractmethod
    def search(self, criteria: SearchCriteria, page=None, is_seen=None) -> Iterator[RawJob]:
        """Yield NEW RawJob objects one at a time. `is_seen(external_id)`
        lets the searcher skip known jobs before spending a request on them."""
        ...


# Cloudflare's (and similar) interstitial challenge pages — added 2026-09-26
# after Indeed's Cloudflare check silently returned zero job cards for every
# single search, logged identically to a legitimate empty result. Checking
# for this explicitly means a searcher can log "blocked", not "0 results",
# and stop burning the rest of a cycle's combos against a wall that will
# just block them too.
_CHALLENGE_MARKERS = (
    "additional verification required",
    "checking your browser",
    "just a moment",
    "verify you are human",
    "attention required",  # Cloudflare's generic block-page title
)


class BotChallengeDetected(Exception):
    """Raised by a searcher when it hits a Cloudflare-style interstitial
    instead of real content. Callers should stop trying further
    title/location combos for this cycle rather than burning all of them
    against the same wall — see search()'s use in indeed.py/linkedin.py."""


def is_bot_challenge(page) -> bool:
    """True if the current page looks like a Cloudflare/bot-check
    interstitial rather than real site content."""
    try:
        title = (page.title() or "").lower()
    except Exception:
        title = ""
    if any(marker in title for marker in _CHALLENGE_MARKERS):
        return True

    try:
        body_text = (page.inner_text("body") or "")[:2000].lower()
    except Exception:
        body_text = ""
    if any(marker in body_text for marker in _CHALLENGE_MARKERS):
        return True

    try:
        if page.query_selector("#challenge-running, .cf-browser-verification, [id^='cf-chl']"):
            return True
    except Exception:
        pass

    return False
