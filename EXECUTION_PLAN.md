# EXECUTION_PLAN.md — code-grounded execution plan (companion to NEXT_STEPS.md)

This translates [`Next Steps.md`](Next%20Steps.md) into concrete, file-level engineering tasks,
ordered by dependency, with how-to and acceptance per task. Read [`CLAUDE.md`](CLAUDE.md) (safety)
and [`Next Steps.md`](Next%20Steps.md) (product/strategy) first — they are authoritative; this file is the
"how we actually build it" view.

**Locked build sequence:** `0 → 1 → 3 → 2 → 4` (PDF/value before web app/plumbing). Do not reorder.

## Ground-truth corrections vs NEXT_STEPS.md
- **The business edition is already on cron.** [`app/scheduler.py`](app/scheduler.py) registers
  `daily_digest_business` at 23:30 UTC and it fires (live `digests_business` confirms). NEXT_STEPS §4's
  "Schedule the business edition" is effectively done; the real remaining work is *per-user delivery
  routing* (Phase 2), not scheduling. It delivers admin-only by design today.
- **The "mark sent before send" bug existed in BOTH pipelines**, not just business — tech
  `pipeline.py` had the same ordering. Fixed in both (see Phase 1 progress).

---

## Phase 0 — Quality (in flight)
Both daily editions at acceptable quality. Prerequisite to everything; ongoing tuning via
`config.yaml` + the rubrics in `pipeline.py` / `pipeline_business.py`.

---

## Phase 1 — Make the daily safe to charge for

Objective: the daily can never (a) ship garbage, (b) lose items, (c) double-send, or (d) be corrupted
by local dev. Apply every fix to BOTH `pipeline.py` and `pipeline_business.py`.

| # | Task | Status |
|---|---|---|
| 1.1 | Split dev DB from prod (env-selected; default dev) | ✅ done |
| 1.2 | Add `preview`/dry-run mode to the tech pipeline | ✅ done |
| 1.3 | Mark `sent` only after successful delivery (both) | ✅ done |
| 1.4 | Run lock / idempotency per `(edition, date)` | ✅ done |
| 1.5 | Retry/backoff with jitter in `_chat` | ✅ done |
| 1.6 | Per-source fetch timeout (+ httpx-fetch RSS) | ✅ done |
| 1.7 | Abort (don't ship) on mass scoring/summarize failure | ✅ done |
| 1.8 | Anomaly + dead-feed alerting to admin chat | ✅ done |
| 1.9 | Selection-math unit tests | ✅ done |
| 1.10 | (Optional) Collapse the business fork — defer unless ≤2 days | ⬜ deferred |

**Phase 1 is COMPLETE** (1.10 intentionally deferred). All fixes applied to both `pipeline.py` and
`pipeline_business.py`; the shared helpers live in `pipeline.py` and business imports them.

### 1.1 Dev/prod DB split *(done)*
- `app/config.py`: `app_env` (env-only, default `"dev"`), `mongo_db_dev` (`"ai_digest_dev"`),
  `is_prod` / `effective_mongo_db` properties; refuse to start on an invalid `APP_ENV`.
- `app/db.py` + `app/scheduler.py` (jobstore) key off `effective_mongo_db`.
- `app/main.py` logs the active DB at startup.
- `render.yaml` sets `APP_ENV=prod`; `.env.example` documents the default-dev behavior.
- Verified: same Atlas cluster, separate namespace `ai_digest_dev` (writable, isolated). A dev run sees
  an empty DB (dedupe found 0 sent items), proving isolation.
- **Deploy note:** production MUST run with `APP_ENV=prod` (baked into `render.yaml`). If unset, prod would
  silently switch to `ai_digest_dev` and stop delivering to real users.

### 1.2 Tech preview mode *(done)*
`run_pipeline(preview=True)` mirrors the business preview: no DB writes, recency anchored in-memory,
digest sent ONLY to the admin chat with a `🧪 TEST` header. The sanctioned safe test (no broadcast).

### 1.3 Deliver-then-mark-sent *(done)*
- `app/telegram.py`: `send` / `send_long` return `bool` (real 2xx success); `broadcast_long` counts true
  successes. Previously `send` swallowed errors so "delivered" was always the attempt count.
- `pipeline.py` + `pipeline_business.py`: render → **deliver** → only if delivered>0, `bulk_write(sent:True)`
  + upsert digest. On 0 delivered, return `delivery_failed` and leave items eligible (accepted small
  re-send risk over silent-loss risk). Dedup invariant stays sent-based.

### 1.4 Run lock / idempotency *(done)*
`runs` collection; `_acquire_run_lock("edition:YYYY-MM-DD")` uses an atomic conditional upsert +
`DuplicateKeyError` with a 30-min lease (`RUN_LOCK_LEASE_SECONDS`). Public `run_pipeline` wraps
`_run_pipeline`: a held lock returns `{"status":"locked"}` (second concurrent run never broadcasts);
released in a `finally`. Preview skips the lock. **Verified:** acquire→True, re-acquire→False,
release, acquire→True.

### 1.5 Retry/backoff in `_chat` *(done)*
`_completion_with_retry`: 3 attempts, exp backoff + jitter, only on transient
(timeout/conn/`{408,409,429,500,502,503,504}`); 4xx raises immediately. SDK auto-retry disabled
(`AsyncGroq(max_retries=0)`) so this is the single path; model fallback still wraps it. **Verified** by
hermetic unit tests (`tests/test_resilience.py`).

### 1.6 Per-source fetch timeout *(done)*
`_fetch_with_timeout` wraps every fetch in both `gather_all`s (`SOURCE_FETCH_TIMEOUT=25s`). `fetch_rss`
refactored to httpx-fetch bytes (real timeout + browser UA) then `feedparser.parse(content)`. **Verified
live:** a hung Anthropic listing page timed out at 25s and the run continued.

### 1.7 Abort on mass failure *(done)*
`rank()` retries empty batches, then raises `PipelineAbort` if scoring coverage `< MIN_SCORE_COVERAGE`
(0.5) — separating an API outage from a genuinely quiet day. Same guard if `summarize` returns zero
briefs. The wrapper catches `PipelineAbort` → admin alert + `{"status":"aborted"}`, no broadcast, no
empty-digest write.

### 1.8 Anomaly + dead-feed alerting *(done)*
Non-preview runs `_alert_admin` on 0-gathered, abort, or `delivery_failed`. `_check_source_health`
tracks per-source zero-streaks in `source_health`; flags a source returning 0 items for
`DEAD_FEED_DAYS=3` consecutive runs. **Verified:** streak flags 'B' only on the 3rd consecutive miss.

### 1.9 Selection-math unit tests *(done)*
`tests/` (hermetic `conftest.py` sets dummy env, forces dev DB; `pytest.ini` sets `asyncio_mode=auto`).
**19 tests:** selection math (`_source_group`, `_cap_fill`, `_rank_score`/`_brank_score`,
`_dedupe_clusters`, business two-tier `_select`) + the Groq retry path (`test_resilience.py`).
`requirements-dev.txt` adds pytest + pytest-asyncio. Run: `.venv\Scripts\python -m pytest`.

### 1.10 Collapse the fork *(deferred)*
Editions-loop refactor (gather once, rank+summarize per edition). Defer unless ≤2 days; until then apply
every Phase 1 fix to both files.

**Phase 1 exit:** local dev can't mutate prod · delivery failure loses nothing · scoring/summarize failure
aborts not broadcasts · concurrent runs → one broadcast · both editions on schedule with failures surfaced.

---

## Phase 3 — Weekly personalized PDF (value, before plumbing)

Prove a genuinely good, personalized weekly report on **hardcoded synthetic profiles**, then
concierge-validate willingness to pay. Highest-value unknown.

- **3.0 Lock the profile schema first** (NEXT_STEPS §8/§9). Business Q4 = existing `VALID_CATEGORIES`
  (Launch/Industry/Adoption/Policy/Productivity/Analysis) → personalization is a weighting on already-tagged
  items. **Decision: business-first.**
- **3.1 Generator:** one profile-conditioned LLM pass over the week's already-scored `articles_business`
  (and `articles`) items — synthesis (story arcs, the one thing to watch, role-specific talking point), NOT a
  recap. Must not invent stories. Distinct voice from the daily (may address the reader, but earn it with
  week × role specificity). Reuse `_chat`.
- **3.2 Render to PDF:** Jinja2 HTML → **WeasyPrint** (best output, clean in the Render Docker image; develop
  via Docker to avoid Windows GTK pain). Pure-python fallback: fpdf2. Source link per referenced item.
- **3.3 QA harness (§10):** citation/grounding check · LLM-as-judge rubric · swap test (contrasting profiles
  → visibly different reports) · golden-set regression · deterministic render/mail-client checks.
- **3.4 4–6 contrasting synthetic profiles**, deliver to admin/self only. *Gotcha:* synthetic profiles
  validate the generator, not the questionnaire.
- **3.5 Concierge:** hand-run for 3–5 real prospects; collect via Stripe **Payment Link** (subscription+trial)
  + manual entitlement (flip `paid`); Customer Portal handles the rest. The 20-paying milestone is reachable
  on Payment Links alone.

**Exit:** synthetic reports high-quality + grounded + swap-test passes; a few real prospects confirm pay
before any Phase 2 work.

---

## Phase 2 — Telegram-first onboarding & billing (PIVOTED 2026-06-04)

**No web app.** The entire user-facing flow runs in the bot (inline keyboards). Identity = Telegram
`chat_id`; email is a verified delivery attribute. This deletes the web-identity↔Telegram bind seam (the
riskiest part of the old plan). A small **static marketing landing page** comes later (acquisition only).
Reuses what's built (accounts/entitlement, mailer, profiles, PR-B delivery+weekly, admin console);
retires PR-A's web auth/bind (`web_api.py` magic-link/session/signup, `/start <token>`) — never committed.

Build order:
- **T1 — Telegram-first foundation.** Re-key `accounts._id` → `chat_id` (email = field). Add a
  conversation-state store (`bot_state` collection) and **`callback_query` handling** (inline-button taps)
  in `telegram.py`/the webhook. **Log the full chat transcript** (inbound at the top of `handle_update`
  before the command filter; outbound in `send`/`send_long`/`send_document`) to a `messages` collection
  `{chat_id, direction, kind, text, ts, message_id}` indexed `(chat_id, ts)` — best-effort, never raises.
  Retire `web_api.py` auth/bind routes.
- **T2 — In-bot onboarding flow.** `/start` → welcome → pick edition(s) (buttons) → questionnaire per
  edition (§9 inline keyboards; multi-select + "Done") → capture email → **6-digit code verify** (SMTP via
  `mailer`; code stored with expiry, e.g. via `tokens.py`) → create account (`pending_telegram` until paid).
- **T3 — Self-serve management (bot).** `/profile`, `/preferences` (edit editions / re-take a questionnaire),
  `/pause`, `/cancel`, `/status`.
- **PR-B — Per-user delivery + weekly** (already built): reconcile to chat_id keying; free tech-subscriber
  cutover = **3-day grace nudge, manual flip** (footer off until launch). Dockerfile already has WeasyPrint libs.
- **T4 (last) — Stripe billing via hosted links.** Gated by a `billing_enabled` flag (OFF now → onboarding
  auto-activates; `is_entitled` skips the `paid` check). When ON: `/subscribe` → Stripe-hosted **Checkout**
  (`mode=subscription`, `trial_period_days=7`, `client_reference_id=chat_id`, `success_url=t.me/<bot>`) URL;
  `/billing` → **Customer Portal** URL; `POST /stripe/webhook` (signature-verified, idempotent) mirrors Stripe
  → `set_paid`/status by chat_id and **the bot pushes the status message** (we own the chat_id). Mirror
  `checkout.session.completed` / `customer.subscription.updated|deleted` / `invoice.payment_failed`. NOT
  Telegram-native Payments (recurring only via Stars). Stripe = source of truth; our DB mirrors via webhook.
- **Admin tooling:** **no admin commands in the bot** — all admin monitoring *and* actions (grant, cancel,
  trigger a run, usage) live in the **T5 admin API + dashboard** (`ADMIN_KEY`). PR-A's admin Telegram console
  is retired (`POST /run` + `GET /usage` already exist as HTTP endpoints).
- **T5 — Admin API + light dashboard (operator tooling, NOT user-facing; after T1).** Read-only JSON gated by
  `ADMIN_KEY`: `/admin/stats|users|users/{chat_id}|users/{chat_id}/messages|usage|reports`. Optional thin
  dashboard = one FastAPI-served HTML page on top (no separate stack). Mutations stay in Telegram. Reads the
  `accounts`/`messages`/`llm_usage`/`reports` collections. Build API first; keep minimal (don't balloon, §11).

**Exit:** a user completes signup → questionnaire → email-verify → pay entirely in Telegram, and starts
receiving the correct edition(s); subscription changes via Stripe webhooks auto grant/revoke.

---

## Phase 4 — Acquisition & validation
Direct outreach to ~50 prospects (network + Singapore AI/dev community) · turn on sampling (trial + public
samples + money-back) · make the bot demoable in group chats (`/summarisemath` on a dropped arXiv link) ·
instrument the funnel · **measure month-2 retention — the win/lose signal.**

---

## Recommended resolutions to open decisions (NEXT_STEPS §12)
| Decision | Default |
|---|---|
| Trial | 7 days, card required |
| Tech weekly at launch? | Business-first |
| Collapse fork now? | Defer (ship fork) |
| Web stack | **Telegram-first — no web app** (pivot 2026-06-04); static marketing landing later |
| Both-edition weekly | Two PDFs (MVP), combined later |
| Pricing | $10 = whole product; `editions` = preference |
| Cross-edition daily dedup | Accept duplicates now |

---

## Progress log
- **2026-06-03 — Phase 1 COMPLETE** (branch `phase1-safe-daily`):
  - First batch: 1.1 dev/prod DB split, 1.2 tech preview, 1.3 deliver-then-mark-sent (both) + telegram
    delivery-success plumbing, 1.9 selection-math tests.
  - Second batch: 1.4 run lock (`runs`), 1.5 `_chat` retry/backoff, 1.6 per-source timeout + httpx `fetch_rss`,
    1.7 abort-on-mass-failure (`PipelineAbort` + coverage), 1.8 anomaly/dead-feed alerts (`source_health`).
    1.10 (fork collapse) deferred.
  - **Verified:** compile-check OK (dev + prod); **19 unit tests pass**; run-lock blocks concurrent
    acquisition + releases; dead-feed flags after 3 consecutive misses; tech `preview=True` runs end-to-end
    admin-only (per-source timeout fired on a hung feed and the run continued); prod DB untouched throughout.
  - **Files:** `app/config.py`, `app/db.py`, `app/main.py`, `app/scheduler.py`, `app/pipeline.py`,
    `app/pipeline_business.py`, `app/telegram.py`, `app/sources.py`, `render.yaml`, `.env.example`,
    `requirements-dev.txt`, `pytest.ini`, `tests/`, `CLAUDE.md`.
- **2026-06-04 — Phase 3 BUILT (admin/self-only) + Mistral recency fix shipped** (commits `a27fefc`,
  `d82a622` on `main`):
  - Mistral recency: `fetch_scrape`/`_extract_published` parse the article's "Month D, YYYY" date so
    scraped sources are recency-gated (fixed the back-catalogue flood); business lab lookback → 7 days.
  - Phase 3 weekly: `app/profiles.py` (schema + 6 synthetic profiles + `category_weights`),
    `app/weekly.py` (collect → select top-N per reader → `generate_weekly` (gpt-oss-120b + fallbacks)
    → WeasyPrint PDF → persistence), `app/weekly_qa.py` (content checks, swap gate, grounding judge,
    rubric judge, golden set), `reports` collection, `telegram.send_document`.
  - **Verified:** swap overlap 0.06–0.33; grounding judge adversarially proven; ~$0.001/PDF (~$0.003
    with QA); admin-only PDF delivery works; prod data untouched (read-only generation).
- **2026-06-04 — Phase 2 foundation started** (uncommitted at time of writing):
  - Decisions locked: Next.js (`web/`, hosted on **Vercel**) + FastAPI API · self-hosted magic-link +
    **in-house SMTP** (no third-party email API) · **no custom domain yet** (`WEB_BASE_URL` = Vercel
    URL) · billing last · $10/mo both editions, 7-day trial.
  - Built (stack-independent): tech questionnaire schema + edition-aware `validate_profile` /
    `questionnaire`; `app/accounts.py` + `accounts` collection (§8, email-keyed, entitlement gating);
    `app/tokens.py` (magic-link/bind tokens); `app/mailer.py` (in-house SMTP, HTML + PDF attachments);
    new config secrets. ~96 tests pass.
  - **Next:** auth API (magic-link request/verify via SMTP + session) → signup/profile/bind API +
    `/start <token>` → per-user delivery routing → weekly email → Next.js app → Stripe (last). See
    [STATUS.md](STATUS.md).

> ⚠️ **Deploy gate before any of this ships:** production must run with `APP_ENV=prod` (baked into
> `render.yaml`). The scheduler/delivery changes here only take effect on the next Render redeploy, which
> the user controls. **WeasyPrint** must also be added to `requirements.txt` + the Render Dockerfile
> (pango/cairo/glib) before the weekly PDF can render in prod.
