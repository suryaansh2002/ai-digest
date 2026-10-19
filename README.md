# trading-lab

A multi-agent LLM intraday **paper**-trading lab. Every hour it runs the QuantHarness agents on hourly Alpaca bars, applies deterministic risk guards, and trades an Alpaca **paper** account. A Telegram ops bot sends digests and alerts and takes commands. The journal is MongoDB Atlas.

**Paper trading only.** Sources of truth:
- `HANDOVER.md`: plan and decisions
- `docs/verification.md`: verified facts about the libraries and services
- `docs/llm_baseline.md`: LLM measurements
- `docs/deployment.md`: Render co-hosting

## How it runs

- **Always-on service** (`lab.service`, ~75 MB). It is co-hosted inside **ai-digest** on Render and mounted at `/trading`. It runs:
  - the Telegram webhook bot;
  - the hourly scheduler (09:31–15:31 ET on trading days, from Alpaca's calendar);
  - the monitor and digests;
  - `GET /trading/health`.
- **Hourly iteration** (`python -m lab.iteration`) runs as a short-lived child process. It loads the heavy stack (LangGraph agents, charts, TA-Lib), trades, journals and exits, so memory goes back after every hour. If it is ever killed for running out of memory, the host app is unaffected.

## Setup (local)

```bash
python3.11 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/fetch_quantharness.py   # QuantHarness at the commit pinned in config.yaml
cp .env.example .env                             # PAPER keys, LLM keys, TRADING_* (never commit .env)
```

## Run

```bash
.venv/bin/python -m lab.iteration --dry-run      # one full iteration now (always dry-run), any time of day
.venv/bin/python scripts/run_service.py          # the always-on service locally (Telegram long polling)
.venv/bin/pytest
```

`run_service.py` refuses to long-poll if a webhook is registered for the bot, so a local run can't take over production. Local runs use the `trading_lab_dev` database; production uses `trading_lab`.

## Smoke tests

```bash
.venv/bin/python scripts/smoke_alpaca.py         # paper assert, equity/cash, hourly bars x 10 tickers
.venv/bin/python scripts/smoke_llm.py            # one vision + one tool call per LLM provider
.venv/bin/python scripts/smoke_qh.py             # one QuantHarness decision per ticker
.venv/bin/python scripts/smoke_telegram.py       # chat IDs / test message (stop the service first)
```
