from datetime import date, datetime

import mongomock
import pytest

from lab import earnings as E
from lab.config import NY
from lab.earnings import EarningsCalendar, Report, parse_calendar, sessions_until

HEADER = "symbol,name,reportDate,fiscalDateEnding,estimate,currency,timeOfTheDay\n"
FILLER = "".join(f"Z{i:03d},FILLER,2026-12-01,2026-09-30,,USD,\n" for i in range(120))   # a real calendar is ~4,400 rows
CSV = HEADER + """MSFT,MICROSOFT,2026-10-28,2026-09-30,4.71,USD,post-market
XOM,EXXON,2026-10-30,2026-09-30,3.93,USD,pre-market
XOM,EXXON,2027-01-29,2026-12-31,,USD,pre-market
AAPL,APPLE,2026-11-02,2026-09-30,2.0,USD,
""" + FILLER


def test_parse_keeps_earliest_and_rejects_error_payloads():
    rows = {r[0]: r for r in parse_calendar(CSV)}
    assert rows["XOM"] == ["XOM", "2026-10-30", "pre-market"] and rows["AAPL"][2] == ""
    with pytest.raises(RuntimeError):
        parse_calendar('{"Information": "rate limit"}')
    # Seen in production 2026-10-22: the CSV header followed by a notice split one character per field.
    with pytest.raises(RuntimeError):
        parse_calendar(HEADER + ",".join("Information: rate limit reached") + "\n")
    with pytest.raises(RuntimeError):
        parse_calendar(HEADER)                                          # header only


def test_bad_cached_rows_are_ignored_and_refetched(monkeypatch):
    db = mongomock.MongoClient().db
    db.cache.insert_one({"_id": E.CACHE_ID, "fetched_day": "2026-10-22", "rows": [["I", "f", "a"]]})
    assert EarningsCalendar([["I", "f", "a"], ["MSFT", "2026-10-28", "post-market"]]).reports.keys() == {"MSFT"}
    monkeypatch.setattr(E, "fetch_calendar", lambda key: parse_calendar(CSV))
    monkeypatch.setattr(E, "fetch_nasdaq", lambda today: [])
    cal, problem = EarningsCalendar.load(db, date(2026, 10, 22), "k")     # same day, but junk: refetch
    assert problem is None and cal.next_report("MSFT", date(2026, 10, 22))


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
    def no_nasdaq(today):
        raise RuntimeError("nasdaq down")
    monkeypatch.setattr(E, "fetch_nasdaq", no_nasdaq)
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
    assert "ALPHAVANTAGE_API_KEY" in problem and "nasdaq down" in problem


def test_nasdaq_fallback_when_alphavantage_throttled(monkeypatch):
    db = mongomock.MongoClient().db
    def throttled(key):
        return parse_calendar(HEADER + ",".join("Information: rate limit") + "\n")
    monkeypatch.setattr(E, "fetch_calendar", throttled)
    monkeypatch.setattr(E, "fetch_nasdaq", lambda today: parse_calendar(CSV))
    cal, problem = EarningsCalendar.load(db, date(2026, 10, 23), "k")
    assert problem is None and cal.next_report("MSFT", date(2026, 10, 23)).when == "post-market"
    doc = db.cache.find_one({"_id": E.CACHE_ID})
    assert doc["source"] == "nasdaq" and "alphavantage" in doc["errors"][0]


def test_fetch_nasdaq_parses_rows(monkeypatch):
    import httpx

    def handler(request):
        d = request.url.params["date"]
        rows = [{"symbol": "MSFT", "time": "time-after-hours"}] if d == "2026-10-28" else []
        rows += [{"symbol": f"Z{d[-2:]}{i:02d}", "time": "time-not-supplied"} for i in range(10)]
        return httpx.Response(200, json={"data": {"rows": rows}})

    real = httpx.Client
    monkeypatch.setattr(E.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    rows = {r[0]: r for r in E.fetch_nasdaq(date(2026, 10, 23))}
    assert rows["MSFT"] == ["MSFT", "2026-10-28", "post-market"]
    assert all(date.fromisoformat(r[1]).weekday() < 5 for r in rows.values())
