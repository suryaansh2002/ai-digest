# AI Digest

A self-hosted FastAPI service that curates AI/ML news and delivers it through Telegram.

**Two daily digests** — *AI Digest for Deep Tech* (researchers / engineers) and *AI Digest for Professionals* (non-technical professionals) — each fetches from RSS feeds, arXiv, Medium, Hacker News, Reddit, and (scraped) lab blogs; scores every item for relevance with an LLM; ranks and de-duplicates; writes to MongoDB; and delivers to Telegram. An interactive bot adds deep-read, maths explainers, and Q&A over the archive.

On top of the dailies is the **paid product: a weekly personalized PDF report** — a profile-conditioned synthesis of the week (per edition, or one combined two-section report for both-edition subscribers), delivered by email + Telegram. Signup, the questionnaire, preferences, and (planned) billing all run **through the bot** (Telegram-first); operations run from an admin dashboard at `/admin/ui`. Billing is **manual Wise/PayNow, SGD 10/mo** — planned, not yet built (see [PAYMENTS.md](docs/PAYMENTS.md)).

The daily digests run for ~**$0/month** (Groq free tier + MongoDB Atlas free tier + Render free web service + UptimeRobot keepalive); the weekly report adds ~$0.001–0.01 per PDF.

> **Working on the code?** See [CLAUDE.md](CLAUDE.md) for architecture, conventions, the repo structure, and the safe way to test (it's the source of truth for contributors).

---

## Table of contents

- [How it works](#how-it-works)
- [Editions, the weekly report & accounts](#editions-the-weekly-report--accounts)
- [Quick start (local)](#quick-start-local)
- [Configuration](#configuration)
- [Telegram bot commands](#telegram-bot-commands)
- [HTTP API](#http-api)
- [Sources](#sources)
- [Scoring & prioritization](#scoring--prioritization)
- [MongoDB schema](#mongodb-schema)
- [Cost](#cost)
- [Deployment](#deployment)
- [Project layout](#project-layout)
- [Design notes & gotchas](#design-notes--gotchas)

---

## How it works

```
                          config/sources.yaml
                               │
        ┌──────────────┬───────┴────┬─────────────┬──────────┐
       RSS          arXiv API     Medium          HN        Reddit / scrape
        └──────────────┴───────┬────┴─────────────┴──────────┘
                               ▼
                         gather_all          (parallel async fetch)
                               ▼
                      dedupe_against_db       (drop already-DELIVERED items)
                               ▼
                       insert new items       (store before scoring)
                               ▼
                       recency filter         (per-source window; published else first-seen)
                               ▼
                          rank()              ── batched 0-100 scoring (temp 0)
                               │                  + focused same-story dedup pass
                               ▼
                   source penalty / weight / recency boost
                               ▼
                     cluster de-duplication   (keep best per story)
                               ▼
                 two-tier select + diversity cap   (strong always; weak only pads)
                               ▼
                        summarize()           ── 1 LLM call: 2-3 sentence briefs
                               ▼
                  store digest + mark items sent
                               ▼
                   deliver to Telegram        (per-account routing by edition + entitlement)
```

A daily run makes **one scoring call per ~40-item batch** (so the model discriminates instead of saturating), **one duplicate-detection call** over the top candidates, and **one summarize call** — typically ~4–6 LLM calls total, all on the cheap default model. On-demand bot commands (`/summarise`, `/ask`, …) make their own calls separately.

The pipeline is scheduled in-process by APScheduler (with a MongoDB jobstore so the schedule survives restarts) and can also be triggered manually via `POST /run` or the admin dashboard. The same machinery runs the second edition and (weekly) the report generator.

---

## Editions, the weekly report & accounts

**Two daily editions.** *Deep Tech* and *Professionals* run as separate pipelines (`app/digest/pipeline.py`, `app/digest/pipeline_business.py`) with their own sources, rubric, prompts, and Mongo collections, but share the scoring / dedup / selection machinery. Each is delivered per-account by edition.

**Telegram-first accounts.** Identity is the Telegram `chat_id` (the `accounts` collection). `/start` runs an in-bot onboarding FSM: pick edition(s) → a short questionnaire → email → 6-digit verification → active. `accounts.is_entitled` gates delivery (status `active`, plus paid/comp once billing is enabled — a live dashboard toggle, off today).

**Weekly personalized PDF — the paid value.** Each week, for every entitled account, the week's already-scored items are filtered to the most relevant for that reader's profile and synthesized into a short, grounded briefing (`app/reports/`). Tech and business get edition-specific sections; a both-edition subscriber gets **one combined two-section PDF**. A QA gate (grounding + rubric judges, with a targeted self-repair pass) holds anything that fails for review. Delivered by email (cover + PDF attachment) and Telegram.

**Admin dashboard.** `/admin/ui` (ADMIN_KEY-gated, no external deps) — funnel / usage / engagement metrics and per-user LLM cost, plus actions: toggle billing, comp / disable, pause / resume, grant / cancel, trigger a run, and force-send a held weekly. There are **no admin commands in Telegram** — operations live here.

---

## Quick start (local)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # fill in secrets (Groq key, Mongo URL, Telegram token…)
# tuning lives in config/config.yaml — already populated with sensible defaults

uvicorn app.main:app --reload
```

Trigger a run manually:

```bash
curl -X POST -H "x-api-key: $API_KEY" http://localhost:8000/run
```

Within ~30s you should see a Telegram message and new docs in the `articles` and `digests` collections in MongoDB.

Requirements: Python 3.11+ and a reachable MongoDB (local or Atlas).

---

## Configuration

Config is split by sensitivity:

- **Secrets → `.env`** (gitignored): API keys, tokens, connection strings. Deployment-specific, never committed.
- **Tuning → `config/config.yaml`** (committed): models, schedule, thresholds, scoring weights. **`config/config.yaml` takes priority over the environment**, so behavioural config lives in one file and can't be silently overridden by a stray env var.

### Secrets (`.env`)

| Variable | Notes |
|---|---|
| `GROQ_API_KEY` | Required |
| `MONGO_URL` | MongoDB / Atlas connection string (contains credentials) |
| `TELEGRAM_BOT_TOKEN` | Required for delivery |
| `TELEGRAM_CHAT_ID` | Delivery fallback + seeds the bootstrap admin user |
| `TELEGRAM_WEBHOOK_SECRET` | Verifies inbound webhook calls |
| `API_KEY` | Protects `POST /run`; generate with `openssl rand -hex 32` |
| `ADMIN_KEY` | Protects the admin API + `/admin/ui`; falls back to `API_KEY` if unset |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_STARTTLS` | SMTP for the verification code + weekly PDF. **Render blocks ports 25/465/587 — use a provider on 2525** (see CLAUDE.md) |
| `EMAIL_FROM` | Verified sender address for outbound email |
| `AUTH_SECRET` | Token signing |
| `APP_ENV` | `dev` (default → `ai_digest_dev` DB) or `prod` (→ `ai_digest`). **Prod must set `prod`** or it silently uses the dev DB |

### Tuning (`config/config.yaml`)

| Key | Default | Meaning |
|---|---|---|
| `groq_model` | `llama-3.3-70b-versatile` | Model for the pipeline and most commands |
| `groq_model_reasoning` | `openai/gpt-oss-120b` | Reasoning model for `/summarisemath` and `/ask`; auto-falls back to `groq_model` if it errors |
| `mongo_db` | `ai_digest` | Database name |
| `cron_hour` / `cron_minute` | `23` / `0` | Daily run time in **UTC** (23:00 UTC ≈ 7am Singapore) |
| `timezone` | `Asia/Singapore` | Timezone for **labelling/looking up** digests by date (cron stays UTC) |
| `lookback_hours` | `72` | Default recency window; items older than this are ignored |
| `lookback_overrides` | labs/safety/curators → `168` | Per-source recency windows — wider for low-cadence quality sources (first match wins) |
| `top_n` | `10` | Max items per digest |
| `min_score` | `7` | Floor quality bar (0–10); below `min_score × 10` an item never appears |
| `strong_score` | `8` | Items ≥ `strong_score × 10` are "strong" and always included |
| `min_strong` | `5` | If ≥ this many strong items exist, weaker ones don't pad the digest |
| `max_per_source` | `30` | Per-feed fetch cap |
| `source_weights` | labs/research orgs +12 / arXiv +6 / Medium +3 | Added to the relevance score for **ordering** (not the bar) |
| `recency_boost_max` | `5` | Max freshness bonus, decaying to 0 across the window |
| `max_per_source_digest` | `3` | Per-source-group cap; relaxes for strong items, hard for weak padding (0 = off) |
| `source_quality_penalties` | Medium −30 | Subtracted from the score **before** the quality bar (the model over-scores Medium) |

---

## Telegram bot commands

The `/` autocomplete menu shows a curated user set; a few commands still work when typed but are intentionally hidden, and there are **no admin commands** (operations live in the dashboard).

| Command | What it does |
|---|---|
| `/start` | Begin onboarding (pick edition(s) → questionnaire → email verify), or show your account if already set up. State-aware — resumes mid-onboarding. |
| `/today` · `/yesterday` | Your digest(s) for the day — edition-aware (a both-edition user gets both). |
| `/weekly` | Your latest weekly report. |
| `/ask <question>` | RAG over the archive: retrieves relevant items and answers with `[n]` citations (reasoning model). |
| `/preferences` | Edit editions & topics. |
| `/account` | Subscription & settings (status, pause, cancel). |
| `/help` | List commands. |

**Deep-read.** Each delivered digest carries inline 🔎 buttons (one per item) — tap to fetch the full article and get a sectioned breakdown, cached by article so repeated taps don't re-call the LLM. The older `/summarise [N]`, `/summariseurl <url>`, and `/summarisemath [N|url]` still work when typed (hidden from the menu).

**Onboarding & entitlement.** `/start` creates/serves a `chat_id`-keyed account and runs the signup FSM. `TELEGRAM_CHAT_ID` is auto-promoted to `admin` on startup. Delivery is gated by `accounts.is_entitled`; admin actions (run, comp, billing toggle, force-send) are on the dashboard, not in chat.

**Article reading.** Deep-read, `/summarisemath`, and `/ask` are the only places the system reads full article bodies / makes on-demand LLM calls. arXiv `abs` links upgrade to the full-text HTML page for equations; Reddit posts read via the per-post `.rss` (self-text or the linked article); Medium/X hard-block scraping and return a clear message.

---

## HTTP API

| Method | Path | Auth | Behavior |
|---|---|---|---|
| `GET` / `HEAD` | `/health` | none | `{ok: true, next_run: <iso>}` (HEAD supported for uptime monitors) |
| `POST` | `/run` | `x-api-key` header | Runs the pipeline once; returns `{status, count, stats}` |
| `GET` | `/digests?limit=30` | none | Past digests (without markdown body), newest first |
| `GET` | `/digests/{date}` | none | Full digest for an ISO date (e.g. `2026-05-31`); 404 if missing |
| `GET` | `/articles?q=&min_score=&source=&limit=50` | none | Search articles (case-insensitive regex on title/summary; `limit` capped at 200) |
| `GET` | `/usage?days=7` | none | LLM token usage + estimated cost, grouped by task and model |
| `POST` | `/telegram/webhook` | `x-telegram-bot-api-secret-token` header | Telegram bot updates (secret verified) |

Auth: if `API_KEY` is set, `POST /run` requires a matching `x-api-key` header; if unset, it's open (handy for local dev).

---

## Sources

Defined in [`config/sources.yaml`](config/sources.yaml). Five kinds:

- **`rss`** — RSS/Atom feeds. Currently: labs/research orgs (OpenAI, DeepMind, Hugging Face, Google Research, Microsoft Research), applied AI eng (Latent Space, Together AI), safety (AI Alignment Forum), curators (Simon Willison, Sebastian Raschka, Import AI, The Sequence), and Reddit (`/r/MachineLearning`, `/r/LocalLLaMA` via `.rss`)
- **`arxiv`** — arXiv categories (`cs.AI`, `cs.LG`, `cs.CL`); fetched via the export API
- **`medium_tags`** — Medium tag feeds, kept lean (`llm`, `machine-learning`) since Medium is noisy for deep-tech and heavily penalized in scoring
- **`scrape`** — sites with no working feed (Anthropic, Meta AI): article links scraped from the listing HTML by regex (`url`, `base`, `pattern`, `limit`)
- **`hn: true`** — Hacker News stories matching AI/LLM/ML keywords with > 30 points

Add or remove entries and restart — no code changes needed. Verify a feed URL once when adding it; lab blogs occasionally move or drop their feeds (which is why Anthropic, Meta, and Mistral are scraped). The **Professionals** edition has its own feed list in [`config/sources_business.yaml`](config/sources_business.yaml). Scrape sources fetch each article's metadata **concurrently** (a sequential loop blew the 25s per-source timeout on Cloudflare-fronted pages → false "dead feed" alerts).

**Per-source recency.** Low-cadence quality sources (labs, safety, weekly curators) get a wider window via `lookback_overrides` (7 days) so a weekly post still surfaces; the daily firehose (arXiv, Reddit, HN, Medium, Simon Willison) stays at `lookback_hours` (72h). Without this, a weekly source caught by a 72h window would only appear ~3 days out of 7.

---

## Scoring & prioritization

The single biggest quality lever is the `INTERESTS` rubric in [`app/digest/pipeline.py`](app/digest/pipeline.py), which tells the model what to upweight and (aggressively) downweight. On top of that, items flow through a multi-signal ranker:

1. **Relevance (0–100), batched.** Items are scored in **batches of ~40 at temperature 0** rather than one giant call — the model saturated at 100 when handed 150+ items at once, so batching restores fine-grained discrimination. Low-substance content (listicles, tutorials, prompt tips, hype, tool comparisons) is hard-capped at 30.
2. **Source quality penalty** — subtracted *before* the quality bar, for sources the model systematically over-scores (Medium −30 by default, which demotes it to padding-only).
3. **Two-tier quality bar.** *Strong* items (≥ `strong_score × 10`) always qualify. *Weak* items (between `min_score × 10` and the strong bar) only pad toward `top_n` when there are fewer than `min_strong` strong ones — so quiet days ship fewer-but-great instead of mediocre filler.
4. **Ordering score** — `relevance + source weight + recency boost`, so authoritative, fresh sources sort to the top.
5. **Duplicate clustering** — a focused dedup pass over the top-scored candidates flags same-story groups (a launch + its commentary + a tooling release count as one), keeping only the strongest representative (which inherits the cluster's best score).
6. **Diversity cap** — at most `max_per_source_digest` per source group. The cap **relaxes for strong items** (a research-heavy day still fills up rather than starving) but stays **hard for weak padding** (so mediocre filler from one source can't dominate).

Each digest stores a `stats` block (`gathered`, `new_after_dedupe`, `in_lookback`, `duplicates_merged`, `strong`, `weak`, `kept`, …) for tuning. Articles also store their `score` (0–10), raw `llm_score` (0–100), and `rank_score` (ordering value).

### Tuning quick reference

| Symptom | Knob |
|---|---|
| Digest too noisy | raise `min_score` / `strong_score` |
| Digest too sparse | lower `strong_score`, or `min_strong`, or widen `lookback_hours` |
| A whole source class never appears | give it a wider window in `lookback_overrides` (slow sources need it) |
| One source dominates | lower `max_per_source_digest` |
| A source is consistently over/under-rated | adjust `source_weights` / `source_quality_penalties` |
| Wrong things scoring high | edit the `INTERESTS` rubric |

---

## MongoDB schema

### `articles`
```jsonc
{
  "_id": "<sha1(url)[:16]>",
  "url": "https://…", "title": "…", "summary": "… (≤800 chars)",
  "published": "ISODate | null",     // from the feed; null for scraped sources
  "source": "arXiv cs.AI",
  "fetched_at": "ISODate",           // first-seen; recency anchor when published is null
  "score": 9,                        // 0-10 display score (null until sent)
  "llm_score": 92,                   // raw 0-100 relevance
  "rank_score": 104.0,               // ordering score
  "brief": "…",                      // 2-3 sentence summary
  "sent": true                       // delivered in a digest
}
```

### `digests`
```jsonc
{
  "_id": "2026-05-31",               // ISO date in the configured timezone
  "date": "2026-05-31",
  "article_ids": ["a3f8…", …],
  "markdown": "<b>AI Digest for Deep Tech — …",  // HTML (Telegram parse_mode=HTML)
  "created_at": "ISODate",
  "stats": { "gathered": 340, "in_lookback": 156, "duplicates_merged": 0,
             "strong": 36, "weak": 19, "kept": 10, … }
}
```

### `accounts` (canonical user — Telegram-first)
Keyed by Telegram `chat_id`. Holds `editions[]`, `status` (`onboarding|active|paused|canceled`),
`paid{}`, `comp`/`comp_note`, `disabled`, `profile{tech,business}` (questionnaire answers),
`email`/`email_verified`, `admin`. `accounts.is_entitled` gates all delivery.

### `users` (legacy)
The original free, `chat_id`-keyed daily subscribers (`active`, `admin`). Superseded by `accounts`;
kept for the existing free tech audience during the paid-routing cutover.

### other collections
`reports` (generated weeklies + inline PDF), `bot_state` (onboarding FSM), `deepreads` (cached
deep-read breakdowns, TTL), `source_health` (per-source zero-streaks for dead-feed alerts), `runs`
(per-run idempotency lock), `app_settings` (live flags, e.g. billing toggle), `payments` (planned).
The Professionals edition mirrors `articles` / `digests` as `articles_business` / `digests_business`.

### `llm_usage`
One document per Groq call (pipeline + commands): `{ ts, task, model, prompt_tokens, completion_tokens, total_tokens, est_cost_usd, user }` (`user` = the chat_id for on-demand commands, for per-user cost). Read it via `GET /usage` or the admin dashboard.

### `apscheduler_jobs`
Managed by APScheduler — the persisted daily job. Don't touch.

---

## Cost

A digest is **~4–6 Groq calls** (one scoring call per ~40-item batch + one duplicate-detection call + one summarize call). On the free tier the real cost is **$0**; the figures below are notional paid-tier estimates (from the editable `GROQ_PRICING` table in `app/digest/pipeline.py`) so you can see what the workload *would* cost.

| Phase | ~tokens | ~cost |
|---|---|---|
| `rank` (batched scoring, scales with #recent items) | ~14k across batches | ~$0.009 |
| `dedup` (top candidates only) | ~6k | ~$0.003 |
| `summarize` | ~1.5k | ~$0.001 |
| **per digest** | | **≈ $0.012–0.018** |

≈ **$0.40/month** for a daily digest. Batching costs a little more than a single call but fixed the score-saturation problem (worth it). Deep-read and `/ask` (reasoning model) add a little when used. Live numbers: `GET /usage?days=30` or the admin dashboard.

---

## Deployment

Target: Render (Docker, free) + MongoDB Atlas (free) + UptimeRobot.

### 1. MongoDB Atlas
- Free-tier cluster.
- **Network Access:** allow `0.0.0.0/0` (Render egress IPs are dynamic).
- **DB user:** `readWrite` on the `ai_digest` database.

### 2. Telegram bot
Create via **@BotFather**, grab the token, DM the bot once so it can message you, and generate a webhook secret (any UUID). The `@username` can't be changed after creation — only the display name (`/setname`).

### 3. Render
1. Push to a (private) GitHub repo.
2. Render → New → Web Service → connect repo; it auto-detects [`render.yaml`](render.yaml) (Docker, free plan).
3. Set the `sync: false` secrets in the dashboard: `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET`, `API_KEY`. (Tuning is committed in `config/config.yaml` — no env vars needed for it.)
4. Deploy; watch logs for `[startup] scheduler running; next run at …+00:00`.

### 4. Register the Telegram webhook
```bash
curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
     -d "url=https://<your-app>.onrender.com/telegram/webhook" \
     -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"
```
Verify with `…/getWebhookInfo`. The webhook survives redeploys.

### 5. UptimeRobot keepalive
Add an HTTP(s) monitor on `https://<your-app>.onrender.com/health`, 5-minute interval. This keeps the free Render service awake so APScheduler fires on time. (`/health` answers HEAD requests, which is what UptimeRobot uses by default.)

---

## Project layout

```
.
├── app/
│   ├── main.py            # FastAPI app, routes, lifespan (admin bootstrap, scheduler, command menu)
│   ├── config.py          # secrets (env) + tuning (config/config.yaml) + APP_ENV DB selection + local_today()
│   ├── db.py              # Motor client, collections, index init
│   ├── scheduler.py       # APScheduler + MongoDB jobstore (daily ×2 + weekly)
│   ├── mailer.py          # in-house SMTP (verification code + weekly PDF)
│   ├── digest/            # the daily digests
│   │   ├── pipeline.py            # Deep Tech: gather → rank → dedup → select → summarize → deliver
│   │   ├── pipeline_business.py   # AI for Professionals (own sources / rubric / collections)
│   │   └── sources.py             # RSS / arXiv / Medium / HN / Reddit / scrape fetchers + reader
│   ├── reports/           # the weekly personalized PDF
│   │   ├── weekly.py              # select-for-profile → generate → render (HTML / PDF / combined)
│   │   ├── weekly_qa.py           # grounding + rubric judges + golden-set
│   │   ├── weekly_run.py          # orchestrator: targets → generate → QA → deliver → persist
│   │   └── profiles.py            # the signup questionnaire as code + personalization levers
│   ├── bot/               # Telegram interface
│   │   ├── telegram.py            # webhook, commands, callbacks, send / broadcast, command menu
│   │   └── onboarding.py          # in-bot signup FSM
│   ├── users/             # accounts domain
│   │   ├── accounts.py            # canonical chat_id-keyed user + is_entitled
│   │   ├── delivery.py            # per-account daily routing
│   │   └── runtime_flags.py       # live billing toggle (app_settings)
│   └── admin/
│       └── admin_api.py           # ADMIN_KEY JSON API + /admin/ui dashboard
├── config/                # committed, non-secret tuning + feed lists
│   ├── config.yaml             # models, cron, thresholds, scoring weights, recency overrides
│   ├── sources.yaml            # Deep Tech feed list
│   └── sources_business.yaml   # Professionals feed list
├── docs/                  # dev docs (not in the Docker image)
│   ├── PAYMENTS.md             # billing design + Wise/PayNow research (planned)
│   └── telegram-wise-subscription-guide.md
├── requirements.txt       # prod deps (incl. weasyprint for the weekly PDF)
├── requirements-dev.txt   # dev / test extras
├── Dockerfile
├── render.yaml
├── .env.example
├── CLAUDE.md              # contributor guide (architecture, conventions, status)
└── README.md
```

---

## Design notes & gotchas

- **Dedup is delivery-based, not storage-based.** Items are stored before scoring (so a crash never causes re-processing), but `dedupe_against_db` only skips items already **delivered** (`sent: true`). Inserted-but-unsent items stay eligible until sent or aged out — otherwise good items that missed a cut would be lost forever.
- **Scoring is batched at temp 0.** A single rank call over 150+ items caused the model to saturate at 100 (everything "strong"). Scoring in ~40-item batches at temperature 0 restores discrimination and stable, reproducible scores; duplicate detection is a separate focused pass over only the top candidates.
- **Two-tier selection beats a single bar.** A single threshold either over-pads quiet days with mediocre filler or starves them. Splitting into strong (always) vs weak (pads only when strong is scarce) keeps quiet days sharp and busy days full.
- **Recency is per-source.** Scraped lab pages expose no publish date, so those items fall back to `fetched_at` (first-seen) as the recency anchor. Low-cadence quality sources get a wider window (`lookback_overrides`) so a weekly post isn't filtered out before scoring; the daily firehose stays tight.
- **Timezone.** The cron fires in UTC, but digests are dated/looked-up in `timezone` (Asia/Singapore), so the 7am delivery is labelled with the correct local date and `/today` matches it.
- **Telegram uses HTML parse mode.** Markdown v1 was too fragile around brackets and links. Long digests are split at paragraph boundaries with `(1/2)`-style part markers (Telegram caps messages at 4096 chars).
- **Empty runs are quiet.** If nothing clears the bar, the pipeline neither broadcasts nor overwrites an existing digest.
- **Groq calls are centralized.** All scoring/summarizing/commands go through one helper that records token usage + cost, strips `<think>` blocks from reasoning models, and falls back to the default model if a reasoning model errors.
- **`replace_existing=True`** on the scheduler job means cron changes in `config/config.yaml` propagate on the next deploy. **`misfire_grace_time=3600`** lets a missed run fire on startup if < 1h late — important on free-tier hosting.

### Out of scope
- **X/Twitter scraping** — no clean free option; the discourse surfaces via Simon Willison / HN / Reddit anyway.
- **Per-user interests/sources** — single shared digest; multi-user is delivery only.
- **Web UI** — the HTTP API is the interface.
