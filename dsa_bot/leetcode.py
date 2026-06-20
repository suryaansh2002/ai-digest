"""LeetCode Problem-of-the-Day fetcher.

Politeness (instructions §LeetCode): send a normal User-Agent and fetch the POTD
**once per SGT day**, caching it for every user's morning message. Direct GraphQL is
preferred; a community proxy is used only as a fallback if the direct call fails.
"""
from __future__ import annotations

from typing import Any

import httpx

from .config import today_str

GRAPHQL_URL = "https://leetcode.com/graphql"
PROXY_DAILY_URL = "https://leetcode-api-pied.vercel.app/daily"
LEETCODE_HOST = "https://leetcode.com"

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

_POTD_QUERY = """
query questionOfToday {
  activeDailyCodingChallengeQuestion {
    date
    link
    question {
      title
      titleSlug
      difficulty
      questionFrontendId
      topicTags { name slug }
    }
  }
}
"""

# Cache: { "date": "YYYY-MM-DD", "data": {...normalized...} }
_cache: dict[str, Any] = {}


def _normalize_from_graphql(node: dict[str, Any]) -> dict[str, Any]:
    q = node["question"]
    rel = node.get("link") or f"/problems/{q['titleSlug']}/"
    return {
        "slug": q["titleSlug"],
        "title": q["title"],
        "link": f"{LEETCODE_HOST}{rel}",
        "difficulty": q.get("difficulty") or "Unknown",
        "topic_tags": [t["name"] for t in (q.get("topicTags") or [])],
        "frontend_id": q.get("questionFrontendId"),
        # LeetCode's own challenge date (UTC). Used to detect a POTD fetched before
        # the daily rolled over (LeetCode resets at 00:00 UTC = 08:00 SGT).
        "date": node.get("date"),
    }


def _normalize_from_proxy(data: dict[str, Any]) -> dict[str, Any]:
    q = data.get("question", data)
    slug = q.get("titleSlug") or q.get("slug")
    rel = data.get("link") or f"/problems/{slug}/"
    link = rel if rel.startswith("http") else f"{LEETCODE_HOST}{rel}"
    return {
        "slug": slug,
        "title": q.get("title"),
        "link": link,
        "difficulty": q.get("difficulty") or "Unknown",
        "topic_tags": [t["name"] for t in (q.get("topicTags") or [])],
        "frontend_id": q.get("questionFrontendId"),
        "date": data.get("date"),
    }


async def _fetch_direct() -> dict[str, Any]:
    headers = {"User-Agent": _USER_AGENT, "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        resp = await client.post(GRAPHQL_URL, json={"query": _POTD_QUERY})
        resp.raise_for_status()
        payload = resp.json()
    node = payload["data"]["activeDailyCodingChallengeQuestion"]
    return _normalize_from_graphql(node)


async def _fetch_proxy() -> dict[str, Any]:
    headers = {"User-Agent": _USER_AGENT}
    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        resp = await client.get(PROXY_DAILY_URL)
        resp.raise_for_status()
        return _normalize_from_proxy(resp.json())


async def get_potd(force: bool = False) -> dict[str, Any]:
    """Return the live LeetCode POTD (normalized).

    The cache is only trusted while the cached problem's own LeetCode ``date`` matches
    the current SGT day. Between 00:00 and 08:00 SGT, LeetCode (which rolls at 00:00
    UTC) still serves *yesterday's* problem; we return it (so an early /today isn't
    empty) but never cache it as today's — so once the daily rolls over the next call
    re-fetches and gets the correct problem instead of a stale, frozen one.
    """
    today = today_str()
    cached = _cache.get("data")
    if not force and cached is not None and _cache.get("date") == today:
        return cached
    try:
        data = await _fetch_direct()
    except Exception:
        # Direct call blocked/failed -> community proxy fallback.
        data = await _fetch_proxy()
    _cache["data"] = data
    # Key freshness on LeetCode's challenge date, NOT the SGT day, so a pre-rollover
    # fetch (date != today) is never served from cache afterwards.
    _cache["date"] = data.get("date")
    return data


def set_cached_potd(data: dict[str, Any], date: str | None = None) -> None:
    """Inject a cached POTD (used by tests; also handy for manual overrides)."""
    _cache["date"] = date or today_str()
    _cache["data"] = data


def clear_cache() -> None:
    _cache.clear()
