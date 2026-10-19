"""A/B: nemotron with reasoning ("thinking") off vs on, on identical bar windows.

A month of paper trading cannot measure edge, so this measures what can be checked per decision:
  - grounding (indicator): does the Indicator report quote the real last RSI(14) (within 1.0)?
  - grounding (trend): does the Trend report's direction match the sign of the drawn close-based
    trendlines' slope (QuantHarness's own fit_trendlines_single)?
  - self-consistency: share of repeats agreeing with the majority direction per ticker
  - cost: latency, output tokens, LLM calls, parse rate

Usage:
    python scripts/eval_thinking.py --mode off   # and in another shell: --mode on
    python scripts/eval_thinking.py --summarize data/eval_thinking/<run_off> data/eval_thinking/<run_on>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from statistics import mean, median

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lab.config import NY, ROOT, load_config, load_env, require_paper_env  # noqa: E402
from lab.llm_router import LLMRouter, ProviderConfig  # noqa: E402
from lab.qh_adapter import QHAdapter, _import_quantharness, bars_to_kline, fetch_bars  # noqa: E402

DEFAULT_TICKERS = ["SPY", "QQQ", "AAPL", "NVDA", "JPM"]
FLAT_SLOPE_PCT = 0.02  # |slope| below 0.02% of price per bar counts as sideways

RSI_CITE = re.compile(r"RSI[^0-9\n]{0,40}?(\d{1,3}(?:\.\d+)?)", re.IGNORECASE)
TREND_WORDS = {
    "upward": re.compile(r"\b(upward|uptrend|bullish|ascending)\b", re.I),
    "downward": re.compile(r"\b(downward|downtrend|bearish|descending)\b", re.I),
    "sideways": re.compile(r"\b(sideways|consolidat\w*|range-bound|ranging)\b", re.I),
}


def actual_rsi(kline: dict) -> float:
    import talib

    return float(np.round(talib.RSI(np.asarray(kline["Close"], dtype=float), timeperiod=14)[-1], 2))


def actual_trend(kline: dict, graph_util) -> str:
    import pandas as pd

    close = pd.Series(kline["Close"][-50:])
    (s_slope, _), (r_slope, _) = graph_util.fit_trendlines_single(close)
    pct = (s_slope + r_slope) / 2 / close.iloc[-1] * 100
    return "upward" if pct > FLAT_SLOPE_PCT else "downward" if pct < -FLAT_SLOPE_PCT else "sideways"


def report_trend(text: str) -> str | None:
    """Direction named in the report's prediction; first explicit keyword after 'predict'/'trend:' wins."""
    tail = re.split(r"predict\w*|short-term trend", text, maxsplit=1, flags=re.I)
    scope = tail[1] if len(tail) > 1 else text
    hits = {k: (m.start() if (m := rx.search(scope)) else None) for k, rx in TREND_WORDS.items()}
    hits = {k: v for k, v in hits.items() if v is not None}
    return min(hits, key=hits.get) if hits else None


def run(mode: str, tickers: list[str], repeats: int) -> Path:
    load_env()
    cfg = load_config()
    _, graph_util, _ = _import_quantharness()
    from alpaca.data.historical import StockHistoricalDataClient

    base = next(ProviderConfig.from_cfg(p) for p in cfg.llm.providers if p.name == "nvidia")
    pc = replace(base, extra_body={"chat_template_kwargs": {"enable_thinking": mode == "on"}},
                 max_tokens=16384 if mode == "on" else None, timeout_s=300 if mode == "on" else base.timeout_s)
    router = LLMRouter(max_retries=2)
    router.set_providers([(pc, pc.make_client())])
    run_dir = ROOT / "data" / "eval_thinking" / f"{datetime.now(NY):%Y%m%d_%H%M%S}_{mode}"
    run_dir.mkdir(parents=True, exist_ok=True)
    adapter = QHAdapter(cfg, router)
    client = StockHistoricalDataClient(*require_paper_env())

    with open(run_dir / "results.jsonl", "w") as out:
        for ticker in tickers:
            bars = fetch_bars(ticker, int(cfg.run.bars), feed=cfg.run.data_feed, client=client)
            kline = bars_to_kline(bars.tail(int(cfg.run.bars)))
            truth = {"rsi": actual_rsi(kline), "trend": actual_trend(kline, graph_util)}
            for rep in range(repeats):
                first = len(router.records)
                t0 = time.monotonic()
                d = adapter.decide(ticker, bars)
                recs = router.records[first:]
                ind, trd = d.reports.get("indicator_report", "") or "", d.reports.get("trend_report", "") or ""
                cited = [float(x) for x in RSI_CITE.findall(ind) if 0 <= float(x) <= 100]
                row = {
                    "mode": mode, "ticker": ticker, "rep": rep, "direction": d.direction, "parse_ok": d.parse_ok,
                    "seconds": round(time.monotonic() - t0, 1), "calls": len(recs),
                    "errors": sum(r.status != "ok" for r in recs), "out_tok": sum(r.out_tok for r in recs),
                    "rsi_true": truth["rsi"], "rsi_cited": cited[:3],
                    "rsi_grounded": (min(abs(c - truth["rsi"]) for c in cited) <= 1.0) if cited else None,
                    "trend_true": truth["trend"], "trend_report": report_trend(trd),
                    "rationale": d.rationale, "reports": d.reports, "raw": d.raw,
                }
                row["trend_match"] = row["trend_report"] == truth["trend"] if row["trend_report"] else None
                out.write(json.dumps(row, default=str) + "\n")
                out.flush()
                print(f"  [{mode}] {ticker:5s} #{rep} {d.direction:5s} {row['seconds']:6.1f}s out={row['out_tok']:5d} "
                      f"rsi true={truth['rsi']} cited={cited[:2]}  trend true={truth['trend']} report={row['trend_report']}", flush=True)
    return run_dir


def summarize(dirs: list[str]) -> None:
    for d in dirs:
        rows = [json.loads(line) for line in open(Path(d) / "results.jsonl")]
        mode = rows[0]["mode"]
        by_ticker: dict[str, list[str]] = {}
        for r in rows:
            by_ticker.setdefault(r["ticker"], []).append(r["direction"])
        consistency = mean(Counter(v).most_common(1)[0][1] / len(v) for v in by_ticker.values())
        rsi = [r["rsi_grounded"] for r in rows if r["rsi_grounded"] is not None]
        trend = [r["trend_match"] for r in rows if r["trend_match"] is not None]
        print(f"\n== thinking {mode.upper()} ({len(rows)} decisions, {len(by_ticker)} tickers) ==")
        print(f"  parsed            {sum(r['parse_ok'] for r in rows)}/{len(rows)}")
        print(f"  seconds/decision  median {median(r['seconds'] for r in rows):.0f}  mean {mean(r['seconds'] for r in rows):.0f}")
        print(f"  out tokens/dec    mean {mean(r['out_tok'] for r in rows):.0f}   calls/dec {mean(r['calls'] for r in rows):.1f}   errors {sum(r['errors'] for r in rows)}")
        print(f"  RSI grounded      {sum(rsi)}/{len(rsi)} cited  (not cited: {len(rows) - len(rsi)})")
        print(f"  trend matches     {sum(trend)}/{len(trend)} classified")
        print(f"  self-consistency  {consistency:.0%}   directions {dict(Counter(r['direction'] for r in rows))}")
        print("  per ticker        " + "  ".join(f"{t}:{''.join(x[0] for x in v)}" for t, v in by_ticker.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["off", "on"])
    parser.add_argument("--tickers", nargs="+", default=DEFAULT_TICKERS)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--summarize", nargs="+", metavar="RUN_DIR")
    args = parser.parse_args()
    if args.summarize:
        summarize(args.summarize)
        return 0
    if not args.mode:
        parser.error("--mode or --summarize required")
    print(run(args.mode, args.tickers, args.repeats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
