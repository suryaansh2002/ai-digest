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

### Phase 2 — onboarding API + Telegram bind + admin console (built; PR-A) — ⚠️ PARTLY SUPERSEDED
> **Note (2026-06-04 pivot):** the **web auth/bind** parts below (`web_api.py` magic-link/session/signup,
> `/start <token>`) are **retired** by the Telegram-first pivot — they were never committed. The **admin
> console** and `tokens.py` survive (token repurposed for the email code). See the decisions table.

The Phase 2 foundation was wired into an onboard→bind→entitle loop over HTTP + Telegram:
- **`app/web_api.py`** (mounted in `main.py`) — JSON API: `GET /questionnaire`, `POST /signup`,
  `POST /auth/request` + `GET /auth/verify` (magic-link → **stateless Bearer session token**),
  `GET /me`, `PUT /me/profile`, `PUT /me/editions`, `POST /me/telegram-link` (mints the
  `t.me/<bot>?start=<token>` deep link). `current_account` dependency gates the `/me*` routes.
- **`/start <token>` bind in `telegram.py`** — the web-identity↔Telegram seam: verifies the bind
  token, sets `telegram_chat_id`, activates if paid. **Legacy no-arg `/start` (free subscribe) is
  preserved.** Magic links are emailed via the in-house mailer (logged in dev until SMTP is set).
- **Interim admin Telegram console** — `/stats`, `/users`, `/user <email>`, `/grant <email>`
  (manual entitlement), `/pending` (signed-up-but-not-active). Gated by the existing `admin` flag.
- `tokens.py` gained a 30-day `SESSION` token. Verified end-to-end on the dev DB (signup → magic
  link → session → profile → telegram-link → bind → grant → entitled) + hermetic unit tests.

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
**PIVOTED 2026-06-04 → Telegram-first.** The whole user-facing flow (signup, questionnaire,
profile/preferences/settings, billing) runs **through the bot**. No web app. Reason: it removes the
fragile web-identity↔Telegram bind seam, meets users where delivery already happens, and is faster to
validate. (Supersedes the earlier "separate Next.js app" decision; see "Superseded" below.)

| Decision | Choice |
|---|---|
| User-facing surface | **Telegram bot only** (inline keyboards). **No web app.** A small **static marketing landing page** comes later (acquisition only — value prop, pricing, sample PDF, "Start on Telegram"); not an app, no auth/DB. |
| Account identity | **Telegram `chat_id`** (`accounts._id`). Email is a verified *delivery attribute*, not the identity. The bind seam is gone — chat_id is known the moment the user opens the bot. |
| Auth | **None / Telegram is the auth.** The user is authenticated by being in their Telegram chat. No magic-link, no sessions, no passwords. |
| Email capture | Asked in-bot, **verified with a 6-digit code** emailed via in-house SMTP and pasted back in chat. |
| Email (delivery) | **In-house SMTP** (no third-party email API) for the weekly PDF + the verification code. |
| Billing | **Stripe last** — when added, the bot sends **Stripe-hosted Checkout + Customer Portal URLs** (NOT Telegram-native Payments, which only does recurring via Stars). Manual `paid` (`/grant`) until then. |
| Pricing | **$10/mo, both editions included** (editions = a delivery preference) |
| Trial | 7 days, card required (on the Stripe Checkout) |
| Marketing site | **Static landing page, later** — single page, no backend; hosts the "Start on Telegram" CTA + sample PDF. `WEB_BASE_URL` is only for this, if/when built. |

### Superseded by the Telegram-first pivot (built in PR-A, now retired)
`app/web_api.py`'s magic-link auth (`/auth/request`, `/auth/verify`, sessions, `/me`, web `/signup`) and
the `/start <token>` bind in `telegram.py` are **replaced by the in-bot onboarding flow**. Retained and
reused: `accounts.py` (re-keyed to chat_id), `mailer.py`, `profiles.py` (the questionnaire-as-code now
drives inline keyboards), `tokens.py` (repurposed for the email-verification code), the admin commands,
and all of PR-B (delivery routing + weekly job).

---

## What's next (Phase 2 — Telegram-first, in order)
Already built and **reused**: the daily pipelines, PR-B delivery routing + weekly job (built, uncommitted),
`accounts`/entitlement, `mailer`, `profiles`, the admin console. Already built and **retired**: PR-A web
auth/bind (see "Superseded" above).

- [x] **(T1) Telegram-first foundation** — DONE. `accounts._id`=chat_id; `bot_state` + `messages` collections;
      full transcript logging (in/out); `callback_query` plumbing (`answer_callback_query`/`edit_reply_markup`);
      `billing_enabled` flag (off); retired `web_api.py` + admin/`/run`/`/cost` bot commands. (98→ tests green.)
- [x] **(T2) In-bot onboarding flow** — DONE. `app/onboarding.py` FSM: `/start` (state-aware) → pick edition(s)
      → questionnaire (inline keyboards, single/multi/skip, progress) → email → **6-digit code verify** (SMTP) →
      commit profile + `activate`. Resumes on drop-off. (Verified by an 11-step dev-DB simulation.)
- [x] **(T3) Self-serve management (bot)** — DONE. `/account` (status + Pause/Cancel/Resume/Billing/Preferences
      buttons), `/preferences` (change editions + re-take a questionnaire via the FSM's edit mode), `/weekly`
      (re-send latest report PDF), `/status`, `/pause`, `/cancel`. Final menu live:
      `/start /today /weekly /ask /preferences /account /help`. (Verified on dev DB.)
  - [ ] **(T3b) Edition-aware deep-read** — attach 🔎 Deep-read buttons to each delivered digest
        (callback `read:edition:date:idx`) + make typed `/summarise N` / `/ask` edition-aware. *(deferred sub-task)*
- [ ] **(PR-B) Per-user delivery routing + weekly job** — already built; reconcile to chat_id keying and wire
      in. **Decision (set):** free tech-subscriber cutover = **3-day grace nudge, MANUAL flip** (footer off
      until launch, then on for 3 days, then delivery → entitled-only). **Infra:** Dockerfile already
      installs WeasyPrint libs for prod PDF.
- [ ] **(T4, last) Stripe billing** — `/subscribe` → Stripe-hosted Checkout (subscription + 7-day trial,
      `client_reference_id = chat_id`) link; `/billing` → Customer Portal link; `POST /stripe/webhook`
      (signature-verified, idempotent) → `set_paid` by chat_id. Until then, `/grant` is manual entitlement.
- [x] **(T5) Admin API + dashboard (operator tooling — NOT user-facing) — DONE + ENHANCED.** `ADMIN_KEY`-gated
      JSON (`app/admin_api.py`, mounted in `main.py`) + a polished, self-contained dark dashboard at
      `GET /admin/ui` (sidebar nav, stat cards, CSS-only charts, user drawer; no external/CDN deps).
      - **Metrics:** `/stats` (status counts + comp/disabled + funnel signup→active→entitled + signups/day),
        `/usage` (by task/model/day + **top users by cost**), `/users/{id}/usage` (per-user LLM cost — the
        unbounded `/ask`/summarise spend, now **attributed** via a `user` field on `llm_usage`), `/engagement`
        (inbound msgs/day, active chats, top commands), `/delivery` (weekly delivered/held + recent digests).
      - **Live billing toggle:** `billing_enabled` is now a **runtime flag** (`app/runtime_flags.py` +
        `app_settings` collection), flipped from the dashboard with **no redeploy**; `/flags/billing` =
        on/off/default. `is_entitled` reads it live.
      - **Comp (bypass billing):** per-account `comp` flag for internal/friends — entitled even when billing is
        ON without paying (`/users/{id}/comp`).
      - **Activate/deactivate:** `pause`/`resume` (reversible, stops/starts deliveries) and `disable`/`enable`
        (hard ban — blocked from the bot in `telegram.handle_update`, never entitled). Plus `grant`, `cancel`,
        `run`, and force-send a held weekly (`/reports/{id}/send`).
      - Replaces the (retired) Telegram admin commands. New account fields: `comp`, `comp_note`, `disabled`.
- [ ] **(Later, separate) Static marketing landing page** — single static page (value prop, pricing, sample
      PDF, "Start on Telegram"); not an app. Acquisition only (Phase 4).

### `/start` flow (state-aware front door)
`/start` branches on the chat's state (state saved in `bot_state` so onboarding RESUMES, never restarts):
- **New user** → welcome + value prop → `[Get Started]` → onboarding FSM:
  1. pick edition(s) — `[Deep Tech] [AI for Professionals] [Both]`
  2. questionnaire (§9, one question/screen, inline buttons; multi-selects toggle + `[Done]`; for *Both*,
     business set then tech set)
  3. capture email (typed)
  4. **6-digit code** emailed (SMTP) → user types it back (`[Resend code]`)
  5. **done → `status: active`, first digest next morning. (Billing is OFF for now — no pay step.)**
     *When billing is enabled (T4), a `[Start free trial →]` Stripe Checkout step is inserted here and
     `active` then also requires `paid` (see Billing flow below).*
- **Active user** → home menu instead of onboarding: `[📰 Today] [📄 Weekly] [💬 Ask] [⚙️ Account] [✏️ Preferences]`
- **Onboarded but unpaid** → status + `[Start free trial →]` / `[Resume setup]`
- **Legacy free subscriber** (in `users`, no account) → grace nudge + `[Get Started]`

### Bot command menu (`setMyCommands`)
Curated user menu (autocomplete): **`/start` · `/today` · `/weekly` · `/ask` · `/preferences` · `/account` · `/help`**.
- **`/account`** = commercial layer (subscription/trial status, renewal, update card / cancel via Stripe Portal,
  change email, pause). **`/preferences`** = content layer (editions + questionnaire answers: role/topics/depth).
  Both also appear as buttons in the `/start` home menu.
- Deep-reading is via inline **🔎 Deep-read** buttons on each digest (callback = `edition,date,index`); typed
  `/summarise [N]` still works (resolves to the chat's most-recently-delivered digest) but is NOT in the menu.
- `/search` is **dropped**. `/yesterday`, `/summariseurl`, `/summarisemath`, `/subscribe`, `/billing`,
  `/pause`, `/cancel`, `/status` work when typed but live as **buttons under `/account` & `/preferences`**.
- **No admin commands in the bot** (decision 2026-06-04). All admin *monitoring and actions* (view users/
  usage/transcripts/reports, grant, cancel, trigger a run) live in the **T5 admin API + dashboard**
  (`ADMIN_KEY`-gated). PR-A's interim admin Telegram console (`/users`, `/grant`, `/pending`, `/stats`) and
  `/run`/`/cost` are **retired from the bot** (`POST /run` + `GET /usage` already exist as HTTP endpoints).

### Multi-edition reading (both-subscribers)
`/summarise`, `/ask` (and the old `/search`) are currently **tech-only** (they read `digests`/`articles`, not
the `_business` collections). T2/T3 make them **edition-aware**: deep-read buttons carry the edition; typed
`/summarise N` uses the last digest delivered to that chat; `/ask` searches across the user's editions.

### Entitlement & the `billing_enabled` flag
`is_entitled` gates delivery: **not `disabled`** + status `active` + (`paid.active` **only when billing is
enabled**, UNLESS the account is `comp`). `billing_enabled` is now a **live runtime toggle**
(`app/runtime_flags.py`, dashboard Settings tab → `/admin/flags/billing`) — flips paid enforcement on/off
with no redeploy; an unset override falls back to the `BILLING_ENABLED` env/config default. **OFF now:**
finishing onboarding is enough. **ON (after T4 Stripe):** also needs `paid.active` (mirrored from Stripe) —
except `comp` accounts (internal/friends) and `disabled` accounts (banned, blocked from the bot).

### Billing flow (T4 — Stripe, when enabled)
**Principle:** Stripe is the source of truth and **pushes** status via webhooks; our DB *mirrors* it; the bot
messages the user proactively (we own their `chat_id`). No polling, no web app — Checkout + Portal are
Stripe-hosted, the webhook is server-to-server, and updates reach the user through the bot.

1. **Start** — `/subscribe` (or `[Start free trial]` in `/account`) → backend creates a Stripe **Checkout
   Session** (`mode=subscription`, `trial_period_days=7`, $10/mo price, **`client_reference_id=chat_id`**,
   `success_url=https://t.me/<bot>`) → bot sends the hosted URL.
2. **Pay** — card entered on Stripe's page ($0 during trial) → redirect back to the bot.
3. **Confirm (webhook)** — `POST /stripe/webhook` `checkout.session.completed`: **verify signature**
   (`STRIPE_WEBHOOK_SECRET`), read `client_reference_id` (chat_id), store `stripe_customer_id` +
   `subscription_id` + `trial_end` + `current_period_end`, set `paid.active=true`, `status=active`.
   **Idempotent** (key on event id; Stripe retries).
4. **Notify** — handler calls `telegram.send(chat_id, "🎉 Trial started…")`. This is how the user gets the
   update — pushed from the webhook because we have the chat_id (no web redirect needed for confirmation).
5. **Monitor** — never poll; mirror Stripe's ongoing events: `customer.subscription.updated` (trial→active,
   renewal advances `current_period_end`), `invoice.payment_failed` (→ `past_due` + "update card via /billing"),
   `customer.subscription.deleted` (→ `paid.active=false`, stop deliveries + notify). `is_entitled` reads the
   mirrored `paid.active`, so delivery auto-reflects Stripe.
6. **Manage/cancel** — `/billing` → backend creates a Stripe **Customer Portal** session → bot sends the URL →
   user changes card / cancels there → Stripe fires `updated`/`deleted` → webhook updates our DB.
7. **See status** — `/account` reads the mirrored `paid` block (trialing · renews <date> · past_due · canceled).

**Linking** = `client_reference_id=chat_id` on the session + stored `stripe_customer_id` for reverse lookups.
**T4 provisioning:** Stripe secret key, the $10/mo price id, `STRIPE_WEBHOOK_SECRET`, and the webhook
registered in Stripe → `https://<render>/stripe/webhook`.

### Provisioning still needed before PR-B/C ship
SMTP creds (`SMTP_*`, `EMAIL_FROM`), `WEB_BASE_URL` (Vercel), `TELEGRAM_BOT_USERNAME` (for the bind
deep link). PR-A runs without them (magic link is logged; bind deep-link omits the URL if the username
is unset).

### Parked ideas / post-validation (not now)
- **Web search (Brave API).** Skip for the daily (selection quality is the bottleneck, not sourcing —
  search adds noise) and for the weekly (free-form search breaks the [n]-only grounding contract / trips
  the QA grounding judge). Best fit is the **interactive bot `/ask`** (+ a `/research` command): user-
  initiated, freshness matters, answers cite the fetched results. Possible later for weekly *enrichment*
  only as "search → add results to the grounded item pool → cite" (never mid-generation). Free tier ~2k
  q/mo covers the bot. Revisit post-validation.
- **Telegram-first vs web app (open re-evaluation).** Most of the product (signup, questionnaire,
  profile/preferences/settings, billing via Stripe-hosted links, admin) can run through the bot with
  inline keyboards + in-bot email-code verification, which would make identity Telegram-first and remove
  the fragile web-identity↔Telegram bind seam. A full Next.js app may not be needed — only a small static
  landing page for acquisition. See discussion; decision pending (would re-scope PR-A's web auth/PR-C).

---

## Provisioning needed (from the user)
- **SMTP credentials** (in-house email) — ✅ **provided** (`smtp.gmail.com:465`, app password, in `.env`).
  Used for the weekly PDF and the 6-digit verification code.
- **Stripe** — for T4 (later): account + test keys + a $10/mo product (subscription + 7-day trial).
- **Static landing assets** — later, for the marketing page (Phase 4): 2–3 Telegram screenshots + a sample
  weekly PDF (already generatable).

_No longer needed (Telegram-first pivot): `WEB_BASE_URL` / `TELEGRAM_BOT_USERNAME` for a web flow — there's
no web app or bind deep-link. `TELEGRAM_BOT_USERNAME` is already set and harmless; `WEB_BASE_URL` only
matters if/when the static landing page is built._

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
