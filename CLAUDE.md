# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md).
This file is the "what you'll wish you'd known" — conventions, gotchas, current status, and
the safe way to test.

## What this is
A **personal** self-hosted FastAPI service: fetch AI/ML news → score with Groq → rank/dedupe →
store in MongoDB → deliver to one Telegram chat. Plus an on-demand bot (`/ask`, deep-read,
paper-maths explainer) over the stored archive.

**It used to be a product.** Through 2026-06 it grew paid accounts, entitlement, two editions,
manual PayNow/UPI billing, an onboarding FSM, an admin dashboard, a weekly personalized PDF with
LLM QA judges, and a marketing site. All of that was **deleted on 2026-09-05** — see
[History](#history). It is now a tool with exactly one user: whoever `TELEGRAM_CHAT_ID` names.

## ⚠️ Critical: the MongoDB cluster is SHARED with production
`.env`'s `MONGO_URL` points at the **same Atlas cluster the deployed Render service uses.** The
*database* within it is selected by `APP_ENV` (see `app/config.py` → `effective_mongo_db`):
- **Local runs default to `APP_ENV=dev` → database `ai_digest_dev`** — isolated from prod. The
  server logs the active DB at startup.
- **Production runs with `APP_ENV=prod` → database `ai_digest`** (set in `render.yaml`). Startup
  hard-fails on Render if `APP_ENV` is unset, so it can't silently serve the dev DB.
- To intentionally touch the live DB locally, set `APP_ENV=prod` in your shell.

Still non-negotiable:
- **Never** drop collections, reset `sent` flags, or mutate docs casually on the prod DB.
  (This bit us: a debugging `update_many({}, {sent:false})` made prod re-surface old items.
  Recovery: re-mark articles referenced in past `digests` as `sent:true`.)
- **Never** call a non-preview `run_pipeline()` to "test" — it delivers for real. Use `preview=True`.

## How to test safely (preview mode)
Both editions have a built-in `preview=True` mode: it sends ONLY to the admin chat with a
`🧪 TEST` header, makes NO digest/article DB writes, and never delivers normally.
```python
from app.digest.pipeline import run_pipeline             # tech edition
# from app.digest.pipeline_business import run_pipeline   # business edition
await run_pipeline(preview=True)
```
Run it against the dev DB (default `APP_ENV=dev`). Preview still logs LLM usage to `llm_usage`.

## Running locally
- Always use the venv: `.venv/bin/python`, `.venv/bin/uvicorn` (not system python).
- Start server: `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` (background it).
- Health: `curl -s localhost:8000/health`. Manual real run: `POST /run` with `x-api-key`.
- **Restart the server after editing `config/config.yaml`** — config loads at startup.
- Compile check after edits: `.venv/bin/python -c "from app.main import app; print('ok')"`.
- Tests: `.venv/bin/python -m pytest` (20 tests — selection math + resilience/retry).

## Repo structure
- **`app/`** — `main.py` (FastAPI entry, `uvicorn app.main:app`), `config.py` (settings),
  `db.py` (Mongo collections), `scheduler.py` (APScheduler cron, Mongo jobstore).
- **`app/digest/`** — `pipeline.py` (tech edition + all the on-demand bot commands),
  `pipeline_business.py` (business edition), `sources.py` (RSS, scrape, arXiv, Reddit, HN).
- **`app/bot/telegram.py`** — the Telegram surface: send helpers, `deliver_daily`, the webhook
  dispatcher, deep-read buttons. Owner-gated (see below).
- **`todo_bot/`** — the co-hosted voice to-do bot, mounted at `/todo`. Its startup is driven from
  `app/main.py`'s lifespan, because Starlette does not run a mounted sub-app's own lifespan.
- **`config/`** — committed tuning: `config.yaml`, `sources.yaml`, `sources_business.yaml`.
  Modules resolve these via **`config.CONFIG_DIR`** (a stable repo-root anchor) — never via their
  own `__file__`/`parent.parent`, which breaks when a module moves (it bit us in the 2026-06 reorg).

## Access model: one owner
There is no account system. `settings.telegram_chat_id` is the whole thing:
- `deliver_daily` sends the digest to that chat and nowhere else.
- `handle_update` answers commands only from that chat; everyone else gets `PAUSED_NOTICE`.
- `_handle_callback` ignores button taps from any other chat.

The digest had **5 other real subscribers** before the strip (3 comped colleagues, 1 paused, 1
abandoned onboarding). Their rows still exist in Mongo — the code that wrote `accounts`,
`payments`, `app_settings`, `bot_state`, `reports` and `users` was deleted, **the data was not**.
A revived signup flow could still read them. `app/db.py` says so in a comment; keep it true.

## Config model
- **Secrets → `.env`** (gitignored): `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET`, `API_KEY`. All env-only; see `app/config.py`.
- **Tuning → `config/config.yaml`** (committed): models, cron, thresholds, scoring weights,
  recency overrides, source penalties. **`config/config.yaml` overrides env** (passed as init
  kwargs). Add new tuning as a `Settings` field + a `config/config.yaml` entry.
- **Master cron switch → `config/config.yaml: scheduler_enabled`** (default **false** as of
  2026-08-25 — all scheduled jobs are off). It gates every scheduler in the process from
  `app/main.py`'s lifespan: the digest dailies and the co-hosted voice-todo reminders. When off,
  startup also calls each module's `purge_persisted_jobs()` so no doc survives in the
  `apscheduler_jobs` collections to fire on a later boot. Webhooks, on-demand commands, `POST /run`
  are unaffected. Re-enable = set `true` + redeploy.
  Caveat: the gate lives in `app/main.py` (the deployed entry). Running the to-do bot standalone
  (`uvicorn todo_bot.main:app`) still starts its own cron via its own lifespan.
- Models: default `llama-3.3-70b-versatile`; reasoning `openai/gpt-oss-120b` (used by `/ask`,
  `/summarisemath` and the business summarizer; auto-falls back to default on error).

## Pipeline shape (app/digest/pipeline.py)
`gather_all → dedupe_against_db → insert new → recency filter → rank (batched) →
source penalty/weight/recency → dedupe clusters → two-tier select + diversity cap →
summarize → deliver → store digest + mark sent`. Key functions: `run_pipeline`, `rank`,
`summarize`, `render_md`, `_rank_score`, `_dedupe_clusters`, `_cap_fill`, the source helpers.

Public `run_pipeline(preview=False)` is a thin **wrapper** around `_run_pipeline`: it takes the
per-`(edition, date)` run lock, and converts a `PipelineAbort` into an admin alert + `aborted`
status (no delivery). The business edition mirrors this exactly in `pipeline_business.py`.

## Non-obvious decisions (don't "fix" these without understanding)
- **Dedup is sent-based, not storage-based.** `dedupe_against_db` skips only `sent:true` items.
  Inserted-but-unsent items stay eligible — otherwise good items that missed a cut vanish forever.
- **Recency is per-source.** `_lookback_hours_for` gives slow quality sources (labs, safety,
  weekly curators) a 7-day window; the firehose stays 72h. Date-less scraped items use
  `fetched_at` (first-seen) as the recency anchor.
- **Scoring is batched at temp 0** (`RANK_BATCH=40`). One giant rank call made the model
  saturate at 100; batching restores discrimination. Dedup is a separate focused pass over the
  top `DEDUP_CANDIDATES`.
- **Two-tier selection.** Strong items (`>= strong_score*10`) always included; weak items
  (`min_score*10 .. strong`) only pad when `< min_strong` strong ones exist. The diversity cap
  (`_cap_fill`) relaxes for strong items but stays hard for weak padding.
- **Cron fires in UTC; digests are dated in `timezone`** (Asia/Singapore) via `local_today()`/
  `local_now()`. So the 7am-SGT digest is dated correctly and `/today` matches.
- **Telegram uses `parse_mode=HTML`** (Markdown was too fragile). Escape only `& < >`
  (`_html_escape`). Long messages split with `(1/N)` part markers; 4096-char hard cap.
- **All Groq calls go through `_chat`** — it logs usage to `llm_usage`, strips `<think>` blocks
  from reasoning models, and falls back to the default model if a reasoning model errors. Use it,
  don't call the SDK directly.

## Reliability invariants (don't regress these)
Apply to BOTH editions (the helpers are shared from `app/digest/pipeline.py`).
- **Deliver, THEN mark sent.** `_run_pipeline` renders → delivers → and only on success does
  `bulk_write(sent:True)` + upsert the digest. Marking sent before a failed send would lose items
  forever (sent-based dedup never resurfaces them). `telegram.send/send_long` return `bool` and
  `deliver_daily` returns a REAL delivery count; `delivered == 0` ⇒ `delivery_failed`, items stay
  eligible. Accepted tradeoff: small re-send risk over silent-loss risk.
- **Run lock (idempotency).** `_acquire_run_lock("edition:YYYY-MM-DD")` uses an atomic upsert +
  `DuplicateKeyError` on the `runs` collection with a 30-min lease; overlapping scheduled + manual
  runs can't double-send (second run returns `{"status":"locked"}`). Preview skips the lock.
- **Bounded Groq retries.** `_chat` builds the client with `max_retries=0` and retries via
  `_completion_with_retry`: 3 attempts, exp backoff + jitter, ONLY on transient errors
  (timeouts/conn/429/5xx); 4xx raises immediately. Model fallback still wraps this.
- **Per-source fetch timeout.** Every fetch in `gather_all` is wrapped in `_fetch_with_timeout`
  (`SOURCE_FETCH_TIMEOUT=25s`). `fetch_rss` fetches bytes via httpx (real timeout + browser UA)
  then `feedparser.parse(content)` — NOT `feedparser.parse(url)` (no timeout, hangs a worker).
  **`fetch_scrape` fetches the per-article meta pages CONCURRENTLY** (semaphore cap 6). They used
  to run sequentially — Anthropic's Cloudflare-fronted pages are ~4.5s each × 11 = ~50s, which
  blew the 25s timeout → the source returned 0 → a **false "dead feed" alert** (bit us 2026-06).
  Parallel: ~14s. Keep new scrape sources within the budget; don't revert to a sequential loop.
- **Abort, don't ship garbage.** `rank()` retries empty batches, then raises `PipelineAbort` if
  scoring coverage `< MIN_SCORE_COVERAGE` (0.5) — distinguishing an API outage (abort + alert)
  from the model legitimately scoring low. Same guard if `summarize` returns zero briefs.
- **Anomaly / dead-feed alerts.** Non-preview runs post to the admin chat (`_alert_admin`) on
  0-gathered, a `PipelineAbort`, or `delivery_failed`. `_check_source_health` tracks per-source
  zero-streaks in `source_health`; a source returning 0 items for `DEAD_FEED_DAYS` (3) consecutive
  runs is flagged. **`present` is measured from `gather_all()` (fetch success), NOT post-recency** —
  so a dead-feed flag means the FETCH returned nothing. When one fires, diagnose the fetch
  (timeout/block), don't assume the feed is gone.

## Source reading quirks (on-demand commands)
- arXiv `abs` → fetched as `/html/` full text (for `/summarisemath` equations).
- Reddit posts read via per-post `.rss` (datacenter IPs are 403'd on HTML/.json); self-text or
  the linked external article. Crossposts/discussion-only threads can't be read.
- Medium / X hard-block scraping → return a clear "can't read" message.
- **Scraped sources (e.g. Mistral) carry no machine-readable date** (JS SPAs). `fetch_scrape` →
  `_extract_published` parses the article page's textual "Month D, YYYY"; falls back to
  `published=None` (→ `fetched_at` anchor). Without this, a source's whole back-catalogue floods
  the digest on first scrape.

## Deployment
Render (Docker, free) runs from GitHub; **changes go live only on redeploy.** The user manages
deploys — don't assume prod has local changes. Telegram webhook persists across deploys. Tuning is
committed in `config/config.yaml`; only the `sync:false` secrets are set in the Render dashboard.
- **⚠️ Render blocks outbound SMTP ports (25, 465, 587)** — relevant only if email is ever
  reintroduced. It's a platform anti-spam policy, not a config bug. The old setup used Brevo on
  port 2525.

## History
- **2026-05-28 → 06-26**: built as a product — two daily editions, weekly personalized PDF with
  QA judges, Telegram-first accounts + onboarding FSM, admin dashboard, manual PayNow/UPI billing,
  marketing site. Then two months of no commits while the crons kept firing.
- **2026-08-25**: all cron jobs switched off behind `scheduler_enabled` (default false).
- **2026-09-05**: the DSA bot deleted outright (code, Telegram webhook, both Mongo DBs). The
  digest stripped back to a personal tool: billing, accounts, entitlement, onboarding, admin
  dashboard, weekly PDF + QA judges, mailer, marketing site and their tests all deleted
  (~10k lines). Delivery is now the owner's chat only.

## Known gaps / TODO
- **The two daily pipelines are not yet merged.** The plan is ONE daily digest that gathers from
  both `sources.yaml` and `sources_business.yaml`, prioritises them on a single scale, caps at 10
  items and sends only to the owner. Not a mechanical refactor: a 2026-06 audit found the forks
  diverge in *behaviour*, not just config — business has a `_validate_and_fix` brief
  voice/grounding-validation + regenerate stage that tech lacks, summarizes from full article text
  in tiny batches (vs tech's excerpt pass), assigns category in `_score_batch` (vs tech in
  summarize), and keeps tuning in module constants (vs tech's `config/config.yaml`). Merging means
  choosing which behaviour wins. The generic helpers (`_chat`, `_detect_duplicates`,
  `_fetch_with_timeout`, `_freshness`, `_html_escape`, run lock, `_alert_admin`,
  `_check_source_health`, `_source_group`) are ALREADY shared.
- **There is still no feedback loop.** Nothing records whether a delivered item was useful, so the
  ranker cannot converge on the reader's taste — it scores against a fixed prompt written in May.
  This is the highest-leverage missing piece if the digest is meant to get better with use.
- **Selection pads to a quota.** `top_n: 10` with `min_strong: 5` means a quiet day still produces
  10 items, because weak items fill the gap. Letting a run deliver fewer (or nothing) is the other
  half of making it worth opening.
- Scrape-only sources still wanted: Transformer Circuits, vLLM (no clean feed).
- Test coverage is intentionally narrow (selection math + resilience). The bot surface and the LLM
  generation paths are validated by preview runs, not unit tests.

## Working style the user expects
- Be honest and measure before claiming — when something looks wrong, run a diagnostic and show
  the data rather than guessing.
- Test to the admin chat, get approval, then do anything that sends for real.
- Flag side effects, especially anything touching the shared DB or other people's accounts.
