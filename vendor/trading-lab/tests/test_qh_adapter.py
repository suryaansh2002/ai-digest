from datetime import datetime

import pandas as pd

from lab.config import NY
from lab.qh_adapter import bars_to_kline, session_schedule, to_session_bars


def _raw_30min(day: str, start="04:00", end="19:30"):
    """30-min bars incl. extended hours, bar-start index; close = minutes since midnight."""
    idx = pd.date_range(f"{day} {start}", f"{day} {end}", freq="30min", tz=NY)
    mins = idx.hour * 60 + idx.minute
    return pd.DataFrame({"open": mins, "high": mins + 1, "low": mins - 1, "close": mins + 0.5, "volume": 100}, index=idx)


def _sched(day):
    d = datetime.fromisoformat(day).replace(tzinfo=NY)
    return session_schedule(d, d)


def test_session_aligned_rth_bars_full_day():
    raw = _raw_30min("2026-10-16")
    bars = to_session_bars(raw, _sched("2026-10-16"), datetime(2026, 10, 16, 20, 0, tzinfo=NY))
    assert [ts.strftime("%H:%M") for ts in bars.index] == ["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]
    first = bars.iloc[0]
    assert first["open"] == 570 and first["close"] == 600.5 and first["volume"] == 200   # 09:30 + 10:00 sub-bars
    assert bars.iloc[-1]["bar_end"] == datetime(2026, 10, 16, 16, 0, tzinfo=NY)      # half bar ends at close


def test_in_progress_bar_dropped():
    raw = _raw_30min("2026-10-16", end="10:30")   # sub-bars published up to the 10:30 one (in progress)
    bars = to_session_bars(raw, _sched("2026-10-16"), datetime(2026, 10, 16, 10, 31, tzinfo=NY))
    assert [ts.strftime("%H:%M") for ts in bars.index] == ["09:30"]


def test_partially_published_final_bar_dropped():
    raw = _raw_30min("2026-10-16", end="09:30")   # 10:00 sub-bar not yet published at 10:31
    bars = to_session_bars(raw, _sched("2026-10-16"), datetime(2026, 10, 16, 10, 31, tzinfo=NY))
    assert bars.empty


def test_early_close_day_and_holiday():
    raw = pd.concat([_raw_30min("2026-11-25"), _raw_30min("2026-11-26"), _raw_30min("2026-11-27")])
    start, end = datetime(2026, 11, 25, tzinfo=NY), datetime(2026, 11, 27, tzinfo=NY)
    bars = to_session_bars(raw, session_schedule(start, end), datetime(2026, 11, 27, 18, 0, tzinfo=NY))
    days = {ts.date().isoformat() for ts in bars.index}
    assert "2026-11-26" not in days                                   # Thanksgiving
    fri = bars[[ts.date().isoformat() == "2026-11-27" for ts in bars.index]]
    assert [ts.strftime("%H:%M") for ts in fri.index] == ["09:30", "10:30", "11:30", "12:30"]
    assert fri.iloc[-1]["bar_end"] == datetime(2026, 11, 27, 13, 0, tzinfo=NY)


def test_kline_matches_quantharness_shape():
    raw = _raw_30min("2026-10-16")
    bars = to_session_bars(raw, _sched("2026-10-16"), datetime(2026, 10, 16, 20, 0, tzinfo=NY))
    k = bars_to_kline(bars)
    assert list(k) == ["Datetime", "Open", "High", "Low", "Close"]
    assert k["Datetime"][0] == "2026-10-16 09:30:00"
    assert all(len(v) == len(bars) for v in k.values())
    assert all(isinstance(x, float) for x in k["Close"])

