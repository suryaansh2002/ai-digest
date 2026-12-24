# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md).
This file is the "what you'll wish you'd known" — conventions, gotchas, current status, and
the safe way to test.

## What this is
A personal AI/ML news digest (`app/`): fetch → score with an LLM → rank/dedupe → store in MongoDB →
deliver to Telegram, plus an on-demand bot (`/ask`, deep-read, paper-maths) over the archive.

- `settings.telegram_chat_id` is the owner: full bot access.
- `_extra_recipient_ids()` in `app/bot/telegram.py` also reads `accounts` docs with
  `{status: "active", comp: True}`. They get the daily push and 🔎 deep-read, nothing else; a typed
  command from them is silently dropped. Edit the docs in Mongo to add or remove someone.
- Crons run only when `APP_ENV=prod`, or with `DEV_RUN_SCHEDULERS=1` (`crons_allowed_here`), so a local
  server can't deliver through the production bot.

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
`preview=True` sends ONLY to the admin chat with a `🧪 TEST` header, makes NO digest/article DB
writes, and never delivers normally.
```python
from app.digest.pipeline import run_pipeline
await run_pipeline(preview=True)
```
Run it against the dev DB (default `APP_ENV=dev`). Preview still logs LLM usage to `llm_usage`.

## Running locally
- **Paths are POSIX here because the repo was written on macOS.** On Windows the venv binaries
  are `.venv/Scripts/python.exe`, not `.venv/bin/python`. `.claude/settings.json`'s allow-list
  still carries the macOS spellings, so approved commands re-prompt on Windows.
- **`mongodb+srv://` may not resolve locally.** SRV lookups fail on some networks (NXDOMAIN on
  `_mongodb._tcp.cluster0...`) even though ordinary DNS works. The local `.env` therefore uses the
  **direct host-list** form of the same cluster. Render resolves SRV fine — do NOT copy the local
  value into the dashboard.
- **Run scripts from the repo root.** `env_file=".env"` resolves relative to the working
  directory; from anywhere else the settings silently fall back to field defaults.
- Always use the venv: `.venv/bin/python`, `.venv/bin/uvicorn` (not system python).
- Start server: `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` (background it).
- Health: `curl -s localhost:8000/health`. Manual real run: `POST /run` with `x-api-key`.
- **Restart the server after editing `config/config.yaml`** — config loads at startup.
- Compile check after edits: `.venv/bin/python -c "from app.main import app; print('ok')"`.
- Tests: `.venv/bin/python -m pytest` (20 tests — selection math + resilience/retry).

## Repo structure
- **`app/`** — `main.py` (FastAPI entry, `uvicorn app.main:app`), `config.py` (settings),
  `db.py` (Mongo collections), `scheduler.py` (APScheduler cron, Mongo jobstore).
- **`app/digest/`** — `pipeline.py` (the whole digest + all the on-demand bot commands),
  `sources.py` (RSS, scrape, arXiv, Reddit, HN).
- **`app/bot/telegram.py`** — the Telegram surface: send helpers, `deliver_daily`, the webhook
  dispatcher, deep-read buttons. Owner-gated (see below).
- **`config/`** — committed tuning: `config.yaml`, `sources.yaml`, `sources_business.yaml`.
  Modules resolve these via **`config.CONFIG_DIR`** (a stable repo-root anchor) — never via their
  own `__file__`/`parent.parent`, which breaks when a module moves (it bit us in the 2026-06 reorg).

## Config model
- **Secrets → `.env`** (gitignored): the three LLM provider keys, `MONGO_URL`, `TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET`, `API_KEY`. All env-only; see `app/config.py`.
- **Tuning → `config/config.yaml`** (committed): models, cron, thresholds, scoring weights,
  recency overrides, source penalties. **`config/config.yaml` overrides env** (passed as init
  kwargs). Add new tuning as a `Settings` field + a `config/config.yaml` entry.
- **Master cron switch → `config/config.yaml: scheduler_enabled`** — **`true` since 2026-09-06**;
  the daily digest fires at `cron_hour`/`cron_minute` UTC. It gates every scheduler in the process
  from `app/main.py`'s lifespan. When off, startup calls each module's `purge_persisted_jobs()` so
  no doc survives in the `apscheduler_jobs` collections to fire on a later boot. Webhooks,
  on-demand commands and `POST /run` are unaffected either way.
- **Stale jobs are pruned on start.** `prune_unknown_jobs()` drops any persisted job whose id is
  not in `EXPECTED_JOB_IDS`. The Mongo jobstore outlives the code, and `replace_existing=True`
  only covers ids still registered — a job whose callable was deleted (`weekly_business`,
  `renewals`) would otherwise reload and fail at fire time with an import error.
- Models: one fixed model per provider in `_PROVIDERS`; see [docs/digest-llm-routing.md](docs/digest-llm-routing.md).

## Pipeline shape (app/digest/pipeline.py)
`gather_all → dedupe_against_db → insert new → recency filter → rank (batched) →
source penalty/weight/recency → dedupe clusters → two-tier select + diversity cap →
summarize → deliver → store digest + mark sent`. Key functions: `run_pipeline`, `rank`,
`summarize`, `render_md`, `_rank_score`, `_dedupe_clusters`, `_cap_fill`, the source helpers.

Public `run_pipeline(preview=False)` is a thin **wrapper** around `_run_pipeline`: it takes the
per-date run lock, and converts a `PipelineAbort` into an admin alert + `aborted` status (no
delivery).

**One digest, two source files.** `_load_sources()` unions `sources.yaml` and
`sources_business.yaml`, deduping rss/scrape entries by name (the labs appear in both). Research
and product news are then scored on ONE scale by the single rubric in `_SCORE_RUBRIC` — the whole
point of the merge, so don't reintroduce per-audience scoring.

## Non-obvious decisions (don't "fix" these without understanding)
- **Dedup is sent-based, not storage-based.** `dedupe_against_db` skips only `sent:true` items.
  Inserted-but-unsent items stay eligible — otherwise good items that missed a cut vanish forever.
- **Recency is per-source.** `_lookback_hours_for` gives slow quality sources (labs, safety,
  weekly curators) a 7-day window; the firehose stays 72h. Date-less scraped items use
  `fetched_at` (first-seen) as the recency anchor.
- **Scoring is batched at temp 0** (`RANK_BATCH=20`). One giant rank call made the model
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
- **Alerts send as PLAIN TEXT.** `_alert_admin` passes `parse_mode=""`. Alert bodies interpolate
  error strings containing `<` (e.g. "only 0/295 items scored (0% < 50%)") and Telegram rejected
  the whole message with "can't parse entities" — so the alert about a broken run was itself
  silently lost. That is how the decommissioned model went unnoticed.
- **Deliver, THEN mark sent.** `_run_pipeline` renders → delivers → and only on success does
  `bulk_write(sent:True)` + upsert the digest. Marking sent before a failed send would lose items
  forever (sent-based dedup never resurfaces them). `telegram.send/send_long` return `bool` and
  `deliver_daily` returns a REAL delivery count; `delivered == 0` ⇒ `delivery_failed`, items stay
  eligible. Accepted tradeoff: small re-send risk over silent-loss risk.
- **Run lock (idempotency).** `_acquire_run_lock("edition:YYYY-MM-DD")` uses an atomic upsert +
  `DuplicateKeyError` on the `runs` collection with a 30-min lease; overlapping scheduled + manual
  runs can't double-send (second run returns `{"status":"locked"}`). Preview skips the lock.
- **JSON mode degrades, it doesn't fail.** Groq's strict JSON mode rejects the WHOLE response
  with `json_validate_failed` (and an empty `failed_generation`) when a model runs out of output
  budget mid-object — losing every item in that call. `_chat` catches that, retries once without
  `response_format`, and runs the text through `_extract_json`. Keep this: it fires on most runs.
- **Summarize is chunked** (`SUMMARIZE_CHUNK = 2`), the chunks run concurrently, and any item
  still missing a brief afterwards is re-run ON ITS OWN. One call for all 10 items reliably blows
  the output budget; a truncated chunk returns nothing, and because the abort guard only trips
  when EVERY brief is empty, a partial failure would otherwise ship brief-less items (a real run
  persisted 7/10 before this). Items are numbered LOCALLY (0..n-1) inside each chunk and mapped
  back via the chunk list — numbering them globally looked tidier but the model returns local
  numbers regardless, which silently put every brief on the wrong item.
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
- **`settings.dead_feed_alert_muted`** (added 2026-09-16) lets a specific source's zero-streak
  keep being tracked without ever reaching the alert — for a source suspected of a false-positive
  cause (see Known gaps) while that's still being confirmed.
  Muting is silent-by-design: it does not stop the fetch attempt, does not reset the streak, and
  does not log anything extra — so check `source_health` directly for a muted source's real state
  rather than trusting the absence of an alert.
- **Every fetcher in `sources.py` must RAISE on failure, not swallow into `[]`.** Each of
  `fetch_rss`/`fetch_arxiv`/`fetch_scrape`/`fetch_hn` logs its own warning (with the URL — more
  useful than `_fetch_with_timeout`'s generic message) and then `raise`s the same exception, so
  `_fetch_with_timeout`'s except clause is the ONE place that classifies a failure as transient.
  Until 2026-09-10 they instead caught their own errors and returned `[]`, which made a 403/429/5xx
  indistinguishable from "fetched fine, the feed is just empty" — `errored` (the transient set)
  could never be populated for an RSS/arXiv/scrape/HN failure, only for a genuine
  `asyncio.TimeoutError`. That silently fed real dead-feed alerts from ordinary blocked/rate-limited
  fetches (`/r/LocalLLaMA`, MIT Tech Review AI, VentureBeat AI all built multi-day streaks this
  way — the exact false-positive class the 2026-06 Anthropic incident was supposed to have fixed,
  just via a different code path). If you add a new fetcher, it MUST re-raise, not swallow.
- **`fetch_hn`'s query was silently broken since the source was added, fixed 2026-09-12.**
  Algolia's `query` param is plain free-text, not boolean — the old query
  `'AI OR LLM OR "language model" OR "machine learning"'` was matched close to literally and
  returned **2 hits in ALL of HN's history** (verified directly against the API). Now queries the
  single broad term `"AI"` + the existing `points>30` filter; the LLM scoring rubric (not a
  pre-filter) separates signal from noise, same as every other high-volume source. If this source
  goes quiet again, suspect the query syntax before the feed.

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
Render (Docker, free) runs from GitHub at **https://ai-digest.suryaanshrathinam.com**
; **changes go live only on redeploy.** The user manages
deploys — don't assume prod has local changes. Telegram webhook persists across deploys. Tuning is
committed in `config/config.yaml`; only the `sync:false` secrets are set in the Render dashboard.
- **⚠️ Render blocks outbound SMTP ports (25, 465, 587)** — relevant only if email is ever
  reintroduced. It's a platform anti-spam policy, not a config bug. The old setup used Brevo on
  port 2525.

## Digest LLM backend switched from Groq to free providers — 2026-10-28
`GROQ_API_KEY` stopped being valid, taking the whole digest down (scoring,
summarizing, `/ask`, deep-read all go through `app/digest/pipeline.py`'s one
`_chat()` entry point). Replaced with the three-provider free fallback:
**NVIDIA -> OpenRouter -> Gemini**, all OpenAI-compatible, all free.

- **`_PROVIDERS` in `pipeline.py`** holds the ordered list (base URL, settings
  attr for the key, model, `extra_body` to disable "thinking" so a reasoning
  model doesn't burn its whole output budget on it, a hard wall-clock timeout
  via `asyncio.wait_for` — SDK timeouts alone don't catch OpenRouter's
  keep-alive whitespace — and a daily cap).
- **Never retry the same provider.** A provider's failures cluster (observed: ~20-50% of calls fail for a while after the first failure),
  so any error — including a timeout — moves on to the next provider
  immediately. The one exception: a response that looks like a rejected
  JSON-mode response gets ONE same-provider retry without `response_format`
  (same shape as the old Groq-specific `json_validate_failed` handling,
  generalized since not every provider degrades as strictly as Groq did).
  An empty completion (e.g. thinking still ate the budget) is also treated
  as that provider's failure, not a successful empty answer.
- **Daily caps.** NVIDIA has no cap; OpenRouter (50/day) and Gemini (500/day)
  are limited by the `daily_cap` in `_PROVIDERS` (5 / 400). These are
  conservative and can be raised. Calls are
  counted in the new `provider_usage` collection (`app/db.py`), keyed
  `"<provider>:<UTC date>"`, incremented BEFORE the call (so an attempt
  counts against the slice even if it fails) and checked before any capped
  provider is tried. The reset boundary is approximated as UTC midnight for
  both providers, even though Gemini's real reset is midnight Pacific — a
  few hours of slop, not worth modeling precisely for a 5-400 call budget.
- **No per-call pricing any more** — `GROQ_PRICING`/`_est_cost` are gone;
  `llm_usage.est_cost_usd` is just `0.0` since every current provider is a
  free tier. `model` in that collection is now `"<provider>/<model>"` (e.g.
  `nvidia/nemotron-3.5-super-vl-120b-a12b`) so a day's usage is still
  attributable per provider.
- **The `model=` kwarg to `_chat()` is now vestigial.** The two reasoning
  call sites (`/ask`, `/summarisemath`) still pass `model=_reasoning_model()`
  but `_chat` ignores it — the free providers have one fixed model each, no
  bigger/reasoning-vs-default split to choose between. Left in place rather
  than touched, since removing it would mean editing both call sites for no
  behavior change.

## Known gaps / TODO
- **All three scrape sources are probably IP-blocked on Render, muted not fixed (2026-09-16).**
  Anthropic/Meta AI/Mistral all built a dead-feed streak on Render within days of each other,
  code on the scrape path unchanged since 2026-09-12, and all three fetch fine with real current
  content from here right now. Every scrape source failing together, nowhere but Render, is the
  same shape as the already-documented Reddit/OpenAI datacenter-IP blocks — but this is
  circumstantial: no Render API/log access to confirm what Render's IP actually receives (a
  Cloudflare challenge page returns 200, so it wouldn't even show up as an HTTP error). Currently
  just muted (`dead_feed_alert_muted` in config.yaml) so the alert stops firing while this stays
  unresolved — the sources are NOT fixed, they may still be fetching zero items in production
  every day. Check `source_health` for `digest:Anthropic`/`digest:Meta AI`/`digest:Mistral` —
  if `zero_streak` is still climbing, the underlying problem is still there. Real fix (if
  confirmed) is a residential/rotating proxy for scrape fetches, which is a real infra decision,
  not a code tweak — don't build one without discussing it first.
- **There is still no feedback loop.** Nothing records whether a delivered item was useful, so the
  ranker cannot converge on the reader's taste — it scores against a fixed prompt written in May.
  This is the highest-leverage missing piece if the digest is meant to get better with use.
- **Word-count band: checked 2026-09-12, working as intended — do NOT "fix" this again without
  re-checking.** An earlier note here claimed briefs drift outside a 70-95 target and recommended
  widening the band. Actual code check: the enforced band is 60-100 (`_voice_violations`), wider
  than the prompt's stated 70-95 target already. A full week's data showed 44% of delivered items
  (24/54) triggered a `summarize_repair` call — sounds bad, but every FINAL delivered brief that
  week landed at 64-97 words, inside the target range. The repair mechanism is catching genuinely
  off-target first drafts from a small model and fixing them, at ~$0.01/week total cost. Widening
  the band further would cut repair calls but let worse (too-short/rambling) first drafts through
  uncorrected — a real quality regression for a cosmetic-sounding win. Leave it.
- **Brief quality on thin scraped pages is mediocre.** When `fetch_article_text` 403s (OpenAI's
  pages do), the model summarizes the RSS excerpt and produces hedgy filler ("positioned as the
  most intelligent to date"). The grounding check catches invented specifics but not vagueness.
- **Anthropic's `_extract_published` returns `None` for every item now** (checked 2026-09-12, 5/5
  sampled) — their site no longer has a "Month D, YYYY" text date anywhere in the rendered HTML,
  and a search for common replacement JSON keys (`publishedAt`, `datePublished`, etc.) found
  nothing. Recency silently falls back to `fetched_at` (graceful, not breaking selection) but the
  small `_recency_boost` ordering nudge is lost for this source. Low value to chase further — real
  fix needs reverse-engineering Anthropic's current page schema for an ordering-only win.
- **xAI and DeepSeek have no source, investigated 2026-09-12, not straightforward to add:**
  `x.ai` 403s every request even with full browser headers (Cloudflare challenge, not just a UA
  check like Anthropic/Meta) — would need headless-browser infra this project doesn't have.
  `deepseek.com` has no stable public blog/news listing; their releases surface as new per-model
  GitHub repos (`deepseek-ai/DeepSeek-V3`, `-R1`, etc.), whose Atom release feeds work fine
  individually but require manually adding each new repo as it's created — real ongoing
  maintenance, not a wire-once fix. Softens the gap: TLDR AI and Latent Space (both already
  configured, both productive) already surface major DeepSeek/Grok news via their roundup
  coverage most weeks — checked, they mentioned both multiple times the week of 2026-09-06.
  Revisit if either lab ships a real feed, or if the roundup coverage turns out to be missing
  something specific.
- Scrape-only sources still wanted: Transformer Circuits, vLLM (no clean feed).
- Test coverage is intentionally narrow (selection math + resilience). The bot surface and the LLM
  generation paths are validated by preview runs, not unit tests.

## Working style the user expects
- Be honest and measure before claiming — when something looks wrong, run a diagnostic and show
  the data rather than guessing.
- Test to the admin chat, get approval, then do anything that sends for real.
- Flag side effects, especially anything touching the shared DB or other people's accounts.
