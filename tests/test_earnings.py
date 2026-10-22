from datetime import date, datetime

import mongomock
import pytest

from lab import earnings as E
from lab.config import NY
from lab.earnings import EarningsCalendar, Report, parse_calendar, sessions_until

CSV = """symbol,name,reportDate,fiscalDateEnding,estimate,currency,timeOfTheDay
MSFT,MICROSOFT,2026-10-28,2026-09-30,4.71,USD,post-market
XOM,EXXON,2026-10-30,2026-09-30,3.93,USD,pre-market
XOM,EXXON,2027-01-29,2026-12-31,,USD,pre-market
AAPL,APPLE,2026-11-02,2026-09-30,2.0,USD,
"""


def test_parse_keeps_earliest_and_rejects_error_payloads():
    rows = {r[0]: r for r in parse_calendar(CSV)}
    assert rows["XOM"] == ["XOM", "2026-10-30", "pre-market"] and rows["AAPL"][2] == ""
    with pytest.raises(RuntimeError):
        parse_calendar('{"Information": "rate limit"}')


def test_event_session_and_weekday_counting():
    assert Report("MSFT", date(2026, 10, 28), "post-market").event_session == date(2026, 10, 28)
    assert Report("XOM", date(2026, 10, 30), "pre-market").event_session == date(2026, 10, 29)
    assert Report("AAPL", date(2026, 11, 2), "").event_session == date(2026, 10, 30)     # Monday -> Friday
    assert sessions_until(date(2026, 10, 23), date(2026, 10, 26)) == 1                   # Fri -> Mon
    assert sessions_until(date(2026, 10, 28), date(2026, 10, 28)) == 0
    assert sessions_until(date(2026, 10, 29), date(2026, 10, 28)) == -1


def test_load_caches_per_day_and_falls_back(monkeypatch):
    db = mongomock.MongoClient().db
    calls = []
    monkeypatch.setattr(E, "fetch_calendar", lambda key: calls.append(key) or parse_calendar(CSV))
    cal, problem = EarningsCalendar.load(db, date(2026, 10, 22), "k")
    assert problem is None and cal.next_report("MSFT", date(2026, 10, 22)).date == date(2026, 10, 28)
    EarningsCalendar.load(db, date(2026, 10, 22), "k")
    assert len(calls) == 1                                       # one API call per day

    def boom(key):
        raise RuntimeError("down")
    monkeypatch.setattr(E, "fetch_calendar", boom)
    cal, problem = EarningsCalendar.load(db, date(2026, 10, 25), "k")       # 3-day-old cache is fine
    assert problem is None and cal.available
    cal, problem = EarningsCalendar.load(db, date(2026, 11, 5), "k")        # too old: run without, warn
    assert not cal.available and "unavailable" in problem
    cal, problem = EarningsCalendar.load(mongomock.MongoClient().db, date(2026, 10, 22), "")
    assert "ALPHAVANTAGE_API_KEY" in problem
