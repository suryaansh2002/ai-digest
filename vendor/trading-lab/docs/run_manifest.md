# Run manifest: qh-paper-month-1

The record of what the official paper run started with. Changes during the run are limited to fixes;
each one gets a line under "Changes during the run" with its date, commit and reason.

## Window and account

- Window: 2026-10-26 to 2026-11-25 (America/New_York); first round Mon 2026-10-26 09:31 ET.
- Broker: Alpaca **paper** account PA365GOHZ, opened 2026-10-25 for this run.
  - Start: $10,000 cash, no positions, no orders (checked 2026-10-25).
  - `no_shorting: true` set on the account 2026-10-25, and re-applied every round by `ensure_long_only`.
  - The account allows 4x margin; the bot's risk limits keep gross exposure at or below 60% of equity.
- Orders: real paper orders (`TRADING_DRY_RUN=false`). There is no live-trading code path.
- Journal: Mongo database `trading_lab`. The test week (2026-10-19 to 2026-10-23, account PA36DOVCS) was
  backed up and cleared before the start; only the earnings-calendar cache was kept.

## Code and configuration

- trading-bot commit at start: see "Frozen at" below; vendored into ai-digest under `vendor/trading-lab`
  and served by the ai-digest Render service at `/trading`.
- QuantHarness: upstream commit `2e64c7befa75a88d254a426f5f29fa61b0b56732`.
- `config.yaml` is the source of truth. Main settings:
  - Watchlist: SPY, QQQ, IWM, AAPL, MSFT, NVDA, AMZN, META, JPM, XOM.
  - Cadence: hourly at :31 ET, 7 rounds per session, 45 one-hour IEX bars; 50-minute round deadline,
    held tickers first, the rest rotated each round.
  - LLM (free tiers only, `allow_paid: false`): NVIDIA `nemotron-3.5-super-vl-120b-a12b`, then the same
    model on OpenRouter `:free`, then Gemini `gemini-3.5-flash-lite`. Temperature 0.1.
  - Risk: long-only; max 10% per position, 60% gross, 5 open positions, 1% risk per trade, 3% daily loss
    limit, 4 orders per ticker per day. Bracket stops at 1.5x ATR(14) clamped to 0.2-8%, overnight holds
    allowed.
  - Earnings: no entries within 2 sessions of a report; held positions closed at the first round of the
    last session before it. Calendar from Alpha Vantage, falling back to Nasdaq (Nasdaq serves it on Render).

## Frozen at

- trading-bot commit: `2d85597` (Earnings: Nasdaq calendar fallback; service prefetches the calendar)
- ai-digest main commit: `6d2ce9c` (vendored copy of the above), deployed 2026-10-23 16:32 ET
- Pre-run review (2026-10-25, test-week data): no strategy or risk changes. One week of falling markets
  showed no measurable edge to tune against (next-bar hit rate LONG 46%, SHORT 54%; base rate of up bars
  49%). Of the -$65 realised, -$40 was a single overnight gap on META, which the earnings filter now covers.
  Friday's rounds analysed 70/70 tickers despite a 25% NVIDIA error rate, so no circuit breaker was added.

## Changes during the run

- 2026-10-27 (deployed 22:58 ET, after the close; trading-bot `af87b19`, ai-digest `f657cb0`): reliability fix, no strategy
  change. The Tue 09:31 round stalled with no output for about 20 min, then again after the AMZN decision, and was
  killed at 55 min (alerts `iteration_failed`, `heartbeat_missing`; 9 of 10 tickers were done, AMZN's intent was lost).
  Cause: alpaca-py's requests session has no timeout, so a stalled socket blocks forever. Every alpaca-py client now
  sends a 20 s timeout; a timeout raises like any other error and costs one ticker, not the round.
- 2026-10-29: the iteration child was killed by SIGKILL (the 512 MB container limit, most likely) in 6 of 7 rounds, each
  after 8-9 of the 10 tickers had been decided and ordered, so trading went on but the round was never marked finished and
  the last ticker or two were lost (alerts `iteration_failed`, `heartbeat_missing`). The 15:31 round finished. Memory grows
  during a round and that day crossed the limit near its end; the cause is not established.
  From 2026-11-08 the child frees memory after every ticker (`gc.collect()` plus `malloc_trim`) and records `peak_rss_mb` on
  its iteration after each one, so a killed round still shows how far it got; `/health` shows `service_rss_mb`.
- 2026-11-02 to 2026-11-06: **no rounds ran, the whole week.** A rebuild on 2026-11-01 installed python-dateutil 4.0, which no
  longer depends on `six`; mplfinance imports `six` without declaring it, so every iteration child died at import
  (`ModuleNotFoundError: six`). Bracket stops and take-profits managed the open positions, and the account was flat
  and all cash ($9,949.48) by 2026-11-08. The run window is **not extended** (still ends 2026-11-25); that week is a gap.
- 2026-11-08 (deployed 09:07 ET, market closed; trading-bot `74f7d08`, ai-digest `9f753d0`): reliability fixes, no strategy change.
  `six` declared in pyproject; the Docker build now fails if the child cannot import its stack (`python -m lab.iteration --check`);
  the service runs the same import check after any start outside market hours and raises `preflight_failed`;
  `fetch_quantharness.py` retries with backoff and falls back to codeload/API URLs (a GitHub 504 failed the first
  rebuild attempt, and Render kept the old deploy).
