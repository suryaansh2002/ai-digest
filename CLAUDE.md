# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md)
(user-facing docs) and [ROADMAP.md](ROADMAP.md) (product direction). This file is the
"what you'll wish you'd known" — conventions, gotchas, and the safe way to test.

## What this is
A self-hosted FastAPI service (the "AI News Digest"): fetch AI/ML news → score with Groq →
rank/dedupe → store in MongoDB → deliver to Telegram. Plus an HTTP API and an interactive
Telegram bot. Single shared "deep-tech" digest today; a second "AI for professionals" edition
is planned (see ROADMAP).

## ⚠️ Critical: the MongoDB cluster is SHARED with production
`.env`'s `MONGO_URL` points at the **same Atlas cluster the deployed Render service uses.** The
*database* within it is selected by `APP_ENV` (see `app/config.py` → `effective_mongo_db`):
- **Local runs default to `APP_ENV=dev` → database `ai_digest_dev`** — isolated from prod, so local
  development can no longer read or write live data. (Same cluster, separate namespace.) The server logs
  the active DB at startup.
- **Production runs with `APP_ENV=prod` → database `ai_digest`** (set in `render.yaml`). If prod ever
  starts WITHOUT `APP_ENV=prod` it silently switches to the dev DB and stops serving real users — never
  unset it.
- To intentionally touch the live DB locally, set `APP_ENV=prod` in your shell — then the rules below apply.

Still non-negotiable (the cluster, subscribers, and Telegram are shared regardless of DB):
- **Never** drop collections, reset `sent` flags, or mutate docs casually on the prod DB — it affects prod.
  (This bit us: a debugging `update_many({}, {sent:false})` made prod re-surface old items.
  Recovery: re-mark articles referenced in past `digests` as `sent:true`.)
- **Never** call a non-preview `run_pipeline()` / `broadcast_long()` to "test" — they broadcast to ALL
  subscribers. Use the preview path (below). Only do a real broadcast when the user explicitly asks.

## How to test safely (admin-only preview)
Both editions have a built-in `preview=True` mode: it sends ONLY to the admin chat with a `🧪 TEST`
header, makes NO digest/article DB writes, and never broadcasts. Prefer it over a hand-rolled script:
```python
from app.pipeline import run_pipeline             # tech edition
# from app.pipeline_business import run_pipeline   # business edition
await run_pipeline(preview=True)   # admin-only TEST message; no broadcast, no digest write
```
Run it against the dev DB (default `APP_ENV=dev`). `settings.telegram_chat_id` (8627097278) is the admin;
the user reviews it in Telegram, then approves a real run. (Preview still logs LLM usage to `llm_usage` in
the dev DB — harmless, isolated. A non-preview `run_pipeline()` broadcasts to ALL subscribers — never call
it to "test".)

## Running locally
- Always use the venv: `.venv/bin/python`, `.venv/bin/uvicorn` (not system python). On Windows the venv
  lives at `.venv\Scripts\python.exe` / `.venv\Scripts\uvicorn.exe`.
- Local runs default to `APP_ENV=dev` (the `ai_digest_dev` database); the startup log prints the active DB.
- Start server: `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` (background it).
- Health: `curl -s localhost:8000/health`. Manual real run: `POST /run` with `x-api-key`.
- **Restart the server after editing `config.yaml`** — config loads at startup.
- Compile check after edits: `.venv/bin/python -c "from app.main import app; print('ok')"`.

## Config model
- **Secrets → `.env`** (gitignored): `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_*`, `API_KEY`.
- **Tuning → `config.yaml`** (committed): models, cron, thresholds, scoring weights, recency
  overrides, source penalties. **`config.yaml` overrides env** (passed as init kwargs in
  `app/config.py`). Add new tuning as a `Settings` field + a `config.yaml` entry.
- Models: default `llama-3.3-70b-versatile`; reasoning `openai/gpt-oss-120b` (used only by
  `/ask` and `/summarisemath`, auto-falls back to default on error).

## Pipeline shape (app/pipeline.py)
`gather_all → dedupe_against_db → insert new → recency filter → rank (batched) →
source penalty/weight/recency → dedupe clusters → two-tier select + diversity cap →
summarize → deliver → store digest + mark sent`. Key functions: `run_pipeline`, `rank`, `summarize`,
`render_md`, `_rank_score`, `_dedupe_clusters`, `_cap_fill`, the source helpers.

Public `run_pipeline(preview=False)` is a thin **wrapper** around `_run_pipeline`: it takes the
per-`(edition, date)` run lock, and converts a `PipelineAbort` into an admin alert + `aborted`
status (no broadcast). `_run_pipeline` does the actual work. The business edition mirrors this
exactly in `pipeline_business.py`.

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
- **`title_suffix` param** on `render_md`/`run_pipeline` is for one-off labels (e.g. "- Improved");
  defaults to "" so scheduled runs stay normal.

## Phase 1 reliability invariants (don't regress these)
These make the daily safe to charge for — apply to BOTH editions (the helpers are shared from
`app/pipeline.py`; business imports them).
- **Deliver, THEN mark sent.** `_run_pipeline` renders → delivers → and only on success does
  `bulk_write(sent:True)` + upsert the digest. Marking sent before a failed send would lose items
  forever (sent-based dedup never resurfaces them). `telegram.send/send_long` return `bool` and
  `broadcast_long`/`_send_admins` count REAL successes; `delivered == 0` ⇒ `delivery_failed`, items
  stay eligible. Accepted tradeoff: small re-send risk over silent-loss risk.
- **Run lock (idempotency).** `_acquire_run_lock("edition:YYYY-MM-DD")` uses an atomic
  upsert + `DuplicateKeyError` on the `runs` collection with a 30-min lease; overlapping
  scheduled + manual runs can't double-broadcast (second run returns `{"status":"locked"}`).
  Preview skips the lock.
- **Bounded Groq retries.** `_chat` builds the client with `max_retries=0` and retries via
  `_completion_with_retry`: 3 attempts, exp backoff + jitter, ONLY on transient errors
  (timeouts/conn/429/5xx); 4xx (e.g. 400) raises immediately. Model fallback still wraps this.
- **Per-source fetch timeout.** Every fetch in `gather_all` is wrapped in `_fetch_with_timeout`
  (`SOURCE_FETCH_TIMEOUT=25s`) so one hung feed can't stall the run. `fetch_rss` now fetches bytes
  via httpx (real timeout + browser UA) then `feedparser.parse(content)` — NOT `feedparser.parse(url)`
  (which has no timeout and would hang a worker thread).
- **Abort, don't ship garbage.** `rank()` retries empty batches, then raises `PipelineAbort` if
  scoring coverage `< MIN_SCORE_COVERAGE` (0.5) — distinguishing an API outage (abort + alert) from
  the model legitimately scoring low (a real quiet day still has high coverage). Same guard if
  `summarize` returns zero briefs. Aborts alert the admin and never broadcast.
- **Anomaly / dead-feed alerts.** Non-preview runs post to the admin chat (`_alert_admin`) on
  0-gathered, a `PipelineAbort`, or `delivery_failed`. `_check_source_health` tracks per-source
  zero-streaks in `source_health`; a source returning 0 items for `DEAD_FEED_DAYS` (3) consecutive
  runs is flagged. New collections: `runs`, `source_health` (keyed by `_id`, no extra indexes).

## Source reading quirks (on-demand commands)
- arXiv `abs` → fetched as `/html/` full text (for `/summarisemath` equations).
- Reddit posts read via per-post `.rss` (datacenter IPs are 403'd on HTML/.json); self-text or
  the linked external article. Crossposts/discussion-only threads can't be read.
- Medium / X hard-block scraping → return a clear "can't read" message.

## Deployment
Render (Docker, free) runs from GitHub; **changes go live only on redeploy.** The user manages
deploys — don't assume prod has local changes. Telegram webhook persists across deploys. Tuning
is committed in `config.yaml` (no env vars needed for it); only the `sync:false` secrets are set
in the Render dashboard.

## Known gaps / TODO
- **Selection-math + retry unit tests exist** (`tests/`, run `.venv\Scripts\python -m pytest`); no CI
  yet, and coverage is intentionally narrow. Still verify pipeline changes with the admin-only preview
  + compile check.
- The business fork (`pipeline_business.py`) is NOT yet collapsed into an editions loop (NEXT_STEPS
  §4 / §1.10) — every pipeline fix must still be applied to BOTH files. Deferred until after validation.
- Scrape-only sources still wanted: Transformer Circuits, vLLM (no clean feed; need the
  Anthropic/Meta-style scraper). Mistral is now wired.
- The "AI for Professionals" edition IS built and runs on cron (23:30 UTC) but delivers **admin-only**
  (trial). Per-user delivery routing is Phase 2 (see EXECUTION_PLAN.md).
- See [EXECUTION_PLAN.md](EXECUTION_PLAN.md) for the full POC→paid roadmap and current phase status.

## Working style the user expects
- Be honest and measure before claiming — when a digest looks wrong, run a diagnostic and show
  the data rather than guessing.
- Test to the admin chat, get approval, then do real broadcasts.
- Flag side effects (especially anything touching the shared DB).
