# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md)
(user-facing docs) and [PAYMENTS.md](docs/PAYMENTS.md) (the planned billing design + Wise/PayNow
research). This file is the "what you'll wish you'd known" — conventions, gotchas, current status,
and the safe way to test. (The earlier STATUS / EXECUTION_PLAN / Next Steps docs were consolidated
into this file.)

## What this is
A self-hosted FastAPI service (the "AI News Digest"): fetch AI/ML news → score with Groq →
rank/dedupe → store in MongoDB → deliver to Telegram. Plus an HTTP API and an interactive
Telegram bot. Two daily editions, both delivered **per-account** (by edition + entitlement):
**AI Digest for Deep Tech** and **AI Digest for Professionals**. On top of the dailies is the paid
product: a **weekly personalized PDF report** — profile-conditioned, **per edition or one combined
two-section PDF for both-edition subscribers**, on cron (Phase 3, built). Signup / preferences /
(planned) billing run **Telegram-first** with an **admin dashboard** (Phase 2 built; **manual
Wise/PayNow billing is planned** — see [PAYMENTS.md](docs/PAYMENTS.md)). The build order was
`0 → 1 → 3 → 2 → 4` (foundations → reliable daily → weekly report → Telegram-first accounts +
dashboard → billing). Everything through Phase 2 is built; **billing is the remaining piece.**

## Repo structure
`app/` is organized into subpackages (reorganized 2026-06 from a flat layout):
- **top-level** — `main.py` (FastAPI entry, `uvicorn app.main:app`), `config.py` (settings),
  `db.py` (Mongo collections), `scheduler.py` (APScheduler cron, Mongo jobstore), `mailer.py` (SMTP).
- **`app/digest/`** — the daily digests: `pipeline.py` (tech), `pipeline_business.py` (business),
  `sources.py` (fetchers: RSS, scrape, arXiv, Reddit, HN).
- **`app/reports/`** — the weekly PDF: `weekly.py` (generator + render), `weekly_qa.py` (QA judges),
  `weekly_run.py` (orchestrator), `profiles.py` (the questionnaire as code).
- **`app/bot/`** — Telegram: `telegram.py` (webhook, commands, callbacks), `onboarding.py` (signup FSM).
- **`app/users/`** — accounts domain: `accounts.py` (canonical user + `is_entitled`), `delivery.py`
  (per-account daily routing), `runtime_flags.py` (live billing toggle).
- **`app/admin/`** — `admin_api.py` (ADMIN_KEY-gated JSON API + `/admin/ui` dashboard).

Non-`app/` layout: **`config/`** holds the committed tuning (`config.yaml`, `sources.yaml`,
`sources_business.yaml`); **`docs/`** holds `PAYMENTS.md` + the Wise guide; `README.md` + `CLAUDE.md`
stay at root. Modules resolve those files via **`config.CONFIG_DIR`** (a stable repo-root anchor) —
never via their own `__file__`/`parent.parent`, which breaks when a module moves (it bit us in the
reorg). The daily titles are "AI Digest for Deep Tech" / "AI Digest for Professionals"; the weekly
PDF filename is `Personalised AI Weekly Brief (DD-MM).pdf`.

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
from app.digest.pipeline import run_pipeline             # tech edition
# from app.digest.pipeline_business import run_pipeline   # business edition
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
- **Restart the server after editing `config/config.yaml`** — config loads at startup.
- Compile check after edits: `.venv/bin/python -c "from app.main import app; print('ok')"`.

## Config model
- **Secrets → `.env`** (gitignored): `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_*`, `API_KEY`. Phase 2
  adds `ADMIN_KEY` (admin API/dashboard; falls back to `API_KEY`), in-house SMTP
  (`SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD`/`SMTP_STARTTLS`, `EMAIL_FROM`) for the 6-digit
  onboarding code + weekly PDF, and `AUTH_SECRET` (token signing). **Planned (billing):**
  `PAYNOW_ID`, `WISE_LINK`, `COMP_CHAT_IDS` (see [PAYMENTS.md](docs/PAYMENTS.md)). All env-only; see
  `app/config.py`.
- **Tuning → `config/config.yaml`** (committed): models, cron, thresholds, scoring weights, recency
  overrides, source penalties. **`config/config.yaml` overrides env** (passed as init kwargs in
  `app/config.py`). Add new tuning as a `Settings` field + a `config/config.yaml` entry.
- **Master cron switch → `config/config.yaml: scheduler_enabled`** (default **false** as of
  2026-08-25 — ALL scheduled jobs are off). It gates every scheduler in the process from
  `app/main.py`'s lifespan: the digest scheduler (daily tech + business, weekly report,
  renewals) and both sibling bots (DSA morning/evening, voice-todo reminders). When off,
  startup also calls each module's `purge_persisted_jobs()` so no doc survives in the
  `apscheduler_jobs` collections to fire on a later boot. Webhooks, on-demand commands,
  `POST /run`, and the admin API are unaffected. Re-enable = set `true` + redeploy.
  Caveat: the gate lives in `app/main.py` (the deployed entry). Running a sibling standalone
  (`uvicorn dsa_bot.main:app`) still starts that bot's own cron via its own lifespan.
- Models: default `llama-3.3-70b-versatile`; reasoning `openai/gpt-oss-120b` (used only by
  `/ask` and `/summarisemath`, auto-falls back to default on error).

## Pipeline shape (app/digest/pipeline.py)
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
`app/digest/pipeline.py`; business imports them).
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
  (which has no timeout and would hang a worker thread). **`fetch_scrape` fetches the per-article
  meta pages CONCURRENTLY** (semaphore cap 6). They used to run sequentially — Anthropic's
  Cloudflare-fronted pages are ~4.5s each × 11 = ~50s, which blew the 25s timeout → the source
  returned 0 → a **false "dead feed" alert** (bit us 2026-06; see the dead-feed bullet). Parallel:
  ~14s. Keep new scrape sources within the budget; don't revert to a sequential loop.
- **Abort, don't ship garbage.** `rank()` retries empty batches, then raises `PipelineAbort` if
  scoring coverage `< MIN_SCORE_COVERAGE` (0.5) — distinguishing an API outage (abort + alert) from
  the model legitimately scoring low (a real quiet day still has high coverage). Same guard if
  `summarize` returns zero briefs. Aborts alert the admin and never broadcast.
- **Anomaly / dead-feed alerts.** Non-preview runs post to the admin chat (`_alert_admin`) on
  0-gathered, a `PipelineAbort`, or `delivery_failed`. `_check_source_health` tracks per-source
  zero-streaks in `source_health`; a source returning 0 items for `DEAD_FEED_DAYS` (3) consecutive
  runs is flagged. New collections: `runs`, `source_health` (keyed by `_id`, no extra indexes).
  **`present` is measured from `gather_all()` (fetch success), NOT post-recency** — so a dead-feed
  flag means the FETCH returned nothing, not that the source's articles were too old. When one
  fires, diagnose the fetch (timeout/block), don't assume the feed is gone: scrape sources work
  fine locally but a slow fetch hitting the 25s timeout (the Anthropic case above) reads as "dead."

## Weekly personalized report (Phase 3 — built, on cron, BOTH editions)
The paid headline value: a **profile-conditioned weekly synthesis** of the week's already-scored
items (NOT a recap of the dailies). Runs on the scheduler for every entitled account.
- **`app/reports/profiles.py`** — the questionnaire as code. **Business = 5 Qs** (role/goals/depth/
  interests/industry); **tech = 3** (role/subfields/depth). `validate_profile` (edition-aware),
  `category_weights` (business interests→category boost) and `subfield_match` + `SUBFIELD_KEYWORDS`
  (the TECH relevance lever — boosts items whose title/brief hit the reader's chosen subfields).
  Swap-test fixtures: `SYNTHETIC_BUSINESS_PROFILES` (6) and `SYNTHETIC_TECH_PROFILES` (4). Tech
  answers ARE consumed now (the tech weekly is built).
- **`app/reports/weekly.py`** — `collect_week_business` / `collect_week_tech` (read-only, last 7 days
  of the edition's digests → items) → `select_for_profile(edition)` (top-N most relevant per reader;
  business weights by category × `score`, tech by subfield-match × `llm_score`) →
  `generate_weekly(profile, items, edition=)` (one synthesis pass — tech uses tech-native sections
  *What Shipped / Worth Reading in Full / Worth Trying / One to Watch*; business uses *Highlights /
  Put It to Work / Worth a Closer Look / Talking Point*). Render: `render_weekly_html` (single) and
  `render_weekly_combined_html` (one PDF, two labeled sections for both-edition subscribers, with
  **namespaced citation anchors** `#st*`/`#sb*` so the two `[n]` spaces can't collide). Grounding
  contract: cite items only by `[n]`, **never emit URLs** — the Sources list is built from the cited
  items, so links are always real.
- **Model + self-repair:** defaults to the **reasoning model** (gpt-oss-120b) at **temp 0.3** (was
  0.4 — lowered to cut fabricated specifics). Guards in `generate_weekly`: empty-output → fall back
  to 70B; zero-citations → retry. On a QA hold, `weekly_run` escalates: (1) **`repair_grounding`** —
  a targeted re-prompt to remove/fix ONLY the grounding judge's flagged claims (temp 0.2), then
  (2) a blind regenerate, then hold. The sharp model still occasionally **fabricates a specific** —
  that's exactly what the grounding judge + self-repair catch.
- **`app/reports/weekly_qa.py`** — QA harness: `content_checks` (pure: length, citations resolve,
  links valid, banned-phrase scan), `swap_verdict` (personalization gate), `grounding_judge` (LLM,
  **independent model** = llama-70b, fact-vs-analysis aware), `rubric_judge` (**edition-aware** — tech
  vs business section rubric; uses the edition's `profile_brief`), `judge_report` (combined pass/hold),
  `run_golden_set(edition=)` (fixed-week regression — tech + business fixtures). Judges fail closed.
- **`app/reports/weekly_run.py`** — the cron orchestrator. Collects each edition's week ONCE, then per
  account routes by `editions`: tech-only → tech PDF, business-only → business PDF, **both → one
  combined PDF**. Each edition generated + QA'd independently (with self-repair). **Partial delivery:**
  a both-subscriber gets the edition(s) that PASS QA; only the failing one is held + admin-alerted (a
  flaky section no longer blocks a clean one). Persists one `reports` doc per edition; delivers by
  email (cover + PDF) + Telegram (document, or HTML fallback if WeasyPrint libs missing).
- **Persistence:** `reports` collection, `_id = "<edition>:<recipient>:<week_end>"`, PDF inline as
  BSON. `persist_report` renders best-effort — stores body + `pdf_error` if libs missing.
- **WeasyPrint — shipped in prod:** `weasyprint` is in `requirements.txt` and the system libs
  (pango/cairo/gdk-pixbuf) are installed in the Dockerfile. **macOS dev:** run PDF-rendering scripts
  with `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`. **Windows dev:** the GTK libs come from MSYS2
  (`os.add_dll_directory(r"C:\msys64\mingw64\bin")` at the top of a throwaway script before importing).
- **Cost (from `llm_usage`):** ~$0.001 to generate+render one PDF; ~$0.003 with the full QA gate (more
  if self-repair fires). Tasks: `weekly_business` / `weekly_repair` / `weekly_grounding_judge` /
  `weekly_rubric_judge`.
- **Safe test pattern:** `run_weekly_business(preview=True)` (the function name predates the split; it
  now covers ALL editions). Preview = **admin-only, NO DB writes, no broadcast**; run it against the
  real prod week read-only (`APP_ENV=prod`) — it exercises both editions + the combined PDF.

## Phase 2: Telegram-first signup, accounts, dashboard (built); billing (planned)
**PIVOTED 2026-06-04 → Telegram-first** (an earlier plan of a separate Next.js web app + magic-link
email auth was retired *before* it shipped — ignore any lingering web-auth references). The whole
user flow — signup, questionnaire, preferences, (later) billing — runs **through the bot**. Identity
is the Telegram **`chat_id`**; email is a verified *delivery attribute*, not the login. No web app,
no magic-link, no passwords. The 6-digit email verification code is generated inline in
`onboarding._send_code` (no token module).
**$10/mo (charged SGD 10), both editions included** (editions = a delivery preference).

- **`app/users/accounts.py`** + **`accounts` collection** — canonical user, **keyed by `chat_id`** (`_id`).
  Fields: `editions[]`, `status` (`onboarding|pending_payment|active|paused|canceled`), `paid{}`,
  `profile{tech,business}`, `email`/`email_verified`, `comp`/`comp_note` (bypass billing — friends),
  `disabled` (banned), `admin`. **`is_entitled`** = not `disabled` · `active` · (`paid.active` **or**
  `comp`) **only when `billing_enabled()`** is ON; `editions_to_deliver` gates delivery. Separate from
  the legacy chat_id-keyed `users` collection (free daily subscribers, no account).
- **`app/bot/onboarding.py`** — in-bot FSM over `bot_state`: `/start` (state-aware) → pick edition(s) →
  questionnaire (inline keyboards) → email → **6-digit code verify** (SMTP) → activate. Resumes on drop-off.
- **`app/users/delivery.py`** (`deliver_daily`) — per-account daily routing; both pipelines call it (replaced
  broadcast-all + admin-only). **`app/reports/weekly_run.py`** — weekly orchestrator on cron (collect → select →
  generate → QA gate → PDF → email + Telegram → persist). `app/mailer.py` = in-house SMTP (HTML + PDF).
- **`app/users/runtime_flags.py`** + **`app_settings` collection** — **live `billing_enabled` toggle** (no
  redeploy); `billing_enabled()` is what `is_entitled` reads. OFF now → finishing onboarding = active,
  free. ON → also needs `paid.active`/`comp`.
- **`app/admin/admin_api.py`** — `ADMIN_KEY`-gated JSON + a self-contained dashboard at **`/admin/ui`** (set
  `ADMIN_KEY`, open the URL, paste the key). Metrics (funnel, per-user LLM cost via the `user` field on
  `llm_usage`, engagement, delivery) + actions (billing toggle, **comp**, pause/resume, **disable/enable**,
  grant, cancel, run, force-send a held weekly). Also `GET /admin/fetch-test?source=<name>` — a
  read-only probe of one source's fetch from the host (tells a real dead feed from a Render block).
- **Billing — PLANNED, not built:** manual **Wise/PayNow** (push payment → Wise emails you → tap
  **Activate**). Rides entirely on `billing_enabled` + `set_paid` + `comp`. Full design, the Wise/PayNow
  research, the `payments` collection, and the build plan are in **[PAYMENTS.md](docs/PAYMENTS.md)**. Stripe is
  the documented upgrade for cards/international/volume.
- **Open product decision (delivery-routing cutover):** existing FREE tech subscribers once paid routing
  goes live — current call: 3-day grace nudge then entitled-only.

## Source reading quirks (on-demand commands)
- arXiv `abs` → fetched as `/html/` full text (for `/summarisemath` equations).
- Reddit posts read via per-post `.rss` (datacenter IPs are 403'd on HTML/.json); self-text or
  the linked external article. Crossposts/discussion-only threads can't be read.
- Medium / X hard-block scraping → return a clear "can't read" message.
- **Scraped sources (e.g. Mistral) carry no machine-readable date** (JS SPAs; no meta/JSON-LD/
  sitemap-lastmod). `fetch_scrape` → `_extract_published` parses the article page's textual
  "Month D, YYYY" so per-source recency works; falls back to `published=None` (→ `fetched_at`
  anchor) when absent. Without this, a source's whole back-catalogue floods the digest on first scrape.

## Deployment
Render (Docker, free) runs from GitHub; **changes go live only on redeploy.** The user manages
deploys — don't assume prod has local changes. Telegram webhook persists across deploys. Tuning
is committed in `config/config.yaml` (no env vars needed for it); only the `sync:false` secrets are set
in the Render dashboard.
- **⚠️ Render blocks outbound SMTP ports (25, 465, 587).** Gmail SMTP from prod fails with
  `[Errno 101] Network is unreachable` after the 30s timeout — it's a platform anti-spam policy,
  NOT a config bug (the same `app/mailer.py` send works from a laptop, which masks it). We send via
  **Brevo on port 2525** (a submission port PaaS don't block): Render env `SMTP_HOST=smtp-relay.brevo.com`,
  `SMTP_PORT=2525`, `SMTP_STARTTLS=true`, `SMTP_USER`/`SMTP_PASSWORD` = Brevo SMTP login/key,
  `EMAIL_FROM` = a **Brevo-verified sender** (Brevo rejects unverified senders). `mailer.py` needs
  no change — port 465 → implicit SSL; any other port → STARTTLS. `onboarding._send_code` checks
  `send_email`'s bool and tells the user on failure instead of falsely claiming "emailed."

## Known gaps / TODO
- **Tests** (`tests/`, run `.venv/bin/python -m pytest`; ~112 tests): selection math, resilience/retry,
  the weekly generator/QA + tech & combined render + relevance levers, profiles, accounts, mailer,
  runtime flags. No CI yet; coverage is intentionally narrow. LLM judges/generation + the bot FSM are
  validated by live admin-only runs, not unit tests. Still verify pipeline changes with the admin-only
  preview + compile check.
- The business fork (`pipeline_business.py`) is NOT yet collapsed into an editions loop (NEXT_STEPS
  §4 / §1.10) — every pipeline fix must still be applied to BOTH files. **Deferred deliberately
  (2026-06).** A 2026-06 audit found the divergence is NOT just config — it's behavior: business has
  a `_validate_and_fix` brief voice/grounding-validation + regenerate stage that tech lacks,
  summarizes from full article text in tiny batches (vs tech's excerpt pass), assigns category in
  `_score_batch` (vs tech in summarize), and keeps tuning in module constants (vs tech's
  `config/config.yaml`). So a true collapse is a behavior re-unification (does tech adopt business's
  brief-validation?), NOT a mechanical refactor — it would change the live tech digest and needs a
  per-edition preview-diff sign-off. Safe first step if revisited (**Phase 3a**): extract only the
  ~5 mechanical, identical-logic helpers (`_source_weight`/`_bweight`, `_lookback_hours_for`/
  `_blookback`, `_recency_boost`/`_brecency_boost`, `_rank_score`/`_brank_score`, `_dedupe_clusters`/
  `_bdedupe_clusters`) into the shared module via config/params — zero behavior change. The generic
  helpers (`_chat`, `_detect_duplicates`, `_fetch_with_timeout`, `_freshness`, `_html_escape`, run
  lock, `_alert_admin`, `_check_source_health`, `_source_group`) are ALREADY shared.
- Scrape-only sources still wanted: Transformer Circuits, vLLM (no clean feed; need the
  Anthropic/Meta-style scraper). Mistral is wired and now **date-gated** (scraper parses the article's
  publish date — see the source quirk above; fixed the back-catalogue flood).
- **Per-user delivery routing is built** (`app/users/delivery.py` — both pipelines route by `is_entitled`),
  and the **weekly is on cron** (`app/reports/weekly_run.py` + `app/scheduler.py`). With `billing_enabled` OFF,
  finishing onboarding = entitled (free).
- **The next big Phase 2 step is BILLING** — manual Wise/PayNow (planned, not built). Full plan +
  research in [PAYMENTS.md](docs/PAYMENTS.md). Flip `billing_enabled` ON only after comping internal users.
- See [PAYMENTS.md](docs/PAYMENTS.md) for the billing design + Wise/PayNow research, and
  [telegram-wise-subscription-guide.md](docs/telegram-wise-subscription-guide.md) for the reference research.

## Working style the user expects
- Be honest and measure before claiming — when a digest looks wrong, run a diagnostic and show
  the data rather than guessing.
- Test to the admin chat, get approval, then do real broadcasts.
- Flag side effects (especially anything touching the shared DB).
