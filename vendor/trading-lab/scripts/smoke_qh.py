"""Phase 1 smoke test: one QuantHarness decision per watchlist ticker on real Alpaca bars.

Records per decision: direction, levels, latency, LLM calls, tokens, images, serving model.
Writes data/smoke_qh/<run>/decisions.jsonl, calls.jsonl and the charts, then prints a
summary with the projected daily request load. Places no orders.

Usage:
    python scripts/smoke_qh.py [--tickers SPY AAPL] [--provider nvidia]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lab.config import NY, ROOT, load_config, load_env, require_paper_env  # noqa: E402
from lab.llm_router import LLMRouter  # noqa: E402
from lab.qh_adapter import QHAdapter, fetch_bars  # noqa: E402

ITERATIONS_PER_DAY = 7


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tickers", nargs="+")
    parser.add_argument("--provider", action="append", help="restrict the router to these providers")
    args = parser.parse_args()

    load_env()
    cfg = load_config()
    from alpaca.data.historical import StockHistoricalDataClient

    data_client = StockHistoricalDataClient(*require_paper_env())
    run_dir = ROOT / "data" / "smoke_qh" / datetime.now(NY).strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)

    calls_file = open(run_dir / "calls.jsonl", "w")
    router = LLMRouter.from_config(
        cfg.llm, only=args.provider, sink=lambda r: calls_file.write(json.dumps(asdict(r), default=str) + "\n")
    )
    print(f"Providers (priority order): {router.provider_names}")
    adapter = QHAdapter(cfg, router, charts_dir=run_dir / "charts")

    rows = []
    with open(run_dir / "decisions.jsonl", "w") as out:
        for ticker in args.tickers or cfg.watchlist:
            bars = fetch_bars(ticker, int(cfg.run.bars), feed=cfg.run.data_feed, client=data_client)
            first = len(router.records)
            t0 = time.monotonic()
            d = adapter.decide(ticker, bars)
            secs = time.monotonic() - t0
            recs = router.records[first:]
            row = {
                "ticker": ticker, "direction": d.direction, "parse_ok": d.parse_ok, "entry": d.entry,
                "stop": d.stop_loss, "tp": d.take_profit, "rr": d.risk_reward, "model": d.model,
                "bar_close": d.ts.isoformat(), "seconds": round(secs, 1),
                "calls": len(recs), "calls_ok": sum(r.status == "ok" for r in recs),
                "in_tok": sum(r.in_tok for r in recs), "out_tok": sum(r.out_tok for r in recs),
                "images": sum(r.images for r in recs), "providers": sorted({r.provider for r in recs}),
            }
            rows.append(row)
            out.write(json.dumps({**row, "rationale": d.rationale, "raw": d.raw, "reports": d.reports}, default=str) + "\n")
            out.flush()
            levels = f"entry {d.entry:.2f} stop {d.stop_loss} tp {d.take_profit} rr {d.risk_reward}" if d.direction == "LONG" else ""
            print(f"  {ticker:5s} {d.direction:5s} {'ok ' if d.parse_ok else 'BAD'} {secs:6.1f}s  calls={row['calls']:2d} "
                  f"in={row['in_tok']:6d} out={row['out_tok']:5d} img={row['images']}  {levels}")
            if not d.parse_ok:
                print(f"        raw: {d.raw[:200]!r}")
    calls_file.close()

    parsed = [r for r in rows if r["parse_ok"]]
    print(f"\n== Summary ({len(parsed)}/{len(rows)} parsed) ==  results in {run_dir.relative_to(ROOT)}")
    if rows:
        calls = [r["calls"] for r in rows]
        print(f"  calls/decision   mean {mean(calls):.1f}  min {min(calls)}  max {max(calls)}")
        print(f"  seconds/decision mean {mean(r['seconds'] for r in rows):.1f}  total {sum(r['seconds'] for r in rows):.0f}")
        print(f"  tokens/decision  in {mean(r['in_tok'] for r in rows):.0f}  out {mean(r['out_tok'] for r in rows):.0f}")
        per_day = mean(calls) * len(cfg.watchlist) * ITERATIONS_PER_DAY
        print(f"  projected load   {per_day:.0f} calls/day ({len(cfg.watchlist)} tickers x {ITERATIONS_PER_DAY} iterations)")
        print(f"  directions       " + ", ".join(f"{k}={sum(r['direction'] == k for r in rows)}" for k in ("LONG", "SHORT", "NONE")))
        print(f"  headroom         {router.headroom()}")
    return 0 if len(parsed) == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
