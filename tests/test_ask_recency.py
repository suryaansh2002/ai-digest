"""/ask candidate selection (2026-10-13): default to the last ASK_RECENT_DAYS unless
the question names a month or a year, and date every context line. Keyword search
sorted by score alone kept answering "what's new with X" from months-old items.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.digest import pipeline as P

NOW = datetime(2026, 10, 13, 7, 0, tzinfo=timezone.utc)


def test_default_filter_is_the_last_two_weeks():
    assert P._ask_recency_filter("what's new with gpt-5 agents", NOW) == {
        "fetched_at": {"$gte": NOW - timedelta(days=P.ASK_RECENT_DAYS)}
    }


@pytest.mark.parametrize("q", [
    "what happened in September?",
    "best papers of 2025",
    "releases in march 2026",
    "Sept roundup of open models",
    "anything from 2024-11?",
])
def test_a_dated_question_searches_the_whole_archive(q):
    assert P._ask_recency_filter(q, NOW) == {}


@pytest.mark.parametrize("q", [
    "did anthropic ship 5 models",
    "top 10 inference tools",
    "gpt-5.1 release notes",
    "v3 vs v3.1",
])
def test_numbers_that_are_not_years_keep_the_filter(q):
    assert "fetched_at" in P._ask_recency_filter(q, NOW)


def test_filter_uses_wall_clock_when_now_is_omitted():
    f = P._ask_recency_filter("latest on vllm")
    assert (datetime.now(timezone.utc) - f["fetched_at"]["$gte"]).days == P.ASK_RECENT_DAYS


def test_context_date_prefers_published_then_fetched_at():
    pub = datetime(2026, 10, 1, tzinfo=timezone.utc)
    fetched = datetime(2026, 10, 3, tzinfo=timezone.utc)
    assert P._ask_date({"published": pub, "fetched_at": fetched}) == "2026-10-01"
    assert P._ask_date({"published": None, "fetched_at": fetched}) == "2026-10-03"
    assert P._ask_date({"published": "2026-09-30T10:00:00Z"}) == "2026-09-30"
    assert P._ask_date({}) == ""
