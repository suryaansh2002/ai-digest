# AI News Digest

A self-hosted FastAPI service that curates AI/ML news for you every morning.

Each run fetches from RSS feeds, arXiv, Medium, Hacker News, Reddit, and (scraped) lab blogs; scores every item for relevance with an LLM; ranks and de-duplicates them; writes the result to MongoDB; and delivers a clean digest to Telegram. It also exposes an HTTP API for browsing past digests and a Telegram bot with interactive commands (deep-read an article, explain the maths in a paper, ask questions over the archive, and more).

Runs for **$0/month**: Groq free tier + MongoDB Atlas free tier + Render free web service + UptimeRobot keepalive.

---

## Table of contents

- [How it works](#how-it-works)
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
                          sources.yaml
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
                    broadcast to Telegram     (all active subscribers)
```

A daily run makes **one scoring call per ~40-item batch** (so the model discriminates instead of saturating), **one duplicate-detection call** over the top candidates, and **one summarize call** — typically ~4–6 LLM calls total, all on the cheap default model. On-demand bot commands (`/summarise`, `/ask`, …) make their own calls separately.

The pipeline is scheduled in-process by APScheduler (with a MongoDB jobstore so the schedule survives restarts) and can also be triggered manually via `POST /run` or the `/run` bot command.

---

## Quick start (local)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # fill in secrets (Groq key, Mongo URL, Telegram token…)
# tuning lives in config.yaml — already populated with sensible defaults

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
- **Tuning → `config.yaml`** (committed): models, schedule, thresholds, scoring weights. **`config.yaml` takes priority over the environment**, so behavioural config lives in one file and can't be silently overridden by a stray env var.

### Secrets (`.env`)

| Variable | Notes |
|---|---|
| `GROQ_API_KEY` | Required |
| `MONGO_URL` | MongoDB / Atlas connection string (contains credentials) |
| `TELEGRAM_BOT_TOKEN` | Required for delivery |
| `TELEGRAM_CHAT_ID` | Delivery fallback + seeds the bootstrap admin user |
| `TELEGRAM_WEBHOOK_SECRET` | Verifies inbound webhook calls |
| `API_KEY` | Protects `POST /run`; generate with `openssl rand -hex 32` |

### Tuning (`config.yaml`)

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

| Command | Who | What it does |
|---|---|---|
| `/start` | anyone | Subscribe to the daily digest (open registration) |
| `/stop` | anyone | Unsubscribe (kept in DB as `active: false`) |
| `/today` | anyone | Today's digest |
| `/yesterday` | anyone | Yesterday's digest |
| `/summarise [N]` | anyone | Deep-read item **N** of the latest digest (default 1) — fetches the full article and returns a sectioned breakdown |
| `/summariseurl <url>` | anyone | Same deep breakdown for any pasted link |
| `/summarisemath [N\|url]` | anyone | Explain the **mathematics** of a paper/article, broken down simply (uses the reasoning model); replies plainly if there's no real maths |
| `/search <keywords>` | anyone | Keyword search over stored articles |
| `/ask <question>` | anyone | RAG over the archive: retrieves relevant items and answers with `[n]` citations (reasoning model) |
| `/run` | **admin** | Trigger a fresh pipeline run |
| `/cost` | **admin** | LLM token usage and estimated cost (last 7 days) |
| `/help` | anyone | List commands |

**Registration & admin.** Anyone who DMs the bot and sends `/start` becomes a subscriber and receives the daily broadcast. The `TELEGRAM_CHAT_ID` env value is auto-promoted to `admin` on startup. Admin-only commands (`/run`, `/cost`) are hidden from the public `/help` and from the `/` autocomplete menu (a chat-scoped `setMyCommands` override gives admins the full list).

**Article reading.** `/summarise*`, `/summarisemath`, and `/ask` are the only places the system reads full article bodies / makes on-demand LLM calls. arXiv `abs` links are upgraded to the full-text HTML page for equations; Reddit posts are read via the per-post `.rss` (self-text or the linked article); Medium/X hard-block scraping and return a clear message.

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

Defined in [`sources.yaml`](sources.yaml). Five kinds:

- **`rss`** — RSS/Atom feeds. Currently: labs/research orgs (OpenAI, DeepMind, Hugging Face, Google Research, Microsoft Research), applied AI eng (Latent Space, Together AI), safety (AI Alignment Forum), curators (Simon Willison, Sebastian Raschka, Import AI, The Sequence), and Reddit (`/r/MachineLearning`, `/r/LocalLLaMA` via `.rss`)
- **`arxiv`** — arXiv categories (`cs.AI`, `cs.LG`, `cs.CL`); fetched via the export API
- **`medium_tags`** — Medium tag feeds, kept lean (`llm`, `machine-learning`) since Medium is noisy for deep-tech and heavily penalized in scoring
- **`scrape`** — sites with no working feed (Anthropic, Meta AI): article links scraped from the listing HTML by regex (`url`, `base`, `pattern`, `limit`)
- **`hn: true`** — Hacker News stories matching AI/LLM/ML keywords with > 30 points

Add or remove entries and restart — no code changes needed. Verify a feed URL once when adding it; lab blogs occasionally move or drop their feeds (which is why Anthropic and Meta are scraped, and Transformer Circuits / Mistral / vLLM are noted as TODO scrape targets).

**Per-source recency.** Low-cadence quality sources (labs, safety, weekly curators) get a wider window via `lookback_overrides` (7 days) so a weekly post still surfaces; the daily firehose (arXiv, Reddit, HN, Medium, Simon Willison) stays at `lookback_hours` (72h). Without this, a weekly source caught by a 72h window would only appear ~3 days out of 7.

---

## Scoring & prioritization

The single biggest quality lever is the `INTERESTS` rubric in [`app/pipeline.py`](app/pipeline.py), which tells the model what to upweight and (aggressively) downweight. On top of that, items flow through a multi-signal ranker:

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
  "markdown": "<b>AI Digest — …",    // HTML (Telegram parse_mode=HTML)
  "created_at": "ISODate",
  "stats": { "gathered": 340, "in_lookback": 156, "duplicates_merged": 0,
             "strong": 36, "weak": 19, "kept": 10, … }
}
```

### `users`
```jsonc
{
  "_id": 8627097278,                 // Telegram chat id
  "username": "…", "first_name": "…",
  "registered_at": "ISODate",
  "active": true,                    // false after /stop
  "admin": false                     // can /run and /cost
}
```

### `llm_usage`
One document per Groq call (pipeline + commands): `{ ts, task, model, prompt_tokens, completion_tokens, total_tokens, est_cost_usd }`. Read it via `GET /usage` or `/cost`.

### `apscheduler_jobs`
Managed by APScheduler — the persisted daily job. Don't touch.

---

## Cost

A digest is **~4–6 Groq calls** (one scoring call per ~40-item batch + one duplicate-detection call + one summarize call). On the free tier the real cost is **$0**; the figures below are notional paid-tier estimates (from the editable `GROQ_PRICING` table in `app/pipeline.py`) so you can see what the workload *would* cost.

| Phase | ~tokens | ~cost |
|---|---|---|
| `rank` (batched scoring, scales with #recent items) | ~14k across batches | ~$0.009 |
| `dedup` (top candidates only) | ~6k | ~$0.003 |
| `summarize` | ~1.5k | ~$0.001 |
| **per digest** | | **≈ $0.012–0.018** |

≈ **$0.40/month** for a daily digest. Batching costs a little more than a single call but fixed the score-saturation problem (worth it). `/summarise*` and `/ask` (reasoning model) add a little when used. Live numbers: `/cost` or `GET /usage?days=30`.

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
3. Set the `sync: false` secrets in the dashboard: `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET`, `API_KEY`. (Tuning is committed in `config.yaml` — no env vars needed for it.)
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
│   ├── __init__.py
│   ├── main.py        # FastAPI app, routes, lifespan, admin bootstrap
│   ├── config.py      # secrets (env) + tuning (config.yaml) + local_today()
│   ├── db.py          # motor client + index init
│   ├── sources.py     # RSS / arXiv / Medium / HN / Reddit / scrape fetchers + article reader
│   ├── pipeline.py    # gather → rank → prioritize → summarize → store → send, + on-demand commands
│   ├── scheduler.py   # APScheduler + MongoDB jobstore
│   └── telegram.py    # send / broadcast / webhook handler / command menu
├── config.yaml        # non-secret tuning (models, cron, thresholds, scoring)
├── sources.yaml       # feed list
├── requirements.txt
├── Dockerfile
├── render.yaml
├── .env.example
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
- **`replace_existing=True`** on the scheduler job means cron changes in `config.yaml` propagate on the next deploy. **`misfire_grace_time=3600`** lets a missed run fire on startup if < 1h late — important on free-tier hosting.

### Out of scope
- **X/Twitter scraping** — no clean free option; the discourse surfaces via Simon Willison / HN / Reddit anyway.
- **Per-user interests/sources** — single shared digest; multi-user is delivery only.
- **Web UI** — the HTTP API is the interface.
