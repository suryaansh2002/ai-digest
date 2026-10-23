"""Upcoming earnings dates, so overnight holds don't run into a report (HANDOVER Section 11, V14).

Sources: Alpha Vantage EARNINGS_CALENDAR (free; one call returns every US symbol for 3 months as CSV),
then Nasdaq's public calendar (no key; one call per weekday, NASDAQ_DAYS ahead) as fallback, because
Alpha Vantage answers requests from Render's shared egress IPs with a rate-limit notice. Fetched at most
once per NY day (the service prefetches at 08:00 ET) and cached in Mongo for the hourly child processes. If the API fails, the latest cache up to MAX_CACHE_AGE days old is used;
past that, the trader runs without earnings data and raises a warning (fail open: this is a gap-risk
filter, not a safety interlock; stops still apply).

"Event session" = the last regular session that closes before the report: the report date itself for
post-market reports, the trading day before for pre-market or unspecified times (conservative).
Weekends are skipped; exchange holidays are not (a report the day after a holiday is treated one
session early, which is the safe direction).
"""

from __future__ import annotations

import csv
import io
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import httpx

URL = "https://www.alphavantage.co/query"
NASDAQ_URL = "https://api.nasdaq.com/api/calendar/earnings"
NASDAQ_HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36", "Accept": "application/json"}
NASDAQ_TIME = {"time-pre-market": "pre-market", "time-after-hours": "post-market"}
NASDAQ_DAYS = 21
MAX_CACHE_AGE = timedelta(days=7)
CACHE_ID = "earnings_calendar"
MIN_ROWS = 100              # the 3-month US calendar has ~4,400 symbols; far fewer means a bad response
_SYMBOL = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")


@dataclass(frozen=True)
class Report:
    ticker: str
    date: date
    when: str            # "pre-market" | "post-market" | ""

    @property
    def event_session(self) -> date:
        return self.date if self.when == "post-market" else prev_weekday(self.date)


def prev_weekday(d: date) -> date:
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def sessions_until(today: date, d: date) -> int:
    """Weekdays from today to d: 0 if d is today, negative if d is past."""
    if d < today:
        return -sessions_until(d, today)
    n, cur = 0, today
    while cur < d:
        cur += timedelta(days=1)
        n += cur.weekday() < 5
    return n


def parse_calendar(text: str) -> list[list[str]]:
    """CSV -> [[symbol, YYYY-MM-DD, timeOfTheDay], ...], earliest report per symbol."""
    if not text.startswith("symbol,"):
        raise RuntimeError(f"unexpected Alpha Vantage response: {text[:200]!r}")
    best: dict[str, list[str]] = {}
    for row in csv.DictReader(io.StringIO(text)):
        sym, day = (row.get("symbol") or "").strip(), (row.get("reportDate") or "").strip()
        if valid_row([sym, day, ""]) and (sym not in best or day < best[sym][1]):
            best[sym] = [sym, day, (row.get("timeOfTheDay") or "").strip()]
    if len(best) < MIN_ROWS:
        raise RuntimeError(f"earnings calendar has only {len(best)} valid rows: {text[:200]!r}")
    return list(best.values())


def valid_row(row: Any) -> bool:
    if not isinstance(row, (list, tuple)) or len(row) != 3 or not _SYMBOL.match(str(row[0])):
        return False
    try:
        date.fromisoformat(str(row[1]))
    except ValueError:
        return False
    return True


def fetch_calendar(api_key: str, timeout_s: float = 30) -> list[list[str]]:
    r = httpx.get(URL, params={"function": "EARNINGS_CALENDAR", "horizon": "3month", "apikey": api_key}, timeout=timeout_s)
    r.raise_for_status()
    return parse_calendar(r.text)


def fetch_nasdaq(today: date, days: int = NASDAQ_DAYS, timeout_s: float = 20) -> list[list[str]]:
    best: dict[str, list[str]] = {}
    with httpx.Client(headers=NASDAQ_HEADERS, timeout=timeout_s) as client:
        for i in range(days):
            d = today + timedelta(days=i)
            if d.weekday() >= 5:
                continue
            r = client.get(NASDAQ_URL, params={"date": d.isoformat()})
            r.raise_for_status()
            for row in (r.json().get("data") or {}).get("rows") or []:
                item = [(row.get("symbol") or "").strip().upper(), d.isoformat(), NASDAQ_TIME.get(row.get("time"), "")]
                if valid_row(item) and item[0] not in best:
                    best[item[0]] = item
    if len(best) < MIN_ROWS:
        raise RuntimeError(f"Nasdaq calendar has only {len(best)} valid rows")
    return list(best.values())


class EarningsCalendar:
    def __init__(self, rows: list[list[str]] | None):
        self.available = rows is not None
        self.reports = {r[0]: Report(r[0], date.fromisoformat(r[1]), r[2]) for r in rows or [] if valid_row(r)}

    def next_report(self, ticker: str, today: date) -> Report | None:
        r = self.reports.get(ticker)
        return r if r and r.date >= today else None

    @classmethod
    def load(cls, db: Any, today: date, api_key: str | None = None) -> tuple["EarningsCalendar", str | None]:
        """(calendar, problem). Fetches when the cache isn't from today; problem is set if data is missing/stale."""
        api_key = api_key if api_key is not None else os.environ.get("ALPHAVANTAGE_API_KEY", "").strip()
        cached = db.cache.find_one({"_id": CACHE_ID})
        cached_ok = bool(cached) and sum(valid_row(r) for r in cached.get("rows") or []) >= MIN_ROWS
        if cached_ok and cached.get("fetched_day") == f"{today}":
            return cls(cached["rows"]), None
        errors = [] if api_key else ["alphavantage: ALPHAVANTAGE_API_KEY is not set"]
        sources = ([("alphavantage", lambda: fetch_calendar(api_key))] if api_key else []) + [("nasdaq", lambda: fetch_nasdaq(today))]
        for name, fetch in sources:
            try:
                rows = fetch()
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__}: {exc}"[:160])
                continue
            db.cache.update_one({"_id": CACHE_ID}, {"$set": {"fetched_day": f"{today}", "rows": rows, "source": name,
                                                             "errors": errors}}, upsert=True)
            return cls(rows), None
        error = "; ".join(errors)
        if cached_ok and today - date.fromisoformat(cached["fetched_day"]) <= MAX_CACHE_AGE:
            return cls(cached["rows"]), None
        return cls(None), f"Earnings calendar unavailable ({error}); trading without the earnings filter."
