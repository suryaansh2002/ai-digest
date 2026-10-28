"""The only module that imports QuantHarness: bars in, typed Decision out.

- fetch_bars(): session-aligned 60-min RTH bars from Alpaca (IEX by default), in-progress bar
  dropped (operator decision, verification.md A6).
- bars_to_kline(): the exact kline_data shape QuantHarness's web UI builds (V6).
- QHAdapter.decide(): renders both charts with QuantHarness's own static_util, runs the graph
  built from SetGraph with our router as the LLM (A2), parses strictly and computes levels.
  It never raises; any failure is a NONE decision with the error in `raw`.
"""

from __future__ import annotations

import base64
import contextlib
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from lab.config import NY, ROOT
from lab.decision import Decision, compute_long_levels, parse_final_decision

QH_DIR = Path(os.environ.get("TRADING_QH_DIR") or ROOT / "vendor" / "QuantHarness")
BAR_MINUTES = 60
SUB_BAR_MINUTES = 30
LOOKBACK_DAYS = 21  # calendar days of 30-min bars to fetch; ~14 sessions covers 45+ hourly bars


_DPI_CAP: list[float] = []


def cap_chart_dpi(max_dpi: float | None) -> None:
    """Cap matplotlib savefig DPI for QuantHarness's charts without editing upstream code.

    static_util renders the pattern chart at dpi=600 (5751x3518 px), which peaks at ~570 MB RSS:
    more than a 512 MB Render instance. At 150 dpi it is 1436x878 and peaks at ~250 MB; the model's
    server downsamples images anyway (token count was identical at both sizes). Applied once per process.
    """
    if not max_dpi or _DPI_CAP:
        return
    import matplotlib.figure as mfig

    _DPI_CAP.append(float(max_dpi))
    original = mfig.Figure.savefig

    def savefig(self, *args, **kwargs):
        if kwargs.get("dpi") and kwargs["dpi"] > _DPI_CAP[0]:
            kwargs["dpi"] = _DPI_CAP[0]
        return original(self, *args, **kwargs)

    mfig.Figure.savefig = savefig


def _import_quantharness():
    """QuantHarness is flat modules (`from default_config import ...`), so it needs sys.path."""
    os.environ.setdefault("MPLBACKEND", "Agg")
    if str(QH_DIR) not in sys.path:
        sys.path.insert(0, str(QH_DIR))
    import graph_setup  # noqa: F401
    import graph_util  # noqa: F401
    import static_util  # noqa: F401

    return graph_setup, graph_util, static_util


# ------------------------------------------------------------------------------------------ bars
def session_schedule(start: datetime, end: datetime) -> pd.DataFrame:
    import pandas_market_calendars as mcal

    sched = mcal.get_calendar("NYSE").schedule(start_date=start.date(), end_date=end.date())
    return sched[["market_open", "market_close"]].apply(lambda col: col.dt.tz_convert(NY))


def to_session_bars(raw: pd.DataFrame, schedule: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Aggregate sub-hour bars (bar-start index, NY tz) into 60-min bars anchored at each session's open.

    Keeps only regular-session data, so early closes give a short final bar. A bar is kept only if it
    has fully closed: min(start + 60 min, session close) <= now. Index = bar START; `bar_end` column
    holds when it closed.
    """
    frames = []
    for _, sess in schedule.iterrows():
        open_, close_ = sess["market_open"], sess["market_close"]
        day = raw[(raw.index >= open_) & (raw.index < close_)]
        if day.empty:
            continue
        bucket = open_ + ((day.index - open_) // pd.Timedelta(minutes=BAR_MINUTES)) * pd.Timedelta(minutes=BAR_MINUTES)
        agg = day.groupby(bucket).agg(
            open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"), volume=("volume", "sum")
        )
        agg["last_sub"] = pd.Series(day.index, index=day.index).groupby(bucket).max()
        agg["bar_end"] = [min(ts + pd.Timedelta(minutes=BAR_MINUTES), close_) for ts in agg.index]
        frames.append(agg)
    if not frames:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume", "bar_end"]).rename_axis("timestamp")
    bars = pd.concat(frames).sort_index()
    bars = bars[bars["bar_end"] <= now]
    # If the newest sub-bar hasn't been published yet, the final hour is only partly built: drop it.
    if len(bars) and bars["last_sub"].iloc[-1] + pd.Timedelta(minutes=SUB_BAR_MINUTES) < bars["bar_end"].iloc[-1]:
        bars = bars.iloc[:-1]
    bars = bars.drop(columns="last_sub")
    bars.index.name = "timestamp"
    return bars


def fetch_bars(ticker: str, n_bars: int, *, feed: str = "iex", now: datetime | None = None, client: Any = None) -> pd.DataFrame:
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

    now = now or datetime.now(NY)
    if client is None:
        from alpaca.data.historical import StockHistoricalDataClient

        from lab.config import require_paper_env, with_http_timeout

        client = with_http_timeout(StockHistoricalDataClient(*require_paper_env()))
    start = now - timedelta(days=LOOKBACK_DAYS)
    request = StockBarsRequest(
        symbol_or_symbols=ticker, timeframe=TimeFrame(SUB_BAR_MINUTES, TimeFrameUnit.Minute), start=start, end=now,
        adjustment=Adjustment.ALL, feed=DataFeed(feed),
    )
    raw = client.get_stock_bars(request).df
    if raw.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume", "bar_end"]).rename_axis("timestamp")
    raw = raw.xs(ticker, level="symbol").tz_convert(NY)
    return to_session_bars(raw, session_schedule(start, now), now).tail(n_bars)


def bars_to_kline(bars: pd.DataFrame) -> dict:
    """QuantHarness kline_data: dict of lists, naive NY-local bar-start strings, no Volume (V6)."""
    return {
        "Datetime": [ts.strftime("%Y-%m-%d %H:%M:%S") for ts in bars.index],
        "Open": [float(x) for x in bars["open"]],
        "High": [float(x) for x in bars["high"]],
        "Low": [float(x) for x in bars["low"]],
        "Close": [float(x) for x in bars["close"]],
    }


@contextlib.contextmanager
def _in_dir(path: Path):
    # static_util writes kline_chart.png / trend_graph.png / record.csv to the CWD (V11).
    prev = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(prev)


# ------------------------------------------------------------------------------------------ adapter
class QHAdapter:
    def __init__(self, cfg: Any, router: Any, *, charts_dir: Path | None = None):
        cap_chart_dpi(getattr(cfg.qh, "chart_max_dpi", None))
        graph_setup, graph_util, static_util = _import_quantharness()
        self.cfg = cfg
        self.router = router
        self.static_util = static_util
        self.graph = graph_setup.SetGraph(router, router, graph_util.TechnicalTools()).set_graph()
        self.charts_dir = charts_dir
        self._workdir = Path(tempfile.mkdtemp(prefix="qh_"))

    def render_charts(self, kline: dict) -> tuple[str, str]:
        with _in_dir(self._workdir):
            pattern = self.static_util.generate_kline_image(kline)["pattern_image"]
            trend = self.static_util.generate_trend_image(kline)["trend_image"]
        return pattern, trend

    def decide(self, ticker: str, bars: pd.DataFrame) -> Decision:
        n = int(self.cfg.run.bars)
        window = bars.tail(n)
        ts = window["bar_end"].iloc[-1].to_pydatetime() if len(window) else datetime.now(NY)
        entry = float(window["close"].iloc[-1]) if len(window) else None
        first_record = len(self.router.records)

        def none(raw: str, rationale: str = "") -> Decision:
            return Decision(ticker, ts, "NONE", entry, None, None, None, rationale, self._served_model(first_record), raw)

        if len(window) < n:
            return none(f"insufficient bars: {len(window)} < {n}")
        try:
            kline = bars_to_kline(window)
            pattern_b64, trend_b64 = self.render_charts(kline)
            self._save_charts(ticker, ts, pattern_b64, trend_b64)
            state = {
                "kline_data": kline, "analysis_results": None, "messages": [],
                "time_frame": self.cfg.qh.time_frame_label, "stock_name": ticker,
                "pattern_image": pattern_b64, "trend_image": trend_b64,
            }
            final = self.graph.invoke(state)
        except Exception as exc:  # LLMUnavailable, QuantHarness "Max retries exceeded", render errors...
            return none(f"error: {type(exc).__name__}: {str(exc)[:500]}")

        raw = final.get("final_trade_decision") or ""
        raw = raw if isinstance(raw, str) else str(raw)
        reports = {k: final.get(k, "") for k in ("indicator_report", "pattern_report", "trend_report")}
        parsed = parse_final_decision(raw)
        model = self._served_model(first_record)
        if not parsed.ok:
            d = none(raw, f"parse failed: {parsed.error}")
            d.reports = reports
            return d

        stop = tp = None
        if parsed.direction == "LONG":
            r = self.cfg.risk
            levels = compute_long_levels(
                entry, window, parsed.risk_reward, atr_period=r.stop_atr_period, atr_mult=r.stop_atr_mult,
                min_pct=r.stop_min_pct, max_pct=r.stop_max_pct,
            )
            if levels is None:
                d = none(raw, "could not compute stop (ATR unavailable)")
                d.reports = reports
                return d
            stop, tp = levels
        return Decision(
            ticker, ts, parsed.direction, entry, tp, stop, parsed.risk_reward, parsed.rationale, model, raw,
            parse_ok=True, reports=reports,
        )

    def _served_model(self, first_record: int) -> str:
        models = sorted({r.model for r in self.router.records[first_record:] if r.status == "ok"})
        return models[0] if len(models) == 1 else ("mixed:" + ",".join(models) if models else "none")

    def _save_charts(self, ticker: str, ts: datetime, pattern_b64: str, trend_b64: str) -> None:
        if not self.charts_dir:
            return
        self.charts_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{ticker}_{ts:%Y%m%d_%H%M}"
        (self.charts_dir / f"{stem}_pattern.png").write_bytes(base64.b64decode(pattern_b64))
        (self.charts_dir / f"{stem}_trend.png").write_bytes(base64.b64decode(trend_b64))


def expected_last_bar_end(now: datetime, schedule: pd.DataFrame | None = None) -> datetime | None:
    """End time of the newest session-aligned 60-min bar that should be complete at `now`.

    At 09:31 that is the previous session's close; mid-session it is the last :30 boundary.
    Used by the stale-data guard instead of wall-clock age, which would misfire overnight/weekends.
    """
    if schedule is None:
        schedule = session_schedule(now - timedelta(days=10), now)
    latest = None
    for _, sess in schedule.iterrows():
        open_, close_ = sess["market_open"], sess["market_close"]
        if open_ >= now:
            continue
        end = open_ + pd.Timedelta(minutes=BAR_MINUTES)
        while end - pd.Timedelta(minutes=BAR_MINUTES) < close_:
            capped = min(end, close_)
            if capped <= now:
                latest = capped.to_pydatetime()
            end += pd.Timedelta(minutes=BAR_MINUTES)
    return latest
