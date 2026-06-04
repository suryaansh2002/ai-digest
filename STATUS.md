# STATUS.md — what's built, what's next

A current snapshot of the AI News Digest → paid product. Companion to [CLAUDE.md](CLAUDE.md)
(how to work safely), [Next Steps.md](Next%20Steps.md) (product roadmap / locked decisions), and
[EXECUTION_PLAN.md](EXECUTION_PLAN.md) (engineering execution + progress log).

_Last updated: 2026-06-04._

**Build sequence (locked):** `0 → 1 → 3 → 2 → 4`. We are **inside Phase 2** (Phase 3 built).

| Phase | What | Status |
|---|---|---|
| 0 | Both daily editions at acceptable quality | ✅ done (ongoing tuning) |
| 1 | Make the daily safe to charge for (dev/prod split, locks, retries, abort, alerts, tests) | ✅ done |
| 3 | Weekly personalized PDF (generator, PDF render, QA harness, persistence) | ✅ built — admin/self-only, not yet on cron |
| 2 | Signup, web app, auth, per-user delivery, billing | 🚧 in progress — backend foundation done |
| 4 | Acquisition & validation | ⬜ later |

Concierge validation (Phase 3.5) is **done** — that's what unlocked starting Phase 2.

---

## What's built

### Dailies (Phases 0–1) — live
- **Deep-tech digest** (`app/pipeline.py`): broadcasts to all subscribers, 7:00am SGT (23:00 UTC).
- **AI for Professionals / "business"** (`app/pipeline_business.py`): admin-only, 7:30am SGT (23:30 UTC).
- Phase 1 reliability: dev/prod DB split (`APP_ENV`), run locks, bounded Groq retries, per-source
  fetch timeouts, abort-on-mass-failure, dead-feed/anomaly alerts, preview mode, deliver-then-mark-sent.

### Mistral recency fix (shipped to `main`)
Scraped sources had no publish date, so recency anchored on first-scrape time and a source's whole
back-catalogue flooded the digest. `fetch_scrape` now extracts the article's `Month D, YYYY` date
(`app/sources.py:_extract_published`); business lab lookback widened to 7 days (date-gated). Takes
effect on the next Render redeploy.

### Phase 3 — weekly personalized report (built; admin/self-only)
Business-first. The paid headline value: a profile-conditioned **synthesis** (not a recap) of the
week's already-scored items.

- **`app/profiles.py`** — §9 questionnaire as code (business **and** tech), `validate_profile`
  (edition-aware), `questionnaire(edition)` (frontend-facing), `category_weights` (personalization
  lever), 6 synthetic business profiles.
- **`app/weekly.py`** — `collect_week_business` (read-only) → `select_for_profile` (top-N per reader)
  → `generate_weekly` (reasoning model + empty/citation fallbacks) → `render_weekly_pdf` (WeasyPrint,
  well-formatted A4) → `persist_report`. Citations are `[n]`-only; the Sources list is rendered from
  the cited items so links are always real.
- **`app/weekly_qa.py`** — QA harness (§10): deterministic `content_checks`, `swap_verdict`
  (personalization gate), `grounding_judge` (independent llama-70b; catches fabricated specifics),
  `rubric_judge` (5 dims), `judge_report`, `run_golden_set` (fixed-week regression).
- **Persistence:** `reports` collection — `_id = "<edition>:<recipient>:<week_end>"`, PDF stored
  inline (BSON binary) + recipient/profile/week-range/sources/QA verdict. `persist_report` /
  `get_report` / `list_reports`.

**Validation results:** swap-test overlap 0.06 (contrasting profiles) – 0.33 (real week); grounding
judge adversarially proven (catches injected fake figures/dates, no false-positives on analysis);
cost ~**$0.001** per PDF, ~**$0.003** with full QA. All `llm_usage`-tracked (0 missing). Telegram PDF
delivery (`send_document`) verified.

### Phase 2 — backend foundation (built; stack-independent)
- **`app/accounts.py`** + **`accounts` collection** — canonical §8 user, **email-keyed**. Separate
  from the legacy chat_id-keyed `users` (bot subscribers, no email to migrate). `editions[]`,
  `status`, `paid{}`, `profile{tech,business}`, `telegram_chat_id`. `is_entitled` / `editions_to_deliver`
  gate delivery (paid + active + bound). CRUD/state helpers (create/bind/set_profile/set_paid/…).
- **`app/tokens.py`** — stdlib HMAC signed/expiring tokens for magic-link login + Telegram bind.
- **`app/mailer.py`** — in-house SMTP sender (stdlib `smtplib` in a thread; STARTTLS/SSL), HTML +
  PDF attachments; returns False (no raise) when unconfigured so auth can log the link in dev.
- **Config** — new env secrets: `AUTH_SECRET`, SMTP (`SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/
  `SMTP_PASSWORD`/`SMTP_STARTTLS`, `EMAIL_FROM`), `WEB_BASE_URL`, `TELEGRAM_BOT_USERNAME`.

**Tests:** ~96 hermetic tests pass (`tests/test_weekly.py`, `test_weekly_qa.py`, `test_accounts.py`,
`test_tokens.py`, `test_mailer.py`, `test_selection.py`, `test_resilience.py`).

---

## Architecture decisions (locked for Phase 2)
| Decision | Choice |
|---|---|
| Web stack | **Separate Next.js app** (in `web/`, hosted on **Vercel**) + FastAPI JSON API, shared Mongo |
| Auth + email | **Self-hosted magic-link** + **in-house SMTP** (no third-party email API) — login links AND weekly PDFs |
| Custom domain | **None yet** — `WEB_BASE_URL` = the Vercel URL until one is added |
| Billing | **Stripe last** — manual `paid` flag until then |
| Pricing | **$10/mo, both editions included** (editions = a delivery preference) |
| Trial | 7 days, card required |
| Account identity | Email (`accounts._id`); Telegram bound later via `/start <token>` |

---

## What's next (Phase 2, in order)
1. **Auth API** — `POST /auth/request` (email → magic link via the in-house SMTP mailer) +
   `GET /auth/verify` (token → session cookie/JWT) + `GET /me`. *(email console-logged until SMTP is set)*
2. **Signup / profile / bind API** — `POST /signup` (email + editions + questionnaire → account);
   profile read/update; generate a Telegram bind token; **`/start <token>` binding** in `telegram.py`
   (sets `telegram_chat_id`, activates if paid).
3. **Per-user delivery routing** — deliver each edition's daily to `active && paid` accounts by
   `editions[]`; replace broadcast-all (tech) + admin-only (business). **Decision needed here:** the
   cutover for existing free tech-digest subscribers (hard cutover vs grace-period nudge).
4. **Weekly PDF email** via the in-house SMTP mailer (attach/deliver to the account email).
5. **Next.js app (`web/`)** — marketing landing (Telegram screenshots + sample PDF), signup flow
   (email → edition → questionnaire), magic-link login, preferences page, Telegram-connect step.
6. **Stripe billing (last)** — Checkout (subscription + trial) + Customer Portal + signature-verified
   idempotent webhooks → set `paid`/`status`.
7. **Interim admin Telegram commands** — `/users`, `/grant`, `/pending`, `/stats`.

---

## Provisioning needed (from the user)
- **SMTP credentials** (in-house email): `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and
  an `EMAIL_FROM` address — e.g. a Gmail account with an **app password** (works fine at validation
  scale). No domain/DNS setup required.
- **`WEB_BASE_URL`** = the **Vercel** deployment URL (no custom domain yet — baked into magic-link +
  connect URLs; swap to a custom domain later when you add one).
- **`TELEGRAM_BOT_USERNAME`** for the `/start` deep-link (can be fetched via `getMe`).
- **Stripe** — later: account + test keys + a $10/mo product.
- **Landing assets** — 2–3 Telegram screenshots; a sample weekly PDF (generated).

---

## How to run / test
- Always use the venv: `.venv/bin/python`, `.venv/bin/uvicorn`. Dev DB is the default (`ai_digest_dev`).
- Compile check: `.venv/bin/python -c "from app.main import app; print('ok')"`.
- Tests: `.venv/bin/python -m pytest -q` (install dev deps once: `pip install -r requirements-dev.txt`).
- **Weekly PDF render needs the lib path on macOS:** `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`.
- **Safe weekly test:** generate against the real week **read-only** (`APP_ENV=prod`, queries only) and
  deliver **admin-only** (`settings.telegram_chat_id`). Never broadcast. Helper: `send_weekly_pdfs_test.py`.

## ⚠️ Safety (unchanged — see CLAUDE.md)
Mongo cluster is shared with prod; `APP_ENV` selects the DB (dev default). Never broadcast without
explicit approval; test admin-only. Never call a non-preview `run_pipeline()` to "test."
