# Deployment: co-hosted in ai-digest on Render

Operator decision (2026-10-18): run inside the existing **ai-digest** Render web service, which is on the free plan and kept awake by an uptime pinger. MongoDB Atlas is the journal: the same cluster as ai-digest, database `trading_lab`.

## Constraints that shaped the design

| Constraint | Consequence |
|---|---|
| Render free: **512 MB RAM, 0.1 CPU**, shared with the digest, to-do and AutoApply bots | The heavy work runs in a short-lived child process. The always-on part is kept light. |
| Ephemeral filesystem (wiped on every deploy or restart) | Journal in MongoDB, not SQLite |
| A second free Render service isn't viable (750 instance-hours per workspace per month, already used by ai-digest) | Co-host as a mounted sub-app |
| Shared environment (ai-digest already uses `TELEGRAM_BOT_TOKEN`, `MONGO_URL`, …) | All trading variables are prefixed `TRADING_*` |
| ai-digest vendors other repos with `git subtree` | QuantHarness is fetched at its pinned commit instead of being a git submodule, which would leave an orphan gitlink |

## Shape

- **`lab.service`** (always on, inside uvicorn), mounted at `/trading`:
  - Telegram webhook `POST /trading/telegram/webhook`, checked with Telegram's secret-token header;
  - scheduler firing at 09:31–15:31 ET, Mon–Fri, skipping non-sessions via Alpaca's calendar (early closes included);
  - monitor and digests every 60 s; alert sender every 15 s;
  - `GET /trading/health`, which returns 503 when no iteration has completed on schedule during market hours.

  It uses a small httpx REST client for Alpaca (paper URL hard-coded) instead of alpaca-py, which would pull pandas and numpy into the long-lived process.
- **`python -m lab.iteration`** is the hourly child. It holds QuantHarness/LangGraph, matplotlib, TA-Lib and pandas, does one iteration and exits. If a run is killed (OOM, timeout) you get an alert with its last log lines.
- **Restarts:** order IDs are deterministic per decision bar, so a re-run can't double-submit. A start mid-session runs a catch-up iteration ~60 s after boot if the last one is older than 50 min. Bracket stops live at Alpaca and keep working while the service is down.

## Measurements

| What | Result |
|---|---|
| `lab.service` imports, standalone | 74 MB (with alpaca-py it was 147 MB) |
| ai-digest container idle, trading service running | **88 MB** / 512 MB |
| QuantHarness charts at upstream 600 dpi | ~570 MB peak on its own, which is why `qh.chart_max_dpi: 150` is load-bearing |
| **Full container (ai-digest + service + one 10-ticker iteration child), `--memory=512m --cpus=0.1`** | **peak 423 MB, median 349 MB; completed 10/10; no OOM; 25 min** (iteration ran alongside another on the same NVIDIA key) |
| ai-digest's digest cron | 23:00 UTC, after the US close, so it never overlaps an iteration |

The test was run with Docker on macOS, which builds an arm64 image; Render is x86_64. All pinned binary wheels exist for both. The exact package set of the tested image is in `requirements.render-image.txt`.

## Go-live checklist (operator)

1. **Branch:** the integration is on ai-digest's local branch `trading-lab`, based on `autoapply`. Merge it into whichever branch Render deploys; ai-digest's CLAUDE.md notes this is unconfirmed.
2. **Render dashboard: set the secrets** listed in ai-digest's `render.yaml`:
   - `TRADING_MONGO_URL`: the same Atlas URL as `MONGO_URL` is fine;
   - `TRADING_TELEGRAM_BOT_TOKEN`, `TRADING_TELEGRAM_ALLOWED_CHAT_IDS`;
   - `TRADING_TELEGRAM_WEBHOOK_SECRET`: any random string, e.g. `openssl rand -hex 24`;
   - `ALPACA_API_KEY`, `ALPACA_API_SECRET` (paper);
   - `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`.

   `render.yaml` already sets the non-secret values: `TRADING_ENABLED=true`, `TRADING_DRY_RUN=true`, `TRADING_PUBLIC_URL`, `TRADING_MONGO_DB=trading_lab`, `ALPACA_IS_PAPER=true`.
3. **Deploy.** The service registers its own Telegram webhook at startup. Check that `GET https://ai-digest.suryaanshrathinam.com/trading/health` returns `{"status":"ok",...,"mode":"webhook"}`.
4. **Uptime monitor:** add `/trading/health` to the pinger, alerting on non-200 during market hours. This is the only way to hear about the whole process dying.
5. **Before the month-long run:**
   - `trading_lab` starts empty; dev and test data stays in `trading_lab_dev`;
   - flip `TRADING_DRY_RUN=false` only after the dry-run day passes.

## Local development

- `scripts/run_service.py` runs the same service standalone with Telegram long polling. It refuses if a webhook is registered, so it won't steal production.
- `python -m lab.iteration --dry-run` runs one iteration at any time.
- Both use `trading_lab_dev` unless `TRADING_MONGO_DB` says otherwise.
