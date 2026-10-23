"""Upcoming earnings dates, so overnight holds don't run into a report (HANDOVER Section 11, V14).

Source: Alpha Vantage EARNINGS_CALENDAR (free, 25 calls/day). One call returns every US symbol for the
next 3 months as CSV; it is fetched at most once per NY day and cached in Mongo, so the hourly child
processes share one call. If the API fails, the latest cache up to MAX_CACHE_AGE days old is used;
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
        error = "ALPHAVANTAGE_API_KEY is not set"
        if api_key:
            try:
                rows = fetch_calendar(api_key)
                db.cache.update_one({"_id": CACHE_ID}, {"$set": {"fetched_day": f"{today}", "rows": rows}}, upsert=True)
                return cls(rows), None
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"[:200]
        if cached_ok and today - date.fromisoformat(cached["fetched_day"]) <= MAX_CACHE_AGE:
            return cls(cached["rows"]), None
        return cls(None), f"Earnings calendar unavailable ({error}); trading without the earnings filter."
