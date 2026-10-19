"""Phase 0 smoke test for Alpaca PAPER. Read-only: places no orders.

1. Hard-fails unless ALPACA_IS_PAPER=true and the trading client targets the paper endpoint.
2. Prints account equity/cash and the flags that matter for the run (PDT, shorting).
3. Fetches the last N hourly bars for every watchlist ticker straight from Alpaca.

Usage:
    python scripts/smoke_alpaca.py [--bars 30] [--feed iex|sip|default]
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lab.config import NY, load_config, load_env, paper_trading_client, require_paper_env  # noqa: E402

# Free plan: SIP data from the last 15 minutes is not available; stay just outside it.
DATA_DELAY = timedelta(minutes=16)


def print_account(client) -> None:
    acct = client.get_account()
    clock = client.get_clock()
    print("== Account (PAPER) ==")
    print(f"  status            {acct.status}")
    print(f"  equity            ${float(acct.equity):,.2f}")
    print(f"  cash              ${float(acct.cash):,.2f}")
    print(f"  buying_power      ${float(acct.buying_power):,.2f}")
    # PDT fields were retired from the API in 2026 (verification.md V13); read defensively.
    print(f"  pattern_day_trader {getattr(acct, 'pattern_day_trader', 'n/a')}   daytrade_count {getattr(acct, 'daytrade_count', 'n/a')}")
    print(f"  shorting_enabled  {getattr(acct, 'shorting_enabled', 'n/a')}   trading_blocked {acct.trading_blocked}")
    if getattr(acct, "shorting_enabled", False):
        print("  NOTE: account can short. Phase 2 sets no_shorting=true via account configurations (long-only).")
    if abs(float(acct.equity) - 10_000) > 500:
        print("  WARNING: equity is not ~$10,000; reset the paper account before the run (HANDOVER Phase 5).")
    print(f"  market open now   {clock.is_open}")
    print(f"  next open         {clock.next_open.astimezone(NY):%a %Y-%m-%d %H:%M %Z}")
    print(f"  next close        {clock.next_close.astimezone(NY):%a %Y-%m-%d %H:%M %Z}")


def fetch_direct(key: str, secret: str, tickers: list[str], bars: int, feed: str):
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame

    end = datetime.now(NY) - DATA_DELAY
    request = StockBarsRequest(
        symbol_or_symbols=tickers,
        timeframe=TimeFrame.Hour,
        start=end - timedelta(days=21),  # generous: ~14 trading days covers 30-45 bars even RTH-only
        end=end,
        adjustment=Adjustment.ALL,
        feed=None if feed == "default" else DataFeed(feed),
    )
    df = StockHistoricalDataClient(key, secret).get_stock_bars(request).df
    return {t: df.xs(t, level="symbol").tz_convert(NY).tail(bars) for t in tickers if t in df.index.get_level_values(0)}


def report(label: str, frames: dict, tickers: list[str], bars: int) -> bool:
    print(f"\n== {label} ==")
    ok = True
    for t in tickers:
        df = frames.get(t)
        n = 0 if df is None else len(df)
        if n < bars:
            ok = False
        if not n:
            print(f"  {t:5s} FAIL no bars")
            continue
        first, last = df.index[0], df.index[-1]
        print(f"  {t:5s} {'ok  ' if n >= bars else 'FAIL'} {n:3d} bars  {first:%m-%d %H:%M} -> {last:%m-%d %H:%M %Z}  last close {df['close'].iloc[-1]:.2f}")
    sample = next((frames[t] for t in tickers if frames.get(t) is not None), None)
    if sample is not None:
        print(f"\n  Last 8 bars of {tickers[0]} (timestamps are bar START, America/New_York):")
        print(sample.tail(8)[["open", "high", "low", "close", "volume"]].to_string().replace("\n", "\n  "))
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bars", type=int, default=30)
    parser.add_argument("--feed", choices=["iex", "sip", "default"], default="iex")
    args = parser.parse_args()

    load_env()
    cfg = load_config()
    key, secret = require_paper_env()
    client = paper_trading_client()  # raises LiveTradingRefused if not paper
    print(f"Paper endpoint confirmed: {client._base_url.value}\n")
    print_account(client)

    tickers = list(cfg.watchlist)
    ok = report(f"Direct alpaca-py 1Hour bars, feed={args.feed}", fetch_direct(key, secret, tickers, args.bars, args.feed), tickers, args.bars)

    print("\nRESULT:", "PASS" if ok else "FAIL (some tickers returned fewer bars than requested)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
