# AI Digest + Voice To-Do Bot + PR Auto-Approver

Three projects in one FastAPI process, sharing a container and nothing much else.
**[AI Digest](#how-it-works)** is personal; the **[voice to-do bot](#voice-to-do-bot-todo)** is
open to anyone; the **[GitHub PR auto-approver](#github-pr-auto-approver-gh)** is an owner-only
HTTP endpoint with no bot and no database.

## AI Digest

A personal AI/ML news digest. Fetches from a curated source list, scores every item with Groq,
ranks and dedupes them, stores everything in MongoDB, and delivers a short digest to Telegram.
The same archive backs an on-demand bot: ask questions of recent news, deep-read any item or URL,
and get the maths in a paper explained.

Owner-run by design — `TELEGRAM_CHAT_ID` drives everything (all bot commands, all decisions). A
short list of comped friends (re-enabled 2026-09-10, see [CLAUDE.md](CLAUDE.md#access-model-owner--a-short-comped-friends-delivery-list))
also gets the daily push and can tap 🔎 deep-read, but no other bot access. It was briefly built
as a full product (paid accounts, two editions, a weekly PDF, billing, a dashboard); that was
removed on 2026-09-05. See [CLAUDE.md](CLAUDE.md#history).

---

## How it works

```
sources.yaml + sources_business.yaml ──► gather (RSS / arXiv / scrape / Reddit / HN)
                   │
                   ├─► dedupe against DB (sent-based)   ──► insert new articles
                   ├─► per-source recency filter
                   ├─► rank: batched LLM scoring @ temp 0  (batches of 20)
                   ├─► source penalty + weight + recency boost
                   ├─► duplicate clustering (top candidates)
                   ├─► two-tier select + per-source diversity cap
                   ├─► summarize into briefs
                   └─► deliver to Telegram ──► mark sent + store digest
```

**Deliver, then mark sent** — never the other way round. Dedup is sent-based, so marking before a
failed delivery would lose those items forever.

**One digest, two source files.** `config/sources.yaml` (research/deep-tech) and
`config/sources_business.yaml` (product, industry, analysis) are unioned into a single pool —
deduped by source name, since the labs appear in both — and everything is scored on ONE scale:
*how much does this change what I should build, how I should build it, or how I should think
about where this is heading?* A paper and a product launch compete directly.

---

## Quick start (local)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # fill in the secrets below
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Local runs default to `APP_ENV=dev` → the isolated `ai_digest_dev` database. The startup log
prints which DB is active. Tuning lives in `config/config.yaml`, already populated.

Preview a digest without sending or writing anything:

```python
from app.digest.pipeline import run_pipeline
await run_pipeline(preview=True)   # admin-only 🧪 TEST message, no DB writes
```

Tests: `.venv/bin/python -m pytest` (selection math + resilience/retry).

---

## Configuration

### Secrets (`.env`, gitignored)

| Var | Purpose |
|---|---|
| `GROQ_API_KEY` | scoring, summarizing, `/ask`, deep-read |
| `MONGO_URL` | MongoDB Atlas connection string |
| `TELEGRAM_BOT_TOKEN` | the bot |
| `TELEGRAM_CHAT_ID` | **the owner** — full bot access. A few comped friends also get the daily push (see `_extra_recipient_ids` in `app/bot/telegram.py`) but no other access |
| `TELEGRAM_WEBHOOK_SECRET` | verifies inbound webhook posts |
| `API_KEY` | guards `POST /run` and every archive read (`/digests*`, `/digest/{date}`, `/articles`, `/usage`); open if unset |
| `APP_ENV` | `prod` selects the live DB; anything else uses `ai_digest_dev` |
| `GH_API_KEY` | guards `POST /gh/approve`. **Disabled if unset** — unlike `API_KEY` it fails closed |

### Tuning (`config/config.yaml`, committed)

Models, cron times, score thresholds, source weights, recency overrides, diversity caps.
**This file overrides env** — it's passed as init kwargs to `Settings`. Restart after editing.

`scheduler_enabled` is the master cron switch, **on since 2026-09-06** — the daily digest fires at
`cron_hour`:`cron_minute` UTC (23:00 UTC = 07:00 SGT). Set it to `false` and redeploy to stop
everything; startup then purges the persisted jobs so nothing can fire from a stale entry.

`todo_reminders_enabled` gates the co-hosted to-do bot's reminder cron separately and is **off**,
so enabling the digest doesn't also resume that bot's fixed-time nags.

---

## Telegram bot commands

| Command | Does |
|---|---|
| `/today`, `/yesterday` | that day's digest(s), with 🔎 deep-read and 👍 / 👎 feedback buttons |
| `/ask <question>` | answers from the last 14 days of the archive with dated citations (the whole archive when the question names a month or a year) |
| `/summarise [N]` | deep-read item N of the latest digest |
| `/summariseurl <url>` | deep-read any link |
| `/summarisemath [N\|url]` | walk through the maths in a paper or article |
| `/help` | the list above |

Deep-read results are cached per article (`deepreads`, 14-day TTL), so a repeat tap is free.

**Feedback.** Each digest item has 👍 / 👎 buttons (owner and comped recipients). A vote is
stored in `feedback` (re-voting overwrites), and the scorer reads the 10 most recent of each as
few-shot guidance on the next run — so the ranking drifts toward what you actually open. With
no votes the rubric is unchanged.

**Morning footer.** The owner's copy ends with one plain line from the co-hosted to-do bot —
`Today: N tasks due or overdue · M habits open` — read directly from its database (same
process). Silently omitted when the to-do DB is unreachable or the owner has no to-do account.
Commands are owner-only: anyone else gets a short "this digest is paused" reply — except the
comped extra recipients, who get no reply at all (that message would be false for them, since
they do receive the digest).

---

## HTTP API

| Method | Path | Auth | Behavior |
|---|---|---|---|
| `GET` / `HEAD` | `/health` | none | `{ok: true, next_run: <iso\|null>}` |
| `POST` | `/run` | `x-api-key` | Runs the pipeline once; `{status, count, stats}` |
| `GET` | `/digests?limit=30` | `x-api-key` | Past digests (no markdown body), newest first |
| `GET` | `/digests/{date}` | `x-api-key` | Full digest doc for an ISO date; 404 if missing |
| `GET` | `/digest/{date}` | `x-api-key` | Structured JSON: the day's items resolved in digest order |
| `GET` | `/articles?q=&min_score=&source=&limit=50` | `x-api-key` | Search articles (`q` is a literal substring, `limit` capped at 200) |
| `GET` | `/usage?days=7` | `x-api-key` | LLM token usage + estimated cost by task and model |
| `POST` | `/telegram/webhook` | `x-telegram-bot-api-secret-token` | Telegram updates: acks 200 immediately, skips repeated `update_id`s, handles in the background |

The archive reads were unauthenticated until 2026-10-13; `x-api-key` is the same static key as
`POST /run` (and, like it, open when `API_KEY` is unset).

The co-hosted voice to-do bot is mounted at `/todo`, and the PR auto-approver at `/gh`.

---

## Sources

Defined in [`config/sources.yaml`](config/sources.yaml) (and `sources_business.yaml`) — 32 sources
as of the 2026-09-12 quality review. Five kinds:

- **`rss`** — labs/research orgs (OpenAI, DeepMind, Hugging Face, Google Research, Microsoft
  Research), applied AI eng (Latent Space, Together AI), safety (AI Alignment Forum), curators
  (Simon Willison, Sebastian Raschka, Import AI, Exponential View, TLDR AI, Interconnects), Reddit
  via `.rss`, trade press (TechCrunch, The Verge, Wired, MIT Tech Review, Ars Technica, The
  Decoder, VentureBeat, The Guardian)
- **`arxiv`** — `cs.AI`, `cs.CL` via the export API
- **`medium_tags`** — kept lean; Medium is noisy and heavily penalized in scoring
- **`scrape`** — sites with no working feed (Anthropic, Meta AI, Mistral): article links scraped
  from the listing HTML by regex. Article metadata is fetched **concurrently** — a sequential loop
  blew the 25s per-source timeout on Cloudflare-fronted pages and caused false "dead feed" alerts
- **`hn: true`** — Hacker News AI stories above 30 points (query fixed 2026-09-12 — see CLAUDE.md)

Add or remove entries and restart; no code changes needed. Verify a feed URL when adding it — lab
blogs move or drop feeds (which is why Anthropic, Meta and Mistral are scraped). **Before adding a
new source, check it actually converts** — a source that's fetched but never selected for a week
or two is pure scoring overhead; `arXiv cs.LG` and 10 low-yield newsletters/subreddits were
dropped 2026-09-12 on exactly that evidence (see CLAUDE.md's History).

**Per-source recency.** Low-cadence sources get a 7-day window via `lookback_overrides`; the daily
firehose stays at `lookback_hours` (72h). Without this a weekly source would only surface ~3 days
out of 7.

---

## Scoring & prioritization

The biggest quality lever is the `INTERESTS` rubric and `_SCORE_RUBRIC` in
[`app/digest/pipeline.py`](app/digest/pipeline.py) — one scale, anchored on what changes what you
would build. On top of that:

1. **Relevance (0–100), batched** at 20 items per call, temperature 0. One giant call made the
   model saturate at 100; batching restores discrimination (and 40-item batches made the current
   model fail JSON validation on a whole batch). Low-substance content (listicles,
   tutorials, prompt tips, hype) is hard-capped at 30.
2. **Source quality penalty**, subtracted *before* the bar (Medium −30 → padding-only).
3. **Two-tier quality bar.** Strong items (≥ `strong_score × 10`) always qualify; weak items only
   pad toward `top_n` when fewer than `min_strong` strong ones exist. `top_n` is still a ceiling,
   not a guarantee — a day with fewer qualifying items than `min_strong` + padding ships fewer.
4. **Ordering score** = relevance + source weight + recency boost.
5. **Duplicate clustering** over the top candidates — a launch plus its commentary counts once,
   keeping the strongest representative.
6. **Diversity cap** — at most `max_per_source_digest` per source group; relaxes for strong items,
   stays hard for weak padding.

Each digest stores a `stats` block (`gathered`, `new_after_dedupe`, `in_lookback`,
`duplicates_merged`, `strong`, `weak`, `kept`) for tuning.

| Symptom | Knob |
|---|---|
| Too noisy | raise `min_score` / `strong_score` |
| Too sparse | lower `strong_score`, raise `min_strong` to allow more padding, or widen `lookback_hours` |
| A source class never appears | give it a wider window in `lookback_overrides` |
| One source dominates | lower `max_per_source_digest` |
| A source consistently over/under-rated | adjust `source_weights` / `source_quality_penalties` |
| Wrong things scoring high | edit the `INTERESTS` rubric |

---

## MongoDB collections

| Collection | Holds |
|---|---|
| `articles` | every fetched item: `_id` (URL hash), title, url, source, `published`, `fetched_at`, `score` (0–10), `llm_score` (0–100), `rank_score`, `brief`, `category`, `sent` |
| `digests` | one doc per date: `_id` = ISO date, rendered `markdown`, `article_ids`, `stats` |
| `articles_business` | legacy, read-only: the old business edition's archive, still searched by `/ask` |
| `llm_usage` | one doc per Groq call: task, model, tokens, estimated cost |
| `runs` | per-`(edition, date)` run locks — stops overlapping scheduled + manual runs double-sending |
| `source_health` | per-source zero-streaks, for dead-feed alerting |
| `messages` | full per-chat Telegram transcript |
| `deepreads` | deep-read cache, 14-day TTL |
| `processed_updates` | Telegram `update_id`s already taken (unique, 24h TTL) — webhook idempotency |
| `feedback` | one doc per (user, article) 👍/👎 vote: `article_id`, `title`, `source`, `category`, `llm_score`, `verdict` (`up`/`down`), `user_id`, `ts` |
| `apscheduler_jobs` | the cron jobstore (empty while `scheduler_enabled` is false) |

`accounts`, `payments`, `app_settings`, `bot_state`, `reports`, `users` and `digests_business`
still exist in Mongo from the product era. The code that wrote them was deleted; **the data was
deliberately kept.**

The to-do bot uses a **separate database** (`TODO_MONGO_DB`, not `APP_ENV`-isolated):

| Collection | Holds |
|---|---|
| `users` | one doc per Telegram user: names, `tz`, `onboarded`, reminder prefs |
| `tasks` | tasks, unique `(user_id, sid)`; `status` open/done, float `order` |
| `habits` | one per habit: `hid`, `name`, `created_at`, `archived` |
| `habit_logs` | one per check-in, unique `(user_id, hid, date)` — `date` is the user's LOCAL day |
| `undo` | single-level undo snapshot per user (tasks only; habit ticks toggle instead) |
| `usage` | per-call Groq usage for the dashboard |
| `processed_updates` | webhook de-duplication, 24h TTL |
| `apscheduler_jobs` | habit-card cron jobstore |

---

## Cost

A digest is ~20 Groq calls (scoring in batches of 20, dedup, then summarize in chunks of 3). On the free tier the real cost is **$0**; the notional paid-tier
figures (from `GROQ_PRICING` in `app/digest/pipeline.py`) are ≈ **$0.012–0.018 per digest**, or
about **$0.40/month** for a daily. Deep-read and `/ask` use the reasoning model and add a little
when used. Live numbers: `GET /usage?days=30`.

---

## Deployment

Render (Docker, free) + MongoDB Atlas (free) + an uptime pinger for the free-tier spin-down.
**Changes go live only on redeploy.** Secrets are set in the Render dashboard (`sync: false` in
`render.yaml`); tuning is committed in `config/config.yaml`. Register the webhook after deploying:

```bash
.venv/bin/python scripts/set_webhooks.py
```

Render blocks outbound SMTP ports (25/465/587) — relevant only if email is ever reintroduced.

---

## Voice To-Do Bot (`/todo`)

A second bot ([@to_do_2002_bot](https://t.me/to_do_2002_bot)) co-hosted in the same process,
mounted at `/todo`. **Open to anyone** — no allowlist, no invite, no approval. Send it a voice
note and it keeps your list; tick things off with a button.

```
voice note ──► Whisper transcribe ──► LLM intent parse ──► operations ──► list + buttons
                                            │
text ───────────────────────────────────────┘
```

**Tasks.** "add buy milk, call the landlord, and book a dentist for Friday" in one breath.
Then "mark the milk one done", "move the dentist to the top", "undo". Every list carries
numbered ✅ / 🗑️ buttons, so the common case is a tap and the message rewrites itself in place.
Single-level undo covers both voice and button actions.

**Habits.** Things you want to do *every* day, tracked separately from tasks:

```
🌱 Habits — Mon 14 Sep        │  📊 Your habits
                              │
✅ 1. Meditate  ·  83%        │  Meditate
⬜ 2. Workout  ·  60%         │    ✅✅✅⬜✅✅✅   83%  (25/30 days)
✅ 3. Read 20 pages  ·  100%  │
                              │  Workout
2 of 3 done today             │    ✅⬜✅✅⬜⬜⬜   60%  (18/30 days)
[✅ 1][⬜ 2][✅ 3]            │
[📊 Stats][✏️ Manage]         │  last 7 days · consistency since you added it
```

No streaks — 30-day consistency and a 7-day pattern strip instead. A streak is one number that
goes to zero on a single bad day; a percentage degrades gracefully and still tells the truth
after a rough week. Consistency is measured from the day you added the habit, so a new one is
never reported as a failure on day one. Removing a habit archives it, so re-adding resumes it.

A habit day is **your** day: check-ins are stamped with the local date from your timezone.

**Commands:** `/start` `/help` `/list` `/habits` `/done` `/undo` `/clear` `/reminders`
(`/tz` and `/cost` work but are unlisted; `/users` is owner-only.)

**Daily cards.** A habit card at 08:00 and 21:00 SGT with tick buttons. Deliberately not a nag:
the morning card is skipped if you have already finished, and nobody without habits is ever sent
one. The older "still pending" task reminders are a separate, disabled schedule. **Both are
currently off** (`config/config.yaml`: `todo_habit_cards_enabled: false` since 2026-09-28,
`todo_reminders_enabled: false`).

**Replies and edits.** A reply (text *or* voice note) to one of AutoApply's screening questions
is the answer to that question, not a task. An *edited* message is ignored: the original was
already acted on, so a typo fix must not add the task again.

**Admin dashboard.** `GET /todo/admin?key=<TODO_API_KEY>` — server-rendered HTML, no JS.
Users, join date, last active, timezone, open/done tasks, voice clips, instructions parsed,
habits and check-ins. Fails closed when `TODO_API_KEY` is unset.

**Config.** All `TODO_`-prefixed env vars (`.env.example` lists them). Its database comes from
`TODO_MONGO_DB` and is **not** `APP_ENV`-isolated — see [CLAUDE.md](CLAUDE.md).

---

## GitHub PR Auto-Approver (`/gh`)

A third project in the same process: one endpoint that approves a GitHub pull request using
whichever of your accounts you name. No bot, no scheduler, **no database** — a request comes in,
one GitHub call goes out, and both ends are written to the log.

```
POST /gh/approve  ──►  look up username in config/github_accounts.yaml
                  ──►  parse owner/repo/number out of the PR url
                  ──►  POST /repos/{owner}/{repo}/pulls/{n}/reviews  event=APPROVE
                  ──►  {review_id, review_url, reviewer}
```

**Request** (`x-api-key: <GH_API_KEY>`):

```json
{
  "url": "https://github.com/owner/repo/pull/123",
  "username": "your-github-username",
  "comment": "LGTM"
}
```

`comment` is optional. `username` is matched case-insensitively against
[`config/github_accounts.yaml`](config/github_accounts.yaml); the URL tolerates the shapes you
actually copy from the address bar (`/files`, `?w=1`, `#discussion_r...`, a trailing slash).

**Response** names two identities on purpose. `username` is the config entry the request asked
for; `reviewer` is the login GitHub actually attributed the review to. They differ when an entry
holds a token belonging to a different account — which is the thing an audit trail exists to
catch.

| Status | `reason` | When |
|---|---|---|
| 200 | — | approved; body has `review_id` + `review_url` |
| 400 | `invalid_url` | not a PR URL — no GitHub call is made |
| 401 | `unauthorized` | bad or missing `x-api-key` |
| 404 | `unknown_account` | no such `username`; the body lists the configured ones |
| 404 | `not_found` | PR invisible to that PAT (check its repo scope) |
| 409 | `self_approval` | **you cannot approve your own PR** — retry as another account |
| 422 | `unprocessable` | PR is closed, merged or a draft |
| 500 | `config_error` | `GH_API_KEY` unset, or the accounts file is missing/malformed |
| 502 | `bad_token` / `forbidden` | PAT expired, revoked, or lacking Pull requests: write |
| 504 | `network` | GitHub unreachable or too slow |

**Accounts.** `config/github_accounts.yaml` is a flat `username` + `pat` list and is **committed
on purpose** (private repo), so it ships in the image and needs no Render env var. The service
re-reads it whenever it changes on disk, so rotating a PAT is: edit the file, commit, redeploy,
confirm, then revoke the old token on GitHub. The tradeoff accepted by committing it is that the
tokens are in git history permanently — if the repo ever goes public or gains a collaborator,
revoke every PAT in it.

**Token type matters.** A fine-grained PAT is bound to a single *resource owner*, and "All
repositories" on its creation page means all repos **you own** — not repos you can reach as an org
member or collaborator. A fine-grained token owned by your personal account therefore returns
**404** on every org repo, indistinguishable from "no such PR". Either create one per org
(switching *Resource owner* on the token page, subject to org approval), or use a **classic PAT
with the `repo` scope**, which is not owner-scoped and covers everything you can reach. The
deployed account uses classic + `repo`; the tradeoff is that `repo` grants read/write on code,
issues, settings and webhooks across every repo that account can touch, to approve pull requests.

Since nobody can approve their own PR, at least two accounts are needed for this to do anything.

**Audit trail.** Every request logs two lines sharing a request id — one before the GitHub call
and one after, with the outcome, the reviewer and the duration. The pre-call line means a crash or
timeout still leaves a trace; a `REQUEST` with no matching outcome is itself the signal. On Render
that is the service log stream. Tokens are never logged, and `Account.__repr__` is overridden so a
stray traceback cannot leak one.

---

## Project layout

```
app/
  main.py                    FastAPI entry, routes, lifespan
  config.py                  settings (.env secrets + config/config.yaml tuning)
  db.py                      Mongo collections + indexes
  scheduler.py               APScheduler cron (Mongo jobstore), gated by scheduler_enabled
  digest/
    pipeline.py              the whole digest + all on-demand bot commands
    sources.py               RSS / scrape / arXiv / Reddit / HN fetchers
  bot/telegram.py            send helpers, deliver_daily, webhook dispatch, deep-read buttons
todo_bot/                    co-hosted voice to-do bot, mounted at /todo
  main.py                    webhook, commands, callbacks, onboarding
  intent.py                  LLM: natural language -> task/habit operations
  tasks.py                   task CRUD, ordering, single-level undo
  habits.py                  habits, check-ins, consistency, card rendering
  dashboard.py               server-rendered admin page (/todo/admin)
  reminders.py               daily habit cards (and the disabled task nags)
  telegram.py, names.py, transcribe.py, usage.py, db.py, config.py
gh_approver/                 GitHub PR auto-approver, mounted at /gh (no DB, no cron)
  main.py                    POST /approve, GET /health
  accounts.py                reads config/github_accounts.yaml, reloads when it changes
  github.py                  PR-url parsing + the one create-review call
  audit.py                   structured stdout audit trail
config/                      config.yaml, sources.yaml, sources_business.yaml,
                             github_accounts.yaml (committed; holds live PATs)
tests/                       selection math + resilience + the PR approver
scripts/set_webhooks.py      register both bots' webhooks
```
