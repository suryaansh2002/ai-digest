# AI News Digest

Self-hosted FastAPI service that fetches AI/ML news from RSS, arXiv, Medium, and Hacker News every morning, scores items for relevance with Groq, summarizes the top picks, persists everything to MongoDB, and delivers a digest to Telegram. Also exposes an HTTP API for querying past digests and a Telegram bot for interactive commands.

Target deployment: Render free web service + MongoDB Atlas free tier + UptimeRobot keepalive. Operating cost: $0/month.

## Architecture

```
sources.yaml ─┐
              │
              ▼
       gather_all (parallel async)
              │
              ▼
       dedupe_against_db
              │
              ▼
     insert_many (Mongo: articles)
              │
              ▼
       lookback filter (LOOKBACK_HOURS)
              │
              ▼
       rank (Groq #1, INTERESTS rubric, 0-10 scoring)
              │
              ▼
       filter ≥ MIN_SCORE, top TOP_N
              │
              ▼
       summarize (Groq #2, 2-3 sentence briefs)
              │
              ▼
     upsert digest (Mongo: digests)
              │
              ▼
       send to Telegram (HTML)
```

Two Groq calls per run (one batched ranking call + one batched summarization call), regardless of source count.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # then fill in values
uvicorn app.main:app --reload
```

Trigger a manual run:

```bash
curl -X POST -H "x-api-key: $API_KEY" http://localhost:8000/run
```

Within ~30s you should see a Telegram message, plus new docs in the `articles` and `digests` collections in MongoDB.

## Configuration

Config is split in two:

- **Secrets → `.env`** (gitignored): API keys, tokens, connection strings. Deployment-specific, never committed.
- **Tuning → `config.yaml`** (committed): models, schedule, thresholds. `config.yaml` takes priority over the environment, so behavioural config lives in one file and can't be silently overridden by a stray env var.

### Secrets (`.env`)

| Var | Notes |
|---|---|
| `GROQ_API_KEY` | Required |
| `MONGO_URL` | Atlas connection string (contains credentials) |
| `TELEGRAM_BOT_TOKEN` | Required for delivery |
| `TELEGRAM_CHAT_ID` | Delivery target + bootstrap admin |
| `TELEGRAM_WEBHOOK_SECRET` | Verifies inbound webhook calls |
| `API_KEY` | Protects `POST /run`; `openssl rand -hex 32` |

### Tuning (`config.yaml`)

| Key | Default | Notes |
|---|---|---|
| `groq_model` | `llama-3.3-70b-versatile` | Default model: pipeline + most commands |
| `groq_model_reasoning` | `openai/gpt-oss-120b` | Reasoning model for `/summarisemath` and `/ask`; auto-falls back to `groq_model` if it errors |
| `mongo_db` | `ai_digest` | Database name |
| `cron_hour` / `cron_minute` | `23` / `0` | UTC. 23:00 UTC ≈ 7am Singapore |
| `lookback_hours` | `30` | Recency window for new items |
| `top_n` | `10` | Max items per digest |
| `min_score` | `8` | Score threshold for inclusion |
| `max_per_source` | `30` | Per-feed fetch cap |

## HTTP API

| Method | Path | Auth | Behavior |
|---|---|---|---|
| `GET` | `/health` | none | `{ok: true, next_run: <iso>}` |
| `POST` | `/run` | `x-api-key` header | Runs the pipeline once, returns `{status, count, stats}` |
| `GET` | `/digests?limit=30` | none | Past digests (without markdown body), newest first |
| `GET` | `/digests/{date}` | none | Full digest for an ISO date; 404 if missing |
| `GET` | `/articles?q=&min_score=&source=&limit=50` | none | Search articles (case-insensitive regex on title/summary) |
| `GET` | `/usage?days=7` | none | LLM token usage + estimated cost, grouped by task and model |
| `POST` | `/telegram/webhook` | `x-telegram-bot-api-secret-token` header | Telegram bot updates |

## Telegram commands

- `/start` — subscribe to the daily digest (open registration)
- `/stop` — unsubscribe (sets `active=false`, doesn't delete the row)
- `/today` — today's digest
- `/yesterday` — yesterday's digest
- `/summarise [N]` — fetch the full article for item N of the latest digest (default 1) and return a detailed breakdown (`/summarize` also works)
- `/summariseurl <url>` — same deep breakdown for any pasted link
- `/summarisemath [N|url]` — explain the mathematics of a paper/article (item N of the latest digest, or a URL) broken down simply; replies plainly if there's no substantive maths
- `/search <keywords>` — keyword search over stored articles, newest/highest-scored first
- `/ask <question>` — RAG over the article archive: retrieves relevant items and answers with `[n]` citations
- `/run` — trigger a fresh pipeline run (**admin only**)
- `/help` — list commands

The `/summarise*`, `/summarisemath`, and `/ask` commands are the only places the system reads full article bodies or runs on-demand Groq calls — the daily pipeline still scores and summarizes from feed excerpts only. On-demand commands fetch the page, strip it to text, and run one Groq call. If a page can't be read (paywall, non-HTML, block), they fall back to the stored excerpt. `/summarise`/`/summarisemath` accept a digest item number; `/summariseurl` and `/summarisemath` also accept a raw URL.

Anyone who DMs the bot's `@handle` and sends `/start` becomes a subscriber and receives the daily broadcast. The `TELEGRAM_CHAT_ID` env var seeds the bootstrap admin on startup — that user gets `admin: true` automatically and is the only one who can `/run` via Telegram. `/run` is hidden from the public `/help` and from the `/` command menu; admins see it in both (the menu uses a chat-scoped override registered via `setMyCommands` on startup). Additional admins must be flipped manually in Mongo (`db.users.updateOne({_id: <chat_id>}, {$set: {admin: true}})`). The HTTP `POST /run` endpoint remains gated by `x-api-key` and is unaffected.

## Sources

Defined in [sources.yaml](sources.yaml). Four kinds:

- `rss`: arbitrary RSS/Atom feeds (lab blogs, curators, Reddit `.rss`)
- `arxiv`: arXiv categories (`cs.AI`, `cs.LG`, `cs.CL`)
- `medium_tags`: Medium tag feeds
- `hn: true`: Hacker News stories matching AI/LLM/ML keywords with >30 points

Add or remove entries in `sources.yaml` and restart. No code changes needed.

## MongoDB schema

### `articles`
```
{
  _id: "<sha1(url)[:16]>",
  url, title, summary, published, source,
  fetched_at, score, brief, sent
}
```

### `digests`
```
{
  _id: "2026-05-28",  // ISO date
  date, article_ids: [...],
  markdown,           // HTML, despite the field name
  created_at,
  stats: { gathered, new_after_dedupe, in_lookback,
           qualifying, kept, dropped_tail,
           min_score, top_n }
}
```

### `users`
```
{
  _id: <chat_id:int>,
  username, first_name,
  registered_at,
  active: bool,   // false after /stop
  admin: bool     // can /run, /cost via Telegram
}
```

### `llm_usage`
Every Groq call (pipeline + on-demand commands) logs one document:
```
{
  ts: ISODate,
  task: "rank" | "summarize" | "summarise" | "summariseurl" |
        "summarisemath" | "ask",
  model: "llama-3.3-70b-versatile",
  prompt_tokens, completion_tokens, total_tokens,
  est_cost_usd: 0.001234   // estimated from GROQ_PRICING in pipeline.py
}
```
Query it via `GET /usage?days=7` or the admin `/cost` command. The Groq free tier bills $0; `est_cost_usd` is a notional figure from the editable `GROQ_PRICING` table so you can see what the workload *would* cost on a paid plan.

### `apscheduler_jobs`
Managed by APScheduler. Stores the persistent daily job so it survives restarts.

## Tuning

Per-day stats are persisted in `digests.stats`, so you can query MongoDB after a week to see if the score cap is biting:

```js
db.digests.aggregate([
  { $sort: { date: -1 } }, { $limit: 14 },
  { $project: { _id: 1, "stats.qualifying": 1, "stats.kept": 1, "stats.dropped_tail": 1 } }
])
```

| Knob | Effect | Where |
|---|---|---|
| `INTERESTS` rubric | Single biggest quality lever | [app/pipeline.py](app/pipeline.py) |
| `min_score` | Raise for stricter signal | `config.yaml` |
| `top_n` | Max items per digest | `config.yaml` |
| `lookback_hours` | Recency window | `config.yaml` |
| `cron_hour` / `cron_minute` | Delivery time (UTC) | `config.yaml` |
| `sources.yaml` | Add/remove feeds | repo |

## Deployment

### MongoDB Atlas
- Free tier cluster
- Network Access: allow `0.0.0.0/0` (Render egress IPs are dynamic)
- Database user role: `readWrite` on `ai_digest`

### Render (Docker, free plan)
1. Push to GitHub (private repo)
2. Render dashboard → New → Web Service → connect repo
3. `render.yaml` auto-detects; confirm free plan + Docker runtime
4. Set the `sync: false` secrets in the dashboard: `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET`, `API_KEY`
5. Deploy. Watch logs for `[startup] scheduler running; next run at ...+00:00`

### Telegram webhook (after deploy)
```bash
curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
  -d "url=https://<your-app>.onrender.com/telegram/webhook" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"
```

### UptimeRobot
HTTP(s) monitor → `https://<your-app>.onrender.com/health`, 5-minute interval. Keeps the Render free service from sleeping so the daily cron fires reliably.

## Project structure

```
.
├── app/
│   ├── __init__.py
│   ├── main.py        # FastAPI app + lifespan
│   ├── config.py      # secrets (env) + tuning (config.yaml)
│   ├── db.py          # motor client + index init
│   ├── sources.py     # RSS / arXiv / Medium / HN / Reddit fetchers
│   ├── pipeline.py    # gather → rank → summarize → store → send
│   ├── scheduler.py   # APScheduler + MongoDB jobstore
│   └── telegram.py    # send + webhook handler
├── config.yaml        # non-secret tuning (models, cron, thresholds)
├── sources.yaml
├── requirements.txt
├── Dockerfile
├── render.yaml
├── .env.example
└── README.md
```

## Notes

- **Feedparser is sync.** It runs via `asyncio.to_thread` so it doesn't block the event loop.
- **Articles are inserted into Mongo before scoring.** Dedupe still works even if Groq fails mid-run or the process crashes.
- **Groq calls use `response_format={"type": "json_object"}`** for reliable structured output; malformed JSON falls back to default scores or empty briefs, never crashes the pipeline.
- **Telegram messages use `parse_mode=HTML`.** Markdown v1 turned out too brittle around brackets and nested formatting.
- **`replace_existing=True` on the APScheduler job** lets cron changes in code propagate on deploy.
- **`misfire_grace_time=3600`** means if the service was asleep at cron time, APScheduler still fires the job on startup as long as less than 1 hour has passed.

## Out of scope

- **X/Twitter scraping** — no clean free option in 2026; the relevant discourse surfaces in Simon Willison / Import AI / HN / Reddit within hours.
- **Full-text article fetching** — pipeline scores and summarizes from feed excerpts only.
- **Multi-user support** — single Telegram chat id, no accounts or per-user prefs.
- **Web UI** — HTTP API is the interface.
