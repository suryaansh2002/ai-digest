# NEXT_STEPS.md — Execution Roadmap (POC → first paying users)

Actionable build roadmap for taking the AI News Digest from a working two-edition POC
to a **paid product validated by real customers**. This is the *what to build next and in
what order* reference. Read alongside:

- [`CLAUDE.md`](CLAUDE.md) — operational conventions + the shared-prod-DB safety rules (still authoritative).
- [`README.md`](README.md) — user-facing docs.
- [`ROADMAP.md`](ROADMAP.md) — the original POC→product strategy. **This file supersedes its sequencing
  and several of its assumptions** (see "What changed vs ROADMAP.md" below).

> **For Claude Code:** Treat the "Hard constraints & safety" section as non-negotiable on every
> task. Each phase has an objective, a task checklist, acceptance criteria, and gotchas. Do not
> reorder phases. When a task touches the shared production database, stop and follow `CLAUDE.md`.

---

## 0. North Star & success criteria

**This is a validation effort, not a scale effort.** Everything below is sized for the first
~20 customers, not 10,000.

- **Win condition:** 20 users paying **$10/month** and still subscribed after **2 months**.
- **The real metric is month-2 retention**, not signups. Signups prove curiosity; re-payment proves value.
- **Optimize for:** proving the value is real and that people will pay, on the shortest reliable path.
- **Explicitly NOT optimizing for:** scale, polish, multi-tenancy, or architectural purity (yet).

If a task does not move "a real person pays and stays," it is probably premature. See §11 (Non-goals).

---

## 1. Product decisions (LOCKED — do not relitigate)

| Decision | Value |
|---|---|
| Pricing | **$10/month**, paid-only. **No free tier.** |
| Editions / tracks | **Deep Tech** (researchers/engineers) and **AI for Professionals** (non-technical-but-substantive). **A user may subscribe to one OR both.** |
| Headline paid value | **Weekly personalized PDF report**, delivered by **email**. |
| Secondary value | **Interactive Telegram bot** (`/ask`, `/summarisemath`, deep-read, search). |
| Bundled bonus | **Daily digest** on Telegram (free everywhere, so NOT the headline — bundled). |
| Personalization | **Profile-conditioned generation** of the weekly PDF. Segmentation by a structured profile. **No per-user ML, no per-user daily scoring.** Daily stays shared per edition. |
| Channels | **Telegram** = daily digest + bot. **Email** = weekly PDF. |
| Signup inputs | Mandatory **email + Telegram**, choose a track, fill a **structured questionnaire** (single/multi-select; see §9). |
| Free text | **One optional** open field at signup, used mainly for *discovery* (learn what to add to the questionnaire), treated as **data, never instructions**, if fed to any LLM. |
| Sampling (no free tier) | **Card-required free trial** + **public sample artifacts** on the landing page + **money-back first month** (policy, not infra). |

### Value-stack messaging (load-bearing)
The daily digest is the **weakest** paid element because equivalents are free (TLDR, Superhuman, etc.).
**Lead all positioning with the weekly personalized report + the interrogable bot.** Frame the daily as
"and a daily to stay current." If a prospect thinks "I'm paying $10 for a daily AI digest," they bounce.

---

## 2. Hard constraints & safety (apply to EVERY task)

These come from `CLAUDE.md` and the move to a paid product. Violating them can spam paying users or
corrupt production.

1. **The MongoDB is shared with production.** Local runs read/write the **live** DB. Never drop
   collections, reset `sent` flags, or bulk-mutate casually. **(Phase 1 fixes this — see §4.)**
2. **Never call `run_pipeline()` / `broadcast_long()` to "test."** They broadcast to ALL subscribers.
   Test only via the **admin-only, read-only preview** (`preview=True`, admin chat `8627097278`, no DB writes).
3. **Never broadcast without explicit user approval.** Preview → user reviews in Telegram → user approves → real run.
4. **Secrets live in `.env`** (gitignored): `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_*`, `API_KEY`. Tuning lives in `config.yaml`.
5. **Never store card/payment data.** All payment capture happens on Stripe-hosted pages (Checkout/Portal). See §5/§6.
6. After edits: compile-check `.venv/bin/python -c "from app.main import app; print('ok')"`. Restart the server after editing `config.yaml`.
7. Use the venv (`.venv/bin/python`, `.venv/bin/uvicorn`), never system Python.

---

## 3. Build sequence (the ordering matters)

> **0 → 1 → 3 → 2 → 4.** Phase 3 (the PDF) deliberately comes **before** Phase 2 (web app/billing).

| Phase | Goal | Why this position |
|---|---|---|
| **0** | Both daily editions hit acceptable quality | In flight; prerequisite to everything. |
| **1** | Make daily delivery **trustworthy enough to charge for** | Can't charge for an unreliable daily; fixes the shared-DB footgun. |
| **3** | Build + QA the **weekly PDF**, validate willingness-to-pay (concierge) | The PDF is the riskiest, highest-value unknown — validate it before building plumbing. Has **no hard dependency** on signup (use hardcoded synthetic profiles). |
| **2** | **Productionize** signup + web app + automatic billing | Build the real plumbing only once the value is proven. Until then: concierge + Stripe Payment Links + manual entitlement. |
| **4** | Acquisition + validation | Direct outreach first; word-of-mouth is wave two. Measure month-2 retention. |

**Key principle:** validate with *manual* (concierge + Payment Links), then *productionize* (Phase 2 web app).
Both are correct at their stage; do not build the Phase 2 web app to take your first dollar.

---

## 4. Phase 1 — Make the daily safe to charge for

**Objective:** the daily digest can never (a) silently ship garbage, (b) lose items, (c) double-send,
or (d) be corrupted by local development. Apply to **both** `pipeline.py` and `pipeline_business.py`.

### Tasks
- [ ] **Split the dev DB from prod.** Highest priority. Introduce a separate database/connection
      for local development so local runs cannot read/write the live cluster. (Env-selected
      `MONGO_DB` / connection; default to a dev DB unless an explicit `prod` flag is set.)
- [ ] **Mark `sent` only after successful delivery.** In business `run_pipeline`, the
      `articles_business.bulk_write({sent: True})` currently runs **before** `_send_admins`. If
      delivery fails, items are marked sent and lost forever (sent-based dedup never resurfaces them).
      Reorder: deliver first, mark `sent` on success. (Accept the small re-send risk over the loss risk.)
- [ ] **Run lock / idempotency.** Add a per-`(edition, date)` lock (e.g. `find_one_and_update` on a
      `runs` collection) so overlapping scheduled + manual runs cannot double-broadcast.
- [ ] **Retry/backoff in `_chat`.** Bounded retries with jitter on transient 429/5xx.
- [ ] **Per-source fetch timeout.** Wrap each fetch in `asyncio.wait_for` so one hanging feed can't
      stall the whole morning run.
- [ ] **Abort, don't ship, on mass failure.** Distinguish "API failed" from "model says mediocre":
      if a whole scoring batch returns no scores (currently everything silently defaults to 50 → below
      floor → empty digest), retry, and if scoring broadly fails, **abort the run**. Same for `summarize`
      (if all briefs come back empty, do not broadcast).
- [ ] **Anomaly + dead-feed alerting (dead-man's switch).** Post run stats to the admin chat when
      something looks wrong: 0 gathered, mass-scoring-failure, send error, or a source that has
      returned 0 items for N consecutive days.
- [ ] **Schedule the business edition.** It is admin-only/manual today; both editions must fire on cron automatically.
- [ ] **(Optional, judgment call) Collapse the fork.** `pipeline_business.py` is a fork of
      `pipeline.py` (identical algorithm, different config). The clean long-term fix is the editions
      loop (gather once, rank+summarize per edition) per `ROADMAP.md`. **Do this only if it's ≤ ~2 days;
      otherwise ship the fork and pay the maintenance tax until after validation.** If deferred, apply
      every fix above to BOTH files.
- [ ] **A few unit tests on selection math** (`_rank_score`/`_brank_score`, `_dedupe_clusters`/
      `_bdedupe_clusters`, `_cap_fill`, two-tier strong/weak). Pure functions, no network — cheap
      insurance against silently shipping a bad digest. (This is the ONLY testing investment for now.)

### Acceptance criteria
- Local development cannot mutate the production database.
- A simulated delivery failure leaves affected items eligible for the next run (not lost).
- A simulated scoring/summarize failure aborts the run instead of broadcasting an empty/garbage digest.
- Two concurrent runs result in exactly one broadcast.
- Both editions run on schedule; failures surface in the admin chat.

### Gotchas
- The dedup invariant is **sent-based**: only `sent:true` items are skipped; inserted-but-unsent items
  stay eligible (intentional — see `CLAUDE.md`). Do not change this.
- Recency is per-source (`_lookback_hours_for` / `_blookback`); date-less items anchor on `fetched_at`.

---

## 5. Phase 3 — Weekly personalized PDF (value first)

**Objective:** prove you can generate a genuinely good, genuinely personalized weekly report — using
**hardcoded synthetic profiles**, before any signup infrastructure exists — then concierge-validate that
people will pay for it.

### 5.1 Build the generator
- [ ] **Lock the profile schema first** (see §8 data model + §9 questionnaires). The generator's input
      contract must match what real signups will later produce, so synthetic profiles don't drift from reality.
- [ ] **Hardcode 4–6 deliberately-contrasting synthetic profiles** chosen to stress personalization
      (e.g. non-technical sales leader / low fluency vs. ML researcher / RL+interpretability / deep).
- [ ] **Generator = one profile-conditioned LLM pass over the week's already-scored items.** Source the
      week's items from `articles_business` / `articles` (already scored, briefed, categorized). The
      generator **must not invent stories** — it synthesizes from the week's selected items only.
- [ ] **Output is synthesis, not recap.** The weekly's job over the daily is *pattern + connection +
      "so what for you"*: connect related items into story arcs, surface the one thing to actually watch,
      and give a role-specific talking point. A re-list of the dailies is a failure.
- [ ] **Different voice contract from the daily.** The daily bans second person and advice; the weekly is
      explicitly "so what for *you*" and may address the reader — but it must earn it with specificity
      (week-specific × role-specific), never generic productivity tips.
- [ ] **Render to PDF**, formatted as a proper report. Include source links for every item referenced
      (anti-hallucination + link-first legal posture).
- [ ] **Make it deliver to the admin/email-to-self for testing**, never to users in this phase.

### 5.2 QA harness (see §10 for the full framework)
- [ ] Citation/grounding check (every claim traces to a source item).
- [ ] LLM-as-judge rubric scoring each report.
- [ ] Swap test (contrasting profiles must produce visibly different reports).
- [ ] Golden-set regression (fixed `profile × week` cases re-run after any prompt/code change).
- [ ] Deterministic render checks (generates without error, sane page count, valid links, renders in real mail clients).

### 5.3 Concierge validation
- [ ] Once reports clear your bar on synthetic profiles, **hand-run the generator for 3–5 real prospects**
      (set their profile from a quick informal conversation), email them the PDF.
- [ ] If they say "yes, I'd pay," collect via a **Stripe Payment Link** (subscription mode + trial) +
      **manual entitlement** (flip `paid` on the user doc). Stripe **Customer Portal** handles cancel/card/invoices.
- [ ] You can potentially reach the **20-paying milestone entirely on Payment Links + manual entitlement.**
      Phase 2 is the productionization, not a prerequisite.

### Acceptance criteria
- Synthetic-profile reports are (a) high quality by your own read, (b) grounded (citations check out),
  and (c) visibly different across contrasting profiles (swap test passes).
- At least a few real prospects confirm willingness to pay before any Phase 2 work begins.

### Gotchas
- **Synthetic profiles validate the generator, NOT the questionnaire.** They tell you "given a profile,
  is the output good." Whether the questionnaire captures the *right* levers is a separate question that
  only real users answer (later). Don't conflate them.
- **PDF quality is downstream of daily selection quality.** Garbage items in → no generation saves it.
  Phase 0/1 selection quality is half of PDF quality.
- Email-attached PDFs render differently in Gmail vs Apple Mail vs mobile — test across clients.

---

## 6. Phase 2 — Productionize signup, web app & billing (AFTER validation)

**Objective:** replace concierge + manual entitlement with a real self-serve flow, **only once the value
is validated.** Build the *thinnest real* version using managed/hosted pieces. Timebox it — this is the
phase that balloons into months if you build a polished SaaS dashboard.

### Tasks
- [ ] **Auth: passwordless magic-link.** Email is already the identity; do not build password auth.
      **DECIDED: self-hosted** magic-link (signed tokens in `app/tokens.py`) rather than a managed
      provider — fewer vendors at this scale.
- [ ] **Web signup flow:** email + track selection + the structured questionnaire (§9) + the one optional
      free-text field → store the profile (§8).
- [ ] **Telegram bind via `/start` deep-link token** (critical — see gotcha). Onboarding order:
      sign up (magic link) → pay (Checkout + trial) → questionnaire → **connect Telegram** (`/start <token>`
      binds `telegram_chat_id`) → `active`.
- [ ] **Billing: Stripe, three pieces.**
      - Checkout in **subscription mode** with `trial_period_days` (card required on trial — better validation signal).
      - **Customer Portal** for self-serve cancel / update card / invoices (no billing UI to build).
      - **Webhooks** (`checkout.session.completed`, `customer.subscription.updated/deleted`,
        `invoice.payment_failed`) → set `paid` / `status` in Mongo. Verify webhook signatures; make handlers idempotent (Stripe retries).
      - **Money-back** = a stated policy + Stripe's one-click refund. No build required.
- [ ] **Per-user delivery routing.** Replace `_send_admins` / broadcast-all: for each edition, send that
      edition's daily to every `active && paid` user with that edition in `user.editions` (a both-user gets
      both dailies); send each subscribed edition's weekly PDF to their email. Iterate `user.editions` —
      never a singular field.
- [ ] **Email delivery infrastructure.** **DECIDED: in-house SMTP** (`app/mailer.py`, stdlib smtplib —
      no third-party email API) for magic links + the weekly PDF. A mailbox + app password suffices at
      validation scale; revisit a transactional provider only if deliverability/volume demands it.
- [ ] **Profile management page** (authenticated): prefilled multi-selects, overwrite the `profile` doc on save.
- [ ] **Stack:** minimize the number of stacks. Either extend the existing FastAPI service (Jinja pages +
      Stripe webhooks + managed auth) or run a separate Next.js app sharing the same Mongo. Solo dev →
      fewest moving parts; stay in FastAPI unless you want the JS ecosystem.

### Acceptance criteria
- A new user can sign up, pay (with trial), complete the questionnaire, bind Telegram, and start receiving
  the correct edition — without manual intervention.
- Subscription state changes (cancel, payment failure, trial end) automatically grant/revoke access via webhooks.

### Gotchas (read before coding)
- **A Telegram username is NOT a delivery address.** A bot cannot message a user by `@username` and cannot
  initiate a conversation — Telegram blocks this by design. The bot only gets a `chat_id` after the user
  messages it first. So the web form's username field is **cosmetic/for reference**; the real delivery key
  (`telegram_chat_id`) is captured via the `/start <token>` handshake. This binding (web identity ↔ Telegram
  identity) is the most fragile seam in the system — design it carefully.
- Never touch card data; Stripe-hosted pages handle it.
- Existing `/start` users already have chat_ids — preserve that path; the web flow just ends in the same handshake.

### Admin tooling / dashboard (admin-only — gate hard)
This surface can grant access, cancel, refund, and edit profiles, so it must sit behind a strict admin check.
Don't over-build it; sequence it in two stages.

- **Interim (usable NOW during validation — near-zero infra):** extend the existing admin Telegram commands
  (`/run`, `/cost`) with `/users`, `/user <id>`, `/grant <id>`, `/pending`, `/stats`. Naturally gated by the
  existing `admin:True` check; works from your phone. Most important view: **`/pending`** — users who signed
  up + paid but never completed the `/start` handshake receive nothing and must be chased.
- **Proper (Phase 2):** an admin-only area *inside* the web app — same magic-link auth (admin role), same
  Mongo, no new stack. Surface per user: status (esp. `pending_telegram`), paid/trial state + renewal date,
  `editions`, last delivery result, per-user `/ask` usage (the one unbounded cost). Actions: grant/revoke,
  pause/cancel, edit editions/profile, resend the Telegram connect link, manually (re)send a weekly PDF.
- **Do NOT build a standalone dashboard app** — it rides on the Phase 2 web app for free.
- **Command menu visibility (`setMyCommands` + scopes):** the `/` typeahead only shows commands registered
  via `setMyCommands` — *not* everything the bot handles. Register a small curated **user subset** (e.g.
  `/today`, `/ask`, `/search`, `/help`); unregistered commands (e.g. `/summarisemath`, `/summariseurl`) still
  work when typed. Use **command scopes** to give the admin a fuller menu: `BotCommandScopeDefault` (or
  all-private-chats) = user subset; `BotCommandScopeChat` for the admin chat (`8627097278`) = user **+** admin
  commands. A more specific scope **replaces** the default (lists don't merge), so the admin's scoped list must
  also include the user commands. This is also how `/run`, `/cost`, `/grant`, etc. stay out of every normal
  user's menu. Call `setMyCommands` at startup and whenever the sets change.

---

## 7. Phase 4 — Acquisition & validation

- [ ] **Direct outreach to ~50 prospects.** Your first 20 are *not* word of mouth — that's wave two.
      Source: your network + the Singapore AI / dev community (meetups, group chats).
- [ ] **Turn on the sampling mechanism** (trial + public samples + money-back) so word of mouth can function
      behind the paywall.
- [ ] **Make the bot demoable in group chats** — `/summarisemath` on a dropped arXiv link is a word-of-mouth trigger.
- [ ] **Instrument the funnel** (signups, trial→paid, month-1 → month-2 retention).
- [ ] **Measure month-2 retention.** That is the win/lose signal.

---

## 8. Canonical data model

One user document (extend the existing `users` collection). Editing a profile = overwrite + bump timestamp.

```
users:
  _id                       # generated user id
  email                     # identity (magic-link auth)
  telegram_username         # display / reference only
  telegram_chat_id          # REAL delivery key — set via /start <token> handshake
  editions: ["tech"] | ["business"] | ["tech","business"]   # ARRAY — a user can take BOTH
  status: "pending_telegram" | "active" | "paused" | "canceled"
  paid: { active: bool, plan, trial_end, current_period_end, stripe_customer_id, stripe_subscription_id }
  profile: { tech: {...}, business: {...} }   # keyed by edition; one block per subscribed edition (see §9)
  profile_updated_at
  created_at
  admin: bool               # existing
```

Collections in play: `articles`, `articles_business`, `digests`, `digests_business`, `users`, `llm_usage`,
plus new: `runs` (run locks), and a weekly-report collection (e.g. `reports` keyed by `(user_id, week)`).

### Multi-edition (both tracks) users
A user may subscribe to one or both editions (`editions: ["tech","business"]`). **Architect for this from
the start** — cheap now, painful to retrofit — and stay forward-compatible to a 3rd edition. Never assume a
singular edition anywhere in routing, the dashboard, the profile, or the weekly generator.

- **Profile:** keyed by edition. A both-user fills *each* subscribed edition's questionnaire (§9) once,
  stored under `profile.tech` / `profile.business`. One-time friction an engaged both-user will accept.
- **Daily:** a both-user receives *both* morning digests on Telegram. Known wrinkle: a big story can appear
  in both editions the same day with different framing → seen twice. **Recommended now: accept it** (framings
  differ, volume is low). Cross-edition daily dedup is a later refinement, not a validation blocker (§12).
- **Weekly PDF — decision:** two separate PDFs (simplest; reuse per-edition generation) vs one **combined**
  report (better UX, but the generator must synthesize across both source pools + a merged profile).
  MVP = two; target = combined (§12).
- **Billing/packaging — decision:** recommended now is **$10 = the whole product**, both editions included,
  `editions` is just a delivery preference (one subscription). Per-edition / bundle pricing is a later lever (§12).
- **Delivery & scheduler:** pipelines already run per-edition; delivery iterates each user's `editions`
  (for each edition, send to users with that edition in `editions`).

---

## 9. Signup questionnaires (structured; lock these before Phase 3)

Rule used: every question must change what the PDF says, or it's cut. Single/multi-select only, **plus one
optional free-text field** ("Anything specific you want us to cover or watch for?") — optional, last,
treated as data not instructions if it reaches the generator.

### Business / "AI for Professionals" (5 questions)
1. **Your role** (single): Founder/exec · Product · Eng/technical lead · Sales/BD · Marketing · Operations · Strategy/consulting · Finance/legal · Other
2. **Why you're here** (pick ≤2): Stay conversant · Use AI in my own work · Make strategic/buying calls · Lead my team's AI adoption · Spot opportunities/threats
3. **How deep should we go** (single — sets jargon level): New to it · Use consumer tools · Comfortable, use several · Power user, go technical
4. **What you most want** (multi — **maps directly to the existing category taxonomy**): Product/feature launches · Industry & funding moves · Real adoption case studies · Policy/regulation · Practical how-to-use-it · Big-picture analysis
5. **Industry** (single, optional): SaaS/tech · Finance · Healthcare · Retail/CPG · Media/marketing · Manufacturing/logistics · Professional services · Public sector · Other

> Q4's options are exactly the business `VALID_CATEGORIES` (Launch/Industry/Adoption/Policy/Productivity/Analysis).
> The answer becomes a weighting on items already tagged — the personalization lever plugs into existing infra.

### Tech / research-heavy (5 questions)
1. **Your role** (single): Researcher/scientist · ML engineer · SWE building with AI · Technical founder · Student/learner · Enthusiast
2. **Subfields** (multi — the main lever): LLMs/NLP · Vision · RL · Multimodal · Agents/tool-use · RAG/retrieval · Training & optimization · Interpretability/safety · Inference/serving/systems · Robotics
3. **Depth** (single): High-level current · Deep technical detail
4. **Stack you use** (multi): PyTorch · JAX · HF Transformers · vLLM/inference · LangChain/LlamaIndex · local models · OpenAI/Anthropic APIs
5. **What you most want** (multi): Model releases · Papers/methods · OSS tools/repos · Benchmarks/evals · Safety/alignment · Applied engineering

---

## 10. PDF quality framework (Phase 3 detail)

Layered from cheapest/automatic to most-human. The interactive commands and daily already prove you have
the taste; enforce it mechanically here because the PDF is per-user and can't all be hand-read at scale.

1. **Constrain + cite (anti-hallucination).** Forbid inventing stories; make the generator cite the source
   item id behind each point; programmatically verify every cited item exists and its specifics (figures,
   names, dates) match the source. Put source links in the PDF.
2. **LLM-as-judge rubric (scalable gate).** A separate grader scores each report on: groundedness,
   specificity (week-specific vs generic), personalization fit (matches profile), voice (analyst, not
   listicle-slop), completeness. Low scorers are held for human review before sending.
3. **Swap test (real personalization).** Generate one week across contrasting profiles and diff: which items
   are featured + how they're framed must differ. If a sales leader and a researcher get the same report,
   personalization is fake.
4. **Golden-set regression.** Fixed `(week items + profile)` cases; re-run + judge + spot-check after any
   prompt/code change so edits can't silently degrade quality.
5. **Deterministic render/delivery checks.** Generates without error, sane page range, valid links, renders
   in real mail clients; dry-run-generate for all profiles before a real send and alert on any failure.
6. **Human gate early (concierge = QA loop).** At 20 users, read every PDF before sending — that builds the
   rubric and catches what automation misses. Later the judge pre-screens and you review only flagged ones.

---

## 11. Explicit non-goals (do NOT build until after validation)

- Full custom subscription/billing logic (use Stripe; manual entitlement until Phase 2).
- A polished web app / **standalone** admin dashboard. Build the thinnest real flow; for admin, use the
  interim Telegram commands now and an admin area *inside* the Phase 2 web app later (see §6).
- Per-user ML personalization, embeddings, per-user daily scoring (editions stay shared-scored).
- Distributed job queue / multi-node scheduler (in-process APScheduler is fine at this scale).
- Full test suite / CI (exception: the selection-math unit tests in §4).
- Custom-interests premium tier, accounts beyond magic-link, multi-channel beyond Telegram + email.

**Light/ongoing (low priority at 20 users, but keep in mind):**
- Content/legal posture: keep summaries **link-first + short/transformative**; respect robots.txt/ToS; do
  not expand scraping beyond current sources. (You mostly already comply.)
- A per-user daily `/ask` quota as cheap cost insurance (the reasoning-model commands are the only unbounded cost).

---

## 12. Open decisions (resolve as you go)

- [ ] **Trial mechanics:** length (7 vs 14 days) and card-required-on-trial (recommended: yes, for signal).
- [ ] **Does the tech edition get the paid weekly PDF at launch, or business-first?** Business-first matches
      positioning and means you only need the business questionnaire to launch — less to build.
- [ ] **Collapse the business fork now or after validation?** (§4 — do it only if ≤ ~2 days.)
- [ ] **Web stack:** extend FastAPI vs separate Next.js.
- [ ] **Public sample artifacts:** which past daily(s) + which sample weekly PDF to show on the landing page.
- [ ] **Weekly PDF for both-edition users:** two separate PDFs (simplest) vs one combined report (better UX). MVP = two; target = combined.
- [ ] **Packaging/pricing for both editions:** $10 = whole product (both included, `editions` = preference) vs per-edition / bundle pricing. Recommended now: one price, editions are a preference.
- [ ] **Cross-edition daily dedup:** for both-users, suppress a story in one edition if it appeared in the other that day? Recommended now: accept duplicates; refine later.
- [ ] **Admin dashboard scope:** interim Telegram commands only vs full web admin area (Phase 2).

---

## 13. What changed vs ROADMAP.md

`ROADMAP.md` assumed free shared editions, email-first for *reach*, and per-user personalization as a later
premium tier. This file reflects later decisions:

- **Paid-only, no free tier, $10/mo** (was: free editions, reach play).
- **The weekly personalized PDF is the paid differentiator** (was: editions + email as the v1 surface).
- **Build the PDF (value) before the web app (plumbing)**; validate with concierge + Payment Links.
- **Personalization arrives now, but as profile-conditioned generation of the weekly PDF** — not the
  deferred per-user ML tier, and not on the daily.

---

## 14. Key files & functions (codebase reference)

- `app/pipeline.py` — tech edition pipeline. Key: `run_pipeline`, `gather_all`, `dedupe_against_db`, `rank`,
  `_score_batch`, `summarize`, `render_md`, `_rank_score`, `_dedupe_clusters`, `_cap_fill`, `_source_group`,
  `_chat`, `_detect_duplicates`, `_lookback_hours_for`, `_recency_boost`, plus on-demand commands
  (`summarise_url`, `summarise_math`, `answer_question`, `search_articles`, `usage_summary`).
- `app/pipeline_business.py` — business edition (fork). Key: `run_pipeline`, `gather_all`, `rank`,
  `_score_batch`, `summarize`, `render_md`, `_brank_score`, `_bdedupe_clusters`, `_send_admins`, plus
  `_SCORE_RUBRIC`, `_SUMMARIZE_PROMPT`, `INTERESTS`, `VALID_CATEGORIES`. **Note:** `fetch_article_text` is
  imported but currently unused — wire it up for full-text summarization of selected items.
- `sources.yaml` / `sources_business.yaml` — per-edition source sets.
- `config.yaml` — tuning (tech edition reads from here; business currently hardcodes tuning in-module).
- `app/config.py` — `settings`, `local_now()`, `local_today()`. `app/db.py` — Mongo collections.
  `app/telegram.py` — `send_long`. `app/sources.py` — fetchers. `app/main.py` — FastAPI app + scheduler.
- Models: default `llama-3.3-70b-versatile`; reasoning `openai/gpt-oss-120b`. Admin chat id: `8627097278`.
- Infra: Groq (free tier), MongoDB Atlas (free, **shared with prod**), Render (Docker, redeploy to ship),
  UptimeRobot (keep-warm).

---

*Living document — update as decisions in §12 are resolved and phases complete.*