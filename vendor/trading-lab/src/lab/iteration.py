"""One trading iteration as a short-lived process: `python -m lab.iteration [--dry-run]`.

The always-on service (lab.service) spawns this hourly. Running the heavy stack (LangGraph agents,
matplotlib charts, TA-Lib) in a child keeps the long-lived web process small, returns the memory to
the OS after every iteration, and means an out-of-memory kill or a crash hits this process, not the
ai-digest server it is co-hosted with. Prints one JSON line with the result. Exit code 0 = the iteration ran (completed or cut short by its
deadline, which journals and alerts on its own); non-zero = it crashed.

Paper only (require_paper_env + endpoint assertion in PaperBroker). DRY_RUN unless TRADING_DRY_RUN=false.
"""

from __future__ import annotations

import argparse
import json
import sys


def build_core(cfg, *, dry_run: bool):
    from alpaca.data.historical import StockHistoricalDataClient

    from datetime import datetime

    from lab.broker import PaperBroker
    from lab.config import NY
    from lab.earnings import EarningsCalendar
    from lab.config import paper_trading_client, require_paper_env, with_http_timeout
    from lab.journal import Journal
    from lab.llm_router import LLMRouter
    from lab.qh_adapter import QHAdapter, expected_last_bar_end, fetch_bars
    from lab.trading_core import TradingCore

    data_client = with_http_timeout(StockHistoricalDataClient(*require_paper_env()))
    journal = Journal.from_env()
    router = LLMRouter.from_config(cfg.llm)
    today = datetime.now(NY)
    router.set_spend_baseline(journal.llm_spend(f"{today:%Y-%m-%d}"), journal.llm_spend(f"{today:%Y-%m-01}"))
    adapter = QHAdapter(cfg, router)
    broker = PaperBroker(paper_trading_client(), data_client, dry_run=dry_run, feed=cfg.run.data_feed)
    return TradingCore(
        cfg, journal, router, adapter, broker,
        fetch_bars=lambda t, n, feed: fetch_bars(t, n, feed=feed, client=data_client),
        expected_bar_end=expected_last_bar_end,
        earnings=lambda today: EarningsCalendar.load(journal.db, today),
    )


def main(argv: list[str] | None = None) -> int:
    from lab.config import dry_run, load_config, load_env, require_paper_env

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="force DRY_RUN regardless of TRADING_DRY_RUN")
    parser.add_argument("--check", action="store_true", help="only import the heavy stack (QuantHarness, charts) and exit")
    args = parser.parse_args(argv)
    if args.check:
        from lab.qh_adapter import _import_quantharness

        _import_quantharness()
        print("imports ok", flush=True)
        return 0

    load_env()
    cfg = load_config()
    require_paper_env()
    core = build_core(cfg, dry_run=args.dry_run or dry_run())
    core.journal.heartbeat("trader_iteration")
    result = core.run_iteration()
    print(json.dumps({**result, "dry_run": core.dry_run, "providers": core.router.provider_names}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
