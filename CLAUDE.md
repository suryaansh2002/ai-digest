# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md).
This file is the "what you'll wish you'd known" — conventions, gotchas, current status, and
the safe way to test.

## What this is
One FastAPI process hosting **three separate products** that share a repo and a container —
and nothing else:

1. **The digest** (`app/`) — fetch AI/ML news → score with Groq → rank/dedupe → store in
   MongoDB → deliver to Telegram, plus an on-demand bot (`/ask`, deep-read, paper-maths) over
   the archive. **Personal**: the owner plus a short comped-friends delivery list.
2. **The voice to-do bot** (`todo_bot/`, mounted at `/todo`) — voice/text tasks and daily habit
   tracking. **Open to anyone** since 2026-09-14, with onboarding and an admin dashboard.

3. **The GitHub PR auto-approver** (`gh_approver/`, mounted at `/gh`) — one endpoint that
   approves a PR as whichever of the owner's GitHub accounts the request names. **Owner-only**,
   via a static `x-api-key`. Added 2026-09-17.

They are gated, scheduled and databased independently. Do not let one's conventions leak into
the others — in particular the digest's `APP_ENV` isolation does **not** cover the to-do bot,
and the approver has no database at all.

**The digest used to be a product.** Through 2026-06 it grew paid accounts, entitlement, two
editions, manual PayNow/UPI billing, an onboarding FSM, an admin dashboard, a weekly personalized
PDF with LLM QA judges, and a marketing site. All of that was **deleted on 2026-09-05** — see
[History](#history).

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
  directory; from anywhere else the settings silently fall back to field defaults, which point at
  PROD for the to-do bot.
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
- **`todo_bot/`** — the co-hosted voice to-do bot, mounted at `/todo`. Its startup is driven from
  `app/main.py`'s lifespan, because Starlette does not run a mounted sub-app's own lifespan.
  `main.py` (webhook + commands + callbacks), `intent.py` (LLM → operations), `tasks.py`,
  `habits.py`, `dashboard.py`, `names.py`, `reminders.py`, `telegram.py`, `usage.py`.
  **⚠️ It is still NOT `APP_ENV`-isolated.** Its database comes from `TODO_MONGO_DB` regardless
  of `APP_ENV`. **As of 2026-09-16 the local `.env` sets `TODO_MONGO_DB=voice_todo` — i.e. local
  runs point at PROD.** (It was `voice_todo_dev`; it was flipped during the 2026-09-14
  wipe-and-retest-onboarding work and never flipped back. An earlier version of this file still
  claimed `_dev` — don't trust that, check the file.) So there is no guard at all right now:
  neither the env value nor the field default (also `voice_todo`) will save you, and a script run
  from a different working directory won't find `.env` either. **Put an explicit
  `assert settings.mongo_db.endswith("_dev")` at the top of any throwaway script**, and pass
  `TODO_MONGO_DB=voice_todo_dev` on the command line — that assertion is what caught this on both
  2026-09-14 and 2026-09-16.
- **`gh_approver/`** — the PR auto-approver, mounted at `/gh`. `main.py` (POST /approve),
  `accounts.py` (reads the committed YAML, reloads on change), `github.py` (url parsing + the one
  create-review call), `audit.py` (stdout audit trail). **No database and no scheduler**, so
  unlike `todo_bot/` it needs no startup hook — `app/main.py` only mounts it.
- **`config/`** — committed tuning: `config.yaml`, `sources.yaml`, `sources_business.yaml`,
  and `github_accounts.yaml` (the approver's live PATs — see below).
  Modules resolve these via **`config.CONFIG_DIR`** (a stable repo-root anchor) — never via their
  own `__file__`/`parent.parent`, which breaks when a module moves (it bit us in the 2026-06 reorg).

## Access model: owner + a short comped-friends delivery list
There is no account SYSTEM (no signup, no entitlement, no billing) — but as of 2026-09-10,
delivery is not owner-only either:
- `settings.telegram_chat_id` is the owner: full bot access (all commands, deep-read buttons).
- `_extra_recipient_ids()` in `app/bot/telegram.py` additionally reads the `accounts` collection
  for `{status: "active", comp: True}` docs — currently Shivansh, Rishabh, Shekhar, all comped
  pre-strip subscribers. `deliver_daily` pushes the daily digest to them too, and they can tap
  🔎 deep-read on what they were sent. They get NO other bot access: a typed command from them
  is silently dropped (not `PAUSED_NOTICE` — that would be false, since they DO receive digests).
- Add or remove a recipient by editing their account doc's `status`/`comp` fields directly in
  Mongo. No redeploy needed — `_extra_recipient_ids` queries live on every send.

The digest had **5 other real subscribers** before the 2026-09-05 strip (3 comped colleagues, now
re-enabled per above; 1 paused; 1 abandoned onboarding). Their rows still exist in Mongo — the
code that wrote `accounts`, `payments`, `app_settings`, `bot_state`, `reports` and `users` was
deleted, **the data was not**, and `app/db.py`'s `accounts` binding is now read (never written)
by the delivery list above. A revived signup flow could still read the rest.

## The to-do bot (`todo_bot/`) — rebuilt 2026-09-14
Was owner-only and effectively unused. Now a small multi-user product.

- **Access is OPEN.** The `TODO_ALLOWED_USER_IDS` allowlist is gone. Anyone who finds
  `@to_do_2002_bot` can use it; first contact triggers onboarding instead of being silently
  dropped. `TODO_OWNER_USER_ID` is **not** an access gate — it only marks who may run `/users`.
  There are deliberately **no spend caps**: every user spends the owner's Groq key, and the
  dashboard is the only early warning.
- **Storage was always multi-tenant** (unique `(user_id, sid)`, per-user `users`/`usage`/`undo`).
  The 2026-09-14 work added the way in, the way to see who came in, and the way to act without
  typing — not a new data model.
- **Everything is keyed by `user_id`, and every lookup filters on it.** `callback_data` is
  client-controllable, so `get_task()` / `get_habit()` scoping is what stops a forged callback
  reaching someone else's row. Keep that invariant on anything new.
- **Inline buttons on every list.** Buttons carry ONLY a number and an action — never the item
  text, which the message above already shows in full (a truncated copy in a button shows every
  item twice and makes the truncated one the thing people read). `callback_data` is `d:<sid>` /
  `x:<sid>` / `h:<hid>`: sid/hid-keyed, so a button survives a reorder, and far inside Telegram's
  **64-byte** callback limit. Presses route through `apply_operations` so a tap is undoable.
- **Editing a message has two failure modes `_post` hides.** It never raises, Telegram refuses to
  edit anything older than 48h, and reports an *unchanged* edit as an error rather than a no-op.
  Both are handled in `_refresh_task_list` / `_swap`; don't "simplify" them away or a double-tap
  starts posting duplicate lists.
- **Habits are not tasks with a repeat flag.** A task is state that ends; a habit is a time series
  that never does. Separate collections; `date` is the user's **LOCAL** date as `"YYYY-MM-DD"`,
  so day boundaries are unambiguous and changing `/tz` never rewrites history. The unique
  `(user_id, hid, date)` index is load-bearing: it makes a check-in an idempotent upsert, so a
  double tap or a retried webhook cannot double-count a day.
  - **No streaks, by decision** (2026-09-14) — 30-day consistency + a 7-day strip instead.
    Consistency is measured **from the day the habit was created**, not a flat 30 days, or a habit
    added yesterday reads 3% and looks like a failure on day one.
  - **Removing a habit archives it**, so re-adding the same name resumes it with history intact.
  - **Habit ops deliberately bypass the task undo snapshot.** A check-in is a toggle, so
    un-ticking IS the undo; folding it in would let a later "undo" rewrite a day of history.
- **The "What's the habit?" reply is PARSED, not taken literally** (fixed 2026-09-16). Tapping
  ➕ Add habit sets `awaiting="habit_name"` on the user doc; that reply used to bypass
  `parse_intent` entirely and go straight to `add_habit(transcript)`, on the reasoning that a
  reply to a direct question is a name. It isn't: people answer with a sentence, and with several
  habits at once. A voice note reading *"Hi, I want to add a couple of habits. First, add
  medicine 1. Then add medicine 2. Then add reading. Then add exercise."* created ONE habit named
  after the first 60 characters of that sentence (`MAX_NAME_LEN` truncation, silent). Now the
  reply goes through the parser with `habit_bias=True`, which injects `HABIT_BIAS_NOTE` and flips
  the TASK-by-default rule **for that one call only** — so "meditate" is one habit, the note above
  is four, and nothing about the normal path changes. Three fallbacks keep it from losing the
  answer: task `AddOp`s are coerced to `add_habit` (we asked for a habit), an empty op list falls
  back to the raw transcript, and so does an LLM outage. `add_habit` now **refuses** an over-long
  name instead of truncating it, so that fallback can't recreate the bug.
- **Habit adds are reported once per note, not once per habit.** `_apply_habit_ops` applies adds
  in spoken order but accumulates them, then `_report_habit_adds` sends a single message and the
  caller sends a single card. Per-add replies meant a four-habit note produced four notes and four
  full habit cards.
- **The intent parser now classifies task vs habit, and that was the real risk.** `SYSTEM_PROMPT`
  has a hard bias that anything unrecognised is a TASK — which is why the bot feels forgiving.
  Only explicit repetition (`habit`, `daily`, `every day`, `routine`) promotes an add to a habit,
  and a reference matching both resolves to the TASK. Verified against the live model on
  2026-09-14: 14/14 including 7 pure task cases. **Re-run that check if you touch the prompt** —
  `"add go to the gym"` must stay a task.
- **Admin dashboard**: `GET /todo/admin?key=<TODO_API_KEY>`, server-rendered HTML, no JS, no
  external assets. Fails closed when `TODO_API_KEY` is unset. Shows users + activity + habits;
  **cost is deliberately absent** (the Groq rates in config are estimates). Two aggregations, not
  per-user queries, so it stays at a fixed number of round trips.
- **`/tz` and `/cost` still work but are unlisted** in `setMyCommands` and the welcome.

## The PR auto-approver (`gh_approver/`) — added 2026-09-17
One endpoint, `POST /gh/approve`, taking `{url, username, comment?}`. Built from
[PROJECT_OUTLINE.md](PROJECT_OUTLINE.md).

- **`config/github_accounts.yaml` is COMMITTED, and holds live PATs.** The outline contradicted
  itself here (its config section says commit, its checklist says gitignore); the owner chose to
  commit, on 2026-09-17, because the repo is private and a gitignored file would never reach the
  Render build at all. **Consequence: the tokens are in git history permanently.** If this repo
  ever goes public or gains a collaborator, every PAT in that file must be revoked. Do not
  "helpfully" gitignore it later without also adding an env fallback and telling the owner — that
  would silently break production, since nothing else supplies the accounts.
- **The file is re-read when its mtime/size changes**, checked per request. Rotating a PAT is
  edit → commit → redeploy → confirm → revoke the old token. No restart hook, no cache to clear.
- **`GH_API_KEY` fails CLOSED.** Empty means `/approve` is DISABLED, not open. This deliberately
  differs from the digest's `_require_api_key`, which fails open — acceptable for `POST /run`,
  not for an endpoint that can approve PRs on several accounts. Don't "make it consistent".
- **Self-approval is the expected failure, not an edge case.** GitHub returns a bare
  `422 Unprocessable Entity` whose real reason is buried in a nested `errors` array
  (`"Can not approve your own pull request"`). `_classify` checks that FIRST, before the generic
  422 branch, and maps it to **409** with a message naming the account and saying to retry with a
  different one. Matched on the loose `approve\s+your\s+own` because GitHub has changed
  "Can not" → "Cannot" before. Two accounts are configured as of 2026-09-18 (`suryaansh2002`,
  `shiv0112`), so each can approve the other's PRs — but neither can approve their own.
- **Use a CLASSIC PAT with the `repo` scope, not a fine-grained one** (settled 2026-09-17 by
  measurement). A fine-grained token is permanently bound to ONE resource owner, and its "All
  repositories" option means all repos that owner *owns* — so a token owned by the personal
  account cannot see `thout-ai/*` at all, no matter how it is configured. GitHub reports this as a
  flat **404 with `x-accepted-github-permissions: metadata=read`**, identical to a genuinely
  missing PR, which is why it reads as "the repo doesn't exist" when it plainly does. Diagnose
  with `GET /user` (checks the token + shows `x-oauth-scopes`) and `GET /repos/{owner}/{repo}`
  before assuming anything about the URL. `Authorization: Bearer` works for classic tokens too —
  verified, no `token ` prefix needed, so `github.py` is token-type agnostic.
- **Two identities are reported and logged.** `username` is the config entry asked for;
  `reviewer` is the login GitHub actually attributed the review to. They diverge when an entry
  holds someone else's token, which is the whole reason the audit trail records both.
- **The audit trail is stdout, by decision** (2026-09-17). An earlier draft wrote it to the
  shared Mongo cluster; the owner cut that — this product has no datastore and should not grow
  one for logging. Two lines per request share a request id: one BEFORE the GitHub call, one
  after. A `REQUEST` line with no outcome line means something died mid-call. PATs are never
  logged and `Account.__repr__` is overridden so a traceback can't leak one.
- **`gh_approver/config.py` anchors `env_file` to the repo root**, unlike `app/` and `todo_bot/`
  which use a bare `".env"` and silently fall back to field defaults when run from elsewhere.
  That footgun bit the to-do bot on 2026-09-14; this package does not have it.
- **Tested**: 44 tests in `tests/test_gh_approver.py` (url shapes, account loading + reload +
  redaction, auth incl. fail-closed, the self-approval 409 against GitHub's verbatim payload,
  error-status mapping, happy path). GitHub is stubbed in all of them, but the real round-trip
  **was verified in production on 2026-09-17**: approved `thout-ai/thout-server#1197` (review
  5230291702, 628ms), `reviewer` came back matching the requested account.

## Schedules: two independent gates (don't merge them)
- **`todo_reminders_enabled` (false)** — the old 08:00/21:00 *"still pending"* TASK nags. This is
  the design that got the bot ignored. Leave it off.
- **`todo_habit_cards_enabled` (true since 2026-09-14)** — the daily HABIT cards at the same
  times. A different product: one card you tick, not a list of what you failed to do. Two guards
  keep it from becoming a nag — the morning card is skipped for anyone who has already finished,
  and nobody without habits is ever sent one.
- Both also need `scheduler_enabled`. `reminders.py` tracks `_task_nags_live` and
  `_habit_cards_live` **separately**, and the UI asks the one it is about.
  **This is a bug that has now appeared twice**: a flag saying a schedule is on when it isn't, so
  the welcome/`/reminders` promised a message nobody would receive. Never infer one schedule's
  state from the other, and never read the config flag — ask what actually started.
- Jobs whose kind is no longer enabled are removed at startup. The Mongo jobstore outlives the
  code and `replace_existing` only covers ids still registered.
- **⚠️ Wiping `voice_todo.apscheduler_jobs` breaks the live schedule until the service restarts.**
  `start_scheduler` only runs at boot, so deleting the docs out from under a running process
  leaves nothing to fire. (Did exactly this on 2026-09-14; needed a Render restart.)

## Config model
- **Secrets → `.env`** (gitignored): `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_ID`, `TELEGRAM_WEBHOOK_SECRET`, `API_KEY`. All env-only; see `app/config.py`.
- **Tuning → `config/config.yaml`** (committed): models, cron, thresholds, scoring weights,
  recency overrides, source penalties. **`config/config.yaml` overrides env** (passed as init
  kwargs). Add new tuning as a `Settings` field + a `config/config.yaml` entry.
- **Master cron switch → `config/config.yaml: scheduler_enabled`** — **`true` since 2026-09-06**;
  the daily digest fires at `cron_hour`/`cron_minute` UTC. It gates every scheduler in the process
  from `app/main.py`'s lifespan. When off, startup calls each module's `purge_persisted_jobs()` so
  no doc survives in the `apscheduler_jobs` collections to fire on a later boot. Webhooks,
  on-demand commands and `POST /run` are unaffected either way.
- **`todo_reminders_enabled` / `todo_habit_cards_enabled`** — the to-do bot's two schedules,
  gated separately from each other and from `scheduler_enabled`. See
  [Schedules](#schedules-two-independent-gates-dont-merge-them).
- **Stale jobs are pruned on start.** `prune_unknown_jobs()` drops any persisted job whose id is
  not in `EXPECTED_JOB_IDS`. The Mongo jobstore outlives the code, and `replace_existing=True`
  only covers ids still registered — a job whose callable was deleted (`weekly_business`,
  `renewals`) would otherwise reload and fail at fire time with an import error.
  Caveat: the gate lives in `app/main.py` (the deployed entry). Running the to-do bot standalone
  (`uvicorn todo_bot.main:app`) still starts its own cron via its own lifespan.
- **⚠️ For the to-do bot, `.env` OVERRIDES the code default — so "fixed in `config.py`" is not
  fixed.** There is no `config.yaml` layer on `todo_bot/`; `Settings` reads env directly, so any
  `TODO_*` key present in `.env` (or set in the Render dashboard) wins over the field default.
  The 2026-09-14 switch off the decommissioned `llama-3.3-70b-versatile` changed
  `todo_bot/config.py`'s default only — `.env` still carried
  `TODO_GROQ_LLM_MODEL=llama-3.3-70b-versatile`, so **every local intent parse was still 404ing on
  2026-09-16**, two days after the "fix". The pin is now commented out in `.env` so `config.py` is
  the single place the model is chosen. **If a model change doesn't seem to take effect, print
  `settings.groq_llm_model` before debugging anything else**, and check the Render dashboard for
  the same key — it is `sync:false` and is not visible in the repo.
- Models: default `openai/gpt-oss-20b`; reasoning `openai/gpt-oss-120b` (`/ask`,
  `/summarisemath`; auto-falls back to the default on error). **Groq decommissioned
  `llama-3.3-70b-versatile`**, which had been the default — every scoring and summarize call was
  404ing. Verify a model against `GET https://api.groq.com/openai/v1/models` before configuring
  it, and check it supports JSON mode (`_score_batch` and `summarize` need it).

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
  cause (see the 2026-09-16 History entry and Known Gaps) while that's still being confirmed.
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
(to-do bot at `/todo`, admin at `/todo/admin`); **changes go live only on redeploy.** The user manages
deploys — don't assume prod has local changes. Telegram webhook persists across deploys. Tuning is
committed in `config/config.yaml`; only the `sync:false` secrets are set in the Render dashboard.
- **⚠️ Render blocks outbound SMTP ports (25, 465, 587)** — relevant only if email is ever
  reintroduced. It's a platform anti-spam policy, not a config bug. The old setup used Brevo on
  port 2525.

## History
- **2026-05-28 → 06-26**: built as a product — two daily editions, weekly personalized PDF with
  QA judges, Telegram-first accounts + onboarding FSM, admin dashboard, manual PayNow/UPI billing,
  marketing site. Then two months of no commits while the crons kept firing.
- **2026-08-25**: all cron jobs switched off behind `scheduler_enabled` (default false).
- **2026-09-05**: the DSA bot deleted outright (code, Telegram webhook, both Mongo DBs). The
  digest stripped back to a personal tool: billing, accounts, entitlement, onboarding, admin
  dashboard, weekly PDF + QA judges, mailer, marketing site and their tests all deleted
  (~10k lines). Delivery is now the owner's chat only. The two daily editions were then merged
  into ONE digest scored on a single builder-anchored scale, and `min_strong` set to 0 so a quiet
  day ships fewer items instead of padding to 10.
- **2026-09-12**: full week-1 quality review (Sep 6-12, 54 delivered items, all raw gathered
  articles, source-health streaks, and LLM usage cross-checked). Found and fixed two real bugs
  that predate the merge — see the fetcher list below and `fetch_hn`'s comment — and pruned 10
  zero-yield sources + arXiv cs.LG (43 configured sources -> 32). Full findings in the session
  that did this; the durable ones are captured below.

- **2026-09-14**: the to-do bot rebuilt as a small multi-user product — allowlist removed,
  onboarding, per-user names, inline done/remove buttons, an admin dashboard, and habits
  (consistency tracking, no streaks). Its intent model was switched off the decommissioned
  `llama-3.3-70b-versatile` to `openai/gpt-oss-120b` — every intent-parse call had been 404ing.
  `voice_todo` was wiped twice at the owner's request to test onboarding from scratch.

- **2026-09-16**: all three `scrape` sources (Anthropic, Meta AI, Mistral — the entire scrape
  source type) started a dead-feed streak on Render within days of each other, with zero code
  changes since 2026-09-12 and all three fetching fine with real content from a residential IP.
  Strong circumstantial case for an IP-based block from the sites' CDN, not real dead feeds — see
  [Known gaps](#known-gaps--todo). Muted the alert (`dead_feed_alert_muted`), left the tracking
  and the fetch attempts running, and asked for a Render-side check rather than guessing further
  or forcing an extra production run just to get a data point.
- **2026-09-17**: third product added — the GitHub PR auto-approver (`gh_approver/`, `/gh`),
  built from PROJECT_OUTLINE.md. No database, no scheduler, owner-only via `GH_API_KEY`.

## AutoApply merge — Phase 2 (data layer) built 2026-09-25, rest not yet built
`autoapply/` now exists in this repo with a complete Mongo port of the forked
AutoApply's 1,537-line `db/database.py` (SQLite) — all ~50 methods, same names/
signatures (now `async`), same field names, so the not-yet-ported `routes/`/`core/`
code should need `await` added and little else. Own Mongo *database*
(`autoapply`/`autoapply_dev`, matching the `app_env`-split convention `app/config.py`
already uses), same Atlas cluster as the digest (`autoapply/config.py`'s
`effective_mongo_url` defaults to the digest's `MONGO_URL`; only set
`AUTOAPPLY_MONGO_URL` to point it elsewhere).

- **`autoapply/db.py`** — all applications/resume_versions/knowledge_base/roles/
  kb_usage_log/custom_templates/portal_credentials/resume_presets/uploaded_documents
  CRUD + analytics (funnel, score histogram, week-over-week, response times),
  translated from hand-written SQL to Mongo aggregation pipelines. Integer ids
  preserved via a `counters` collection (classic Mongo auto-increment pattern) —
  deliberate, so `Application.id: int` and every dict consumer downstream needs no
  change. Also holds `load_config`/`save_config` (replaces `~/.autoapply/config.json`,
  single doc in the `config` collection, `_id="app_config"`) and
  `write_heartbeat`/`get_heartbeat` (the `watchdog_heartbeat` collection Phase 5's
  watchdog will read/write — plumbing only, nothing calls these yet).
- **`autoapply/config.py`** — `AppConfig` and friends (`UserProfile`, `BotConfig`,
  etc.) copied over field-for-field from the original, keyring/local-file logic
  dropped. `Settings` (env-only, `AUTOAPPLY_`-prefixed) holds the Mongo db name
  and `encryption_key`.
- **`autoapply/crypto.py`** — Fernet, keyed by `AUTOAPPLY_ENCRYPTION_KEY` (not set
  anywhere yet — **must be generated and set as a Render env var before any real
  config/session data is written**, or every encrypted read/write raises
  `EncryptionNotConfigured`). Encrypts `AppConfig.llm.api_key` at rest; also backs
  the browser-profile blob below. Losing this key makes both unrecoverable.
- **`autoapply/session_store.py`** — implements the Phase-1 decision on browser
  session persistence: tar the whole Playwright `user_data_dir` (not just
  cookies — see the merge-strategy section above), Fernet-encrypt it, store as
  one GridFS file (`browser_sessions` bucket), replacing the previous save each
  time. Same approach, unencrypted, for generated resume/cover-letter PDFs
  (`resume_pdfs` bucket) per the owner's call to keep PDFs in Mongo rather than
  add R2/S3. **GridFS itself is untested against real Mongo** — mongomock-motor
  (used for every other autoapply test) doesn't implement GridFS, so only the
  pure tar/encrypt/decrypt round trip is unit-tested
  (`tests/test_autoapply_session_store.py`); confirm the actual upload/download
  path against Atlas during Phase 6's deploy check.
- **Tests**: `tests/test_autoapply_db.py` (17 cases — CRUD, dedup/unique-index
  parity, analytics, the config encrypt/decrypt round trip) run against
  `mongomock-motor`, added to `requirements-dev.txt`. All 81 repo tests pass.
  `cryptography` and `playwright` were added to `requirements.txt` (Playwright's
  Chromium browser itself still needs installing at Docker build time — Phase 6).
- **Phase 3 (Groq) done 2026-09-25**: `autoapply/ai_engine.py` ported from the
  original (unchanged apart from adding Groq), with `requests>=2.31` added to
  `requirements.txt`. **Deliberately synchronous** (`requests`, not `httpx`) —
  this runs inside the Playwright bot loop's background thread (Phase 1's
  decision), not on the FastAPI event loop, so blocking calls here are fine
  and correct; wrap in `run_in_threadpool` if a route ever calls it directly.
  Groq is OpenAI-compatible (same `_call_openai_compatible` path as
  openai/deepseek) — default model `openai/gpt-oss-120b` (matches what's
  already proven live elsewhere in this repo; Groq silently decommissioned
  `llama-3.3-70b-versatile` before, see the digest's own Groq section above),
  overridable via `LLMConfig.model` since model choice was explicitly left
  open in the plan. 11 unit tests (`tests/test_autoapply_ai_engine.py`, all
  HTTP mocked) cover every provider's request shape, retry/backoff, and
  auth-error-doesn't-retry behavior. **Live quality check performed** against
  a sample senior-backend-engineer JD using the digest's real `GROQ_API_KEY`:
  both the generated resume and cover letter stayed grounded in the supplied
  experience bullets (no invented companies/metrics), matched the requested
  Markdown structure, and read as genuinely tailored to the JD rather than
  generic — good enough to build on. Not re-run against a wider variety of
  JDs/roles; do that before flipping `apply_mode` away from `review`.
- **Phase 4 (partial) done 2026-09-25**: `autoapply/` is now mounted at
  `/autoapply` in `app/main.py`, exactly like `todo_app`/`gh_app` — same
  pattern (no lifespan of its own; `autoapply_db.connect()`/`.close()` added to
  `_start_sibling_bots`/`_stop_sibling_bots`, wrapped in the same
  never-crash-startup `try/except` as the to-do bot). It has no Telegram
  webhook of its own.
  - **Auth** (`autoapply/deps.py`): every `/autoapply/api/*` route requires
    `Authorization: Bearer <AUTOAPPLY_API_KEY>`, **fails CLOSED when unset**
    (503) — deliberately stricter than the digest's own `API_KEY` (which fails
    open for `POST /run`), because this can trigger real job applications.
    `AUTOAPPLY_API_KEY` is **not set anywhere yet** — generate one
    (`openssl rand -hex 32`) before this is exposed on the public Render URL.
    `/autoapply/api/health` is the one unauthenticated route (parity with the
    original's exemption) — separate from, and not a replacement for, this
    service's own top-level `/health` that UptimeRobot actually points at.
  - **Routers mounted so far**: `analytics.py`, `applications.py` — ported
    from the Flask blueprints of the same name. Both were pure `db.py` reads,
    so no core/bot dependency was needed. File-serving endpoints
    (resume PDF, job description HTML) now read GridFS via
    `session_store.load_blob(bucket, key)` instead of `send_file` off local
    disk — `resume_pdfs` and `job_descriptions` are separate GridFS buckets,
    both keyed by the same path strings the SQLite schema already stored.
  - **Telegram commands** (`app/bot/telegram.py`): added `/autoapply
    [status|pause|resume]`, owner-only (rides the same gate as `/ask` etc.),
    routed through THIS bot — no second token. `status` reports the pause
    flag, `get_analytics_summary()`, and the watchdog heartbeat (says "hasn't
    run yet" until Phase 5 exists). `pause`/`resume` write a `bot_pause` flag
    in the `config` collection (`autoapply.db.is_paused`/`set_paused`) —
    **Phase 5's bot loop must check this before every apply**; nothing
    enforces it yet since there is no bot loop.
  - **Tests**: `tests/test_autoapply_routes.py` (auth enforcement, fail-closed
    on missing key, applications/analytics round trip — async throughout,
    `httpx.AsyncClient`+`ASGITransport` rather than the sync `TestClient`, to
    share one event loop with the async DB seeding under
    `pytest-asyncio`'s `auto` mode) and
    `tests/test_autoapply_telegram_command.py` (status/pause/resume, DB-down
    graceful failure). Also: `AUTOAPPLY_ENCRYPTION_KEY`/`AUTOAPPLY_API_KEY`
    moved into `tests/conftest.py` — `autoapply.config.settings` is an
    `lru_cache`'d singleton built on first import of `autoapply.db`/`.config`,
    which can happen from a different test file than the one that needs the
    var, depending on collection order; setting it per-file only worked by
    accident (that bug surfaced immediately when running the whole suite
    rather than one new file at a time — worth remembering for any future
    autoapply env var used in tests). 106 repo tests pass.
- **Not done yet**: `bot.py`, `config.py`, `knowledge_base.py`, `lifecycle.py`,
  `login.py`, `portal_auth.py`, `profile.py`, `resumes.py` blueprints, the real
  persistent bot loop (pause/resume enforcement, retries, review gate), and
  the 6 ATS applier modules + `resume_assembler`/`resume_renderer`/
  `document_parser`/`latex_compiler`/`portal_auth`/`ats_scorer`. The watchdog
  (Phase 5 proper) is also still pending. `ai_engine.generate_documents()`
  will ImportError until `resume_renderer` exists.

## Local-only run (2026-09-25) — search preview, no deploy, no applying
The owner wants to run and monitor this locally first, not deploy to Render
yet. Built for that specifically, ahead of the rest of Phase 4b/5:

- **`autoapply/filter.py`** — ported `score_job`/`detect_ats`/`ScoredJob` from
  the original's `core/filter.py`. One adaptation: `score_job` used to take a
  live `db.Database` and call `db.exists()` itself (sync SQLite); ours is
  async, so it now takes a precomputed `already_applied: bool` instead —
  callers check dedup themselves first.
- **`autoapply/browser.py`** — `BrowserManager`, ported unchanged except the
  default profile dir: repo-local `.autoapply_local/browser_profile/`
  (gitignored) instead of `~/.autoapply/browser_profile/`. This is a
  deliberate LOCAL-ONLY simplification — GridFS tar/encrypt (session_store.py)
  is what Phase 6 will actually need for Render's ephemeral disk; local runs
  don't have that problem, so they just keep reusing one local directory like
  the original tool did.
- **`autoapply/search/{base,indeed,linkedin}.py`** — ported unchanged (import
  paths only). LinkedIn degrades gracefully without a login (detects the
  authwall, logs a warning, yields nothing) rather than erroring.
- **`scripts/seed_autoapply_profile.py`** — one-time (re-runnable) seed of
  `AppConfig` into Mongo: profile transcribed from
  `~/Downloads/SuryaanshRathinam_Resume.pdf` on 2026-09-25 (LinkedIn/portfolio/
  GitHub URLs were hyperlink labels in the PDF text extraction, not literal
  URLs — left blank, fill in manually if wanted), search criteria (AI/ML +
  backend/full-stack titles, Singapore + Remote, no salary floor) from the
  owner directly, `enabled_platforms=["indeed"]` (no LinkedIn login yet),
  `apply_mode="watch"`, `llm.api_key` reusing the digest's own `GROQ_API_KEY`.
  Re-run it whenever the profile/criteria change — it overwrites the whole
  config doc each time.
- **`scripts/run_autoapply_search_preview.py`** — search-only, no login, no
  applying: one pass over the configured platforms, scores every job found,
  prints results live, logs each as a `feed_event`, writes a heartbeat.
  **Concurrency model, reused as-is by the real Phase 5 loop**: naively
  alternating `asyncio.run()` calls with sync Playwright code breaks the
  SECOND Mongo call with `RuntimeError: Event loop is closed` (motor's client
  binds to the loop it was created on) — the actual fix is one long-lived
  event loop for the whole process, with Playwright's sync API in a worker
  thread (`asyncio.to_thread`) that calls back into Mongo via
  `asyncio.run_coroutine_threadsafe(coro, loop).result()`. Don't reach for
  the "just call asyncio.run() each time" shortcut again — it looks like it
  should work (no loop is running when Playwright's sync calls happen) but
  Motor's client-to-loop binding breaks it anyway.
- **Verified against real Indeed, 2026-09-25**: found 25 real listings,
  scored/filtered correctly, feed events + heartbeat confirmed round-tripping
  through the real Atlas dev DB, `/autoapply status` reflects it correctly.
- **Scoring quirk surfaced by this run, flagging back rather than silently
  "fixing"**: `score_job`'s salary component awards full points (20/20)
  whenever `salary_min` is unset, REGARDLESS of location — so with no salary
  floor set, a Palo Alto/US-onsite listing scores the same 55 as anything
  else matching the title, location match contributing 0 either way. Several
  US on-site roles passed the `min_match_score=50` filter in the test run
  despite the search criteria being Singapore+Remote. This is faithfully
  ported original behavior, not a porting bug — but it means location isn't
  actually a hard filter today, only a soft scoring input. Worth deciding
  before trusting the score for anything beyond a rough preview: either set
  `remote_only=true`, add a location keyword to `keywords_include`, or treat
  a bad location as a hard disqualifier the way blacklisted companies/excluded
  keywords already are.
- **Secrets generated and added to `.env`/`.env.example`, 2026-09-25**:
  `AUTOAPPLY_ENCRYPTION_KEY`, `AUTOAPPLY_API_KEY` — local-only values, **not**
  set on Render; regenerate before any real deploy (Phase 6).
- **Chromium installed locally** via `python -m playwright install chromium`
  (added `playwright>=1.40` to `requirements.txt` back in Phase 3/4; the
  browser binary itself is a separate, machine-local install step, same as
  Phase 6's Dockerfile note already flagged).

## Full apply flow (Phase 4b) — built 2026-09-26, NOT yet run against a real form
Owner asked to go from "search preview only" to the real end-to-end flow
(generate -> apply -> submit, review-gated) across LinkedIn/Indeed/Greenhouse/
Lever/Ashby. Scoped down deliberately from the original tool — see the two
calls below — and built, unit-tested (all mocked Playwright), and wired into
the running service, but **never run against a real ATS form**: that first
real run has to be owner-initiated (`/autoapply start`, review-gated in
Telegram), not something done autonomously. 145 repo tests pass.

- **Two scope cuts, both explicit owner calls, both save real time**:
  1. **No KB/resume-reuse system** (~2,200 lines in the original: knowledge
     base, ATS scorer, JD classifier/analyzer, document parser, LaTeX
     compiler) — every resume/cover letter is generated directly via Groq
     (`ai_engine.py`, already built in Phase 3). Revisit only if latency/cost
     at real volume ever makes the 0-API-call reuse path worth it.
  2. **Workday excluded from `APPLIERS`** — its own account-creation flow is
     the largest (431 lines) and most fragile applier. Dispatch to it
     produces a clear `manual_required` result ("Workday not built yet"),
     not a crash — add it the same way as the other 5 once they've proven
     out for real.
- **New modules, all ported ~unchanged (import paths only) apart from what's
  noted**: `resume_renderer.py` (reportlab, no LaTeX toolchain — added to
  requirements.txt), `state.py` (`BotState`, pure threading — a
  **module-level singleton `bot_state`**, since the Telegram callback handler
  and the bot loop thread must share the exact same instance),
  `apply/{base,linkedin,indeed,greenhouse,lever,ashby}.py`, `portal_auth.py`
  (adapted — see below), `filter.py` (adapted — see Phase 2's search-preview
  section above, unchanged since).
- **`portal_auth.py`'s real adaptation**: no OS keyring (there isn't one on a
  server) — credentials are Fernet-encrypted and stored via `autoapply.db`.
  Its methods are sync (called from the bot loop's worker thread) but need
  async Mongo, so `PortalAuthManager` takes a `call_async` callable — the
  same `run_coroutine_threadsafe` bridge as everywhere else in this cluster —
  instead of a sync `Database` handle.
- **`autoapply/bot_loop.py` is the real, persistent version** of the search
  preview script — same concurrency pattern (one long-lived event loop, one
  worker thread running Playwright's sync API via `asyncio.to_thread`,
  `call_async` bridging Mongo calls back onto the main loop), but now also
  applies. Key adaptations from the original `bot/bot.py`:
  - No SocketIO — events are logged, written as `feed_events`, and — only for
    events that need a decision or are worth interrupting the owner for
    (`REVIEW`, `LOGIN_REQUIRED`, `APPLIED`, `ERROR`, `CAPTCHA` —
    `NOTIFY_EVENTS`) — sent as a Telegram message through the existing bot
    (`app/bot/telegram.send`). `FOUND`/`FILTERED`/`GENERATING`/`APPLYING`
    would be constant noise at real volume, so those stay feed-events-only.
  - **Review and login gates now have a real Telegram UI**: inline buttons
    (`aa_review:approve|skip|stop`, `aa_login:done|skip`) unblock
    `autoapply.state.bot_state`'s `threading.Event`s from
    `app/bot/telegram.py`'s callback handler — **owner-only**, unlike the
    digest's deep-read buttons which extra recipients can also tap.
  - **Not auto-started at process boot.** Even "review" mode means real
    applications go out once each is approved, so starting/stopping the loop
    thread is its own explicit action: `/autoapply start` / `/autoapply stop`
    (new — separate from `/autoapply pause`/`resume`, which flip a Mongo flag
    the loop polls once per cycle regardless of whether it's running).
    `app/main.py`'s `_stop_sibling_bots` calls `stop_loop()` before closing
    autoapply's Mongo connection, so a Render/process restart shuts it down
    cleanly rather than leaving a thread writing to a closed client.
  - Resumes/cover letters/job-description HTML are written to
    **local files** under `.autoapply_local/profile/` (gitignored) — Playwright's
    `set_input_files` needs a real filesystem path, not bytes, so this can't
    be GridFS-only. `application.resume_path` in Mongo is currently a local
    absolute path, NOT a GridFS key — inconsistent with
    `routes/applications.py`'s GridFS-based resume-serving route (which will
    just 404 on these for now). Reconcile in Phase 6: either write to both
    local disk AND GridFS, or make the applier read from GridFS into a temp
    file just before upload.
  - **No day/hour scheduler** (`core/scheduler.py`'s `BotScheduler` isn't
    ported) — the loop runs continuously once started, and
    `applied_today`/`jobs_found_today` do NOT auto-reset at midnight. Fine
    for a short test run; build this before trusting
    `max_applications_per_day` over a multi-day unattended run.
- **Seed config updated** (`scripts/seed_autoapply_profile.py`) for this
  phase: `apply_mode="review"`, `enabled_platforms=["indeed","linkedin"]`
  (Greenhouse/Lever/Ashby aren't separate search sources — they're picked
  automatically via `detect_ats()` whenever a search result's `apply_url`
  redirects to one of them), `max_applications_per_day=3`,
  `delay_between_applications_seconds=60` — deliberately conservative until
  a real run has actually proven the applier selectors still match each
  platform's current DOM (the single biggest unverified risk here: these
  selectors were written against whatever LinkedIn/Indeed/Greenhouse/Lever/
  Ashby looked like when the original tool was built, and ATS platforms
  redesign their forms without notice).
- **Tests**: 39 new (`test_autoapply_portal_auth.py`,
  `test_autoapply_appliers.py` — adapted from the original's own
  `tests/test_appliers_ats.py` MagicMock-page pattern, covering Greenhouse/
  Lever/Ashby/LinkedIn/Indeed — `test_autoapply_bot_loop.py`, plus 3 more in
  `test_autoapply_telegram_command.py` for start/stop). One real bug caught
  by this test suite, not a porting mistake but a genuine footgun worth
  remembering: **calling a thread's blocking `.join()` directly from inside
  an `async def` test/handler deadlocks** when that thread's own work depends
  on `run_coroutine_threadsafe` against the SAME event loop the blocking
  `.join()` call is starving — always `await asyncio.to_thread(t.join, ...)`
  instead. Nothing in the shipped code does the unsafe version (`stop_loop`
  correctly `await`s the task), but it's exactly the kind of mistake this
  bridge pattern invites, so calling it out here for whoever adds the
  scheduler or any other piece that joins a thread.
- **Not run against a real form yet** — deliberately. Unit tests prove the
  per-platform form-filling *logic* against mocked pages; they cannot prove
  today's real Greenhouse/Lever/Ashby/LinkedIn/Indeed DOM still matches the
  selectors. The first real run has to be owner-driven: `/autoapply start`,
  watch for the Telegram review prompt, approve one, watch what actually
  happens in the browser (or check `feed_events`/logs for exactly which
  selector step failed if the applier returns `manual_required`/`error`).

## Optimizations — 1/2/3 built 2026-09-26, rest still flagged
166 repo tests pass (21 new for this batch: 12 filter, 5 send_photo, 4 more
bot_loop). None of these three have been exercised against a real ATS page
yet, same caveat as the rest of Phase 4b — mocked-page tests only.

1. **Screenshot-on-failure — built.** `autoapply/bot_loop.py`'s
   `_capture_failure_screenshot(page, call_async, platform, external_id)`
   runs on any non-success `ApplyResult` (both the `CAPTCHA` and generic
   `ERROR` branches), stores the PNG via `session_store.save_blob` (bucket
   `apply_screenshots`, key `{platform}_{external_id}_{unix_ts}.png`), and
   returns the bytes so `_notify_telegram` can attach them directly to the
   Telegram message instead of just a text description. New
   `app/bot/telegram.send_photo()` (multipart `sendPhoto`, caption truncated
   to Telegram's ~1024-char photo-caption limit — much shorter than a text
   message's 4096). Best-effort throughout: a screenshot failure (page
   crashed, GridFS write failed) never fails the apply-processing flow
   itself, just logs and moves on.
2. **Salary/location scoring quirk — fixed.** `autoapply/filter.py`'s
   `score_job` now treats a zero-relevance location as a hard disqualifier
   (score 0, `pass_filter=False`, `skip_reason="Location mismatch: ..."`),
   the same tier as blacklisted companies/excluded keywords — not just a
   missed 20 points that salary's "no minimum set = full credit" could still
   paper over. One carve-out: an empty `search_criteria.locations` with
   `remote_only=False` means no location preference was expressed at all, so
   nothing is gated on it (rather than disqualifying everything). Same-country
   partial matches (the original's 10-point heuristic) still count as
   "matched", only a TOTAL location mismatch disqualifies.
3. **Indeed -> external-ATS redirect retry — fixed.** `_apply_to_job`
   refactored into `_check_login_wall` (login-wall detection against the
   page's CURRENT url, not just the original apply_url) + `_run_applier`
   (platform -> applier dispatch, unchanged behavior/messages). When
   `IndeedApplier` reports `manual_required` with "...external ATS..." in the
   message, `_apply_to_job` now re-runs `detect_ats()` against wherever the
   page actually ended up and retries ONCE with the matching applier —
   re-checking for a login wall on that new domain too, since the hand-off
   can land somewhere with its own auth requirements. A plain "apply button
   not found" (no redirect involved) does NOT trigger a retry — only the
   specific external-ATS hand-off does.

## Correction: AutoApply's Telegram integration moved to the TO-DO bot (2026-09-26)
The owner caught this: Phase 4/4b wired `/autoapply` and all its
notifications through the **digest bot** (`@News_Updates_2002_Bot`,
`app/bot/telegram.py`) — wrong bot. It now goes through the **to-do bot**
(`@to_do_2002_bot`, `TODO_TELEGRAM_BOT_TOKEN`) instead. 167 repo tests pass
(16 replacing the 15 removed from the old wiring).

- **`todo_bot/autoapply_bridge.py`** (new) — `handle_command(chat_id, user_id,
  arg)` and `handle_callback(user_id, data) -> bool`, wired into
  `todo_bot/main.py`'s `_handle_command`/`_handle_callback`. All the
  status/start/stop/pause/resume logic that used to live in
  `app/bot/telegram._handle_autoapply_command` moved here verbatim; the
  `aa_review:*`/`aa_login:*` callback handling moved from
  `app/bot/telegram._handle_autoapply_callback` the same way.
- **Owner gating is now load-bearing, not just tidy.** The digest bot is
  single-owner by design (`TELEGRAM_CHAT_ID`); the to-do bot is
  **deliberately open to anyone who finds it** (see its own CLAUDE.md
  section above — no allowlist, multi-user by design). Every autoapply entry
  point in `autoapply_bridge.py` now checks `settings.is_owner(user_id)`
  first (same pattern as the to-do bot's own `/users` command) — get this
  wrong and a stranger who finds the to-do bot could pause/resume/approve
  real job applications. `TODO_OWNER_USER_ID` **must** be set for `/autoapply`
  to do anything at all; unset (0), `is_owner()` is False for everyone and it
  fails closed as "Unknown command", not open. Deliberately NOT added to
  `set_my_commands()`'s visible command list, matching how `/users` already
  stays unlisted.
  - Reused the leftover `TODO_ALLOWED_USER_IDS` value (`8627097278`) for
    `TODO_OWNER_USER_ID` in `.env` — that was the sole pre-multi-user id, so
    almost certainly the owner's own, but **not independently verified**
    (Telegram's `getUpdates` can't be polled while a webhook is registered,
    which is how this would normally be double-checked). Confirm before
    relying on it.
- **`todo_bot/telegram.py` gained `send_photo(chat_id, photo_bytes, caption)`**
  — same shape as the (now-removed) digest-bot version, adapted to this
  module's `_post`-based style. Unlike the digest bot's `send`/`send_photo`,
  `chat_id` is a required argument here (no single-owner default to fall
  back to, since this bot has no fixed "the" chat) — `autoapply/bot_loop.py`'s
  `_notify_telegram` now explicitly passes `settings.owner_user_id` (valid as
  a chat_id because a private chat's `chat_id` equals the user's own
  `user_id` in Telegram) and returns early with a logged warning if that's
  unset, rather than notifying nobody silently.
- **`app/bot/telegram.py`** had every autoapply trace removed: `send_photo`,
  `_handle_autoapply_command`, `_handle_autoapply_callback`, the
  `/autoapply` HELP_TEXT line and `PUBLIC_COMMANDS` entry, and the
  `aa_review:`/`aa_login:` callback routing. `app/main.py`'s mount comment
  updated to point at the to-do bot instead.
- **Testing to actually message the bot from Telegram, not deploy** (owner
  asked): both bots use **webhooks**, not long-polling — Telegram's servers
  can't reach `localhost`. Options given: (a) a tunnel (ngrok/Cloudflare
  Tunnel) + temporarily repoint the to-do bot's webhook at it (there's
  already `scripts/set_webhooks.py` for pointing webhooks, just needs a
  tunnel URL instead of the Render one), or (b) keep driving the same code
  paths directly via scripts/tests, which is real but isn't "type into
  Telegram and watch it respond." Not yet set up either way as of this note.

## First real Telegram test run (2026-09-26) — what actually happened
Tested via ngrok (`https://<random>.ngrok-free.app` tunneling to local
`uvicorn`, to-do bot's webhook temporarily repointed there and back
afterward — see "Correction" section above for why the to-do bot, not the
digest bot). 176 repo tests pass. Real findings, not hypothetical ones:

- **Company blacklist caught nothing, because it was empty — and the bot
  found a listing at the owner's OWN current employer (ST Engineering) on
  LinkedIn.** `company_blacklist` existed and worked correctly the moment it
  was populated (verified: `score_job` returns `score=0,
  pass_filter=False, skip_reason="Blacklisted company: ST Engineering"` for
  that exact listing) — the gap was that the seeded config shipped with an
  **empty** blacklist by default. Added `"ST Engineering"` to it live via a
  one-off script (not through the seed script's own re-run, to avoid
  clobbering other by-then-live config).
  - **Real operational gotcha this surfaced**: `bot_loop.run_bot()` loads
    `AppConfig` ONCE at loop start and holds it for the loop's entire
    lifetime — a live Mongo config edit (like this blacklist add) does
    **NOT** affect an already-running loop. Had to stop the running loop
    (see below) before the fix actually took effect. If a live-reload
    matters later (e.g. so blacklist edits apply without a restart), that's
    a real gap to build, not just a one-off inconvenience.
  - Stopped the actual live loop from a separate one-off script (not
    Telegram) by POSTing a synthetic Telegram update (`{"message": {"text":
    "/autoapply stop", "from": {"id": <owner>}, "chat": {"id": <owner>}}}`,
    with the correct `X-Telegram-Bot-Api-Secret-Token` header) directly at
    the running process's own `/todo/telegram/webhook` — the only way to
    reach that process's actual in-memory `bot_state`/`_task` from outside,
    since a fresh script process has its own separate, disconnected
    `autoapply.state.bot_state` singleton.
- **LinkedIn login persists correctly, confirmed by inspecting the actual
  cookie DB** (`.autoapply_local/profile/browser_profile/Default/Cookies`,
  a real SQLite file): `li_at` (LinkedIn's session auth cookie) present
  under `.www.linkedin.com` after a manual login in `watch` mode. Playwright
  persistent contexts do exactly what they're supposed to — no further work
  needed for LinkedIn re-login across runs, headless or not, as long as
  `.autoapply_local/profile/browser_profile/` isn't wiped.
- **Indeed's Cloudflare check escalated from a solvable challenge to a hard
  IP block over the course of testing.** Sequence: first real run showed
  Cloudflare's "Additional Verification Required" (a JS challenge) on every
  Indeed search — the code logged this identically to a legitimate
  zero-result search, which is actively misleading. Investigated and fixed
  two real contributing causes:
  1. **No pacing between searches at all** — the original code fired all
     10 title/location combos back to back, ~2 seconds apart, a burst
     pattern no human browsing looks like. Fixed: randomized 8-20s gap
     between combos in both `search/indeed.py` and `search/linkedin.py`.
  2. **Default Playwright automation fingerprint** — `navigator.webdriver`
     reported `True` and other tells were present despite the existing
     `--disable-blink-features=AutomationControlled` launch arg. Fixed:
     `playwright-stealth` (`Stealth().apply_stealth_sync(context)` in
     `browser.py`, applied to the whole context so it covers every page).
     Verified: `navigator.webdriver` now reports `False`.
  3. Also added `autoapply/search/base.py`'s `is_bot_challenge(page)` +
     `BotChallengeDetected` — checks page title/body/DOM for Cloudflare-style
     interstitial markers, so a block is logged and the rest of that
     cycle's combos are skipped (no point hammering the same wall 9 more
     times), instead of silently reading as "0 results" every time.
  - **The fingerprint fix is real and verified, but it did not undo the
    block** — re-testing after the fix showed Indeed had escalated to an
    outright "Request Blocked" page naming the owner's actual public IP,
    a harder, IP-level Cloudflare block, not a JS challenge. A fingerprint
    fix cannot undo an IP-level block; only time or a different IP can.
    This is exactly the plan's own "IP reputation — accepted risk, not a
    solved problem... revisit if a pattern emerges" item, now actually hit,
    on the owner's home IP rather than a datacenter one.
  - **Decision, owner's call**: Indeed removed from `enabled_platforms`
    (both live Mongo config and `scripts/seed_autoapply_profile.py`'s
    default) rather than pursuing a fix — LinkedIn (working, logged in) plus
    Greenhouse/Lever/Ashby (no bot-detection friction seen at all — normal
    public application forms) cover realistic job discovery without it.
    Re-add only once the block has plausibly expired, and don't immediately
    re-run a tight test loop against it again.
  - **A CAPTCHA-bypass/solving service (2Captcha, CapSolver, etc.) was
    explicitly considered and declined** — the owner asked directly. Judged
    to cross a real line: that's a paid service whose specific purpose is
    defeating a site's anti-bot control, categorically different from
    "search slower and look more human," which is what actually got built.
    Not wired in. A residential proxy remains a legitimate, real option if
    Indeed coverage specifically becomes worth its recurring cost — flagged,
    not built, pending an explicit decision if it comes up again.
- **Local test workflow that worked, for next time**: `uvicorn app.main:app
  --port 8000` in the background, `ngrok http 8000`, read the public URL
  from `http://127.0.0.1:4040/api/tunnels`, then a direct `POST
  .../bot<TODO_TELEGRAM_BOT_TOKEN>/setWebhook` with
  `url=<ngrok>/todo/telegram/webhook` and the real `secret_token` — NOT
  `scripts/set_webhooks.py` as-is, since that script repoints BOTH bots
  (digest + to-do) to the same base URL, which would have knocked the LIVE
  production digest bot's webhook over to a local tunnel too. Remember to
  point the to-do bot's webhook back at Render (saved beforehand via
  `getWebhookInfo`) once done testing locally.

## LinkedIn actually fixed (2026-09-26) — real root causes, not guesses
Continuing the same session: LinkedIn kept returning "no job cards found" for
every search even after a confirmed-fresh login, which turned into a real,
multi-layered investigation (owner explicitly asked to keep digging rather
than accept watch-mode-only). 186 repo tests pass. Two separate, now-fixed
root causes, plus a full search rewrite:

1. **System Chrome broke session recognition specifically in headless
   mode.** `browser.py` used the system-installed Google Chrome
   (`_find_system_chrome()`) unconditionally. Live, isolated tests showed:
   headed + system Chrome → LinkedIn recognized the session (real content);
   headless + system Chrome → sign-up wall, EVEN with a valid, fresh `li_at`
   cookie; headless + Playwright's own bundled Chromium → session recognized
   correctly. **Fixed**: system Chrome now used only for headed (`watch`
   mode) launches; headless (`review` mode) always uses Playwright's bundled
   Chromium, which Playwright's own team tunes for headless/headed parity —
   a real consumer Chrome install has no such guarantee. Covered by
   `tests/test_autoapply_browser.py` (Playwright itself mocked; these check
   BrowserManager's own launch-argument decision, not live browser behavior
   — that part was verified live, once, deliberately, not repeatedly).
2. **The authenticated app's search UI changed structurally, not just
   cosmetically.** `/jobs/search/?keywords=...` now redirects to a
   single-job "AI job search" experience (`infoNotice=ai-job-search`) with
   exactly one result and zero of the old selectors' class names — LinkedIn
   has moved to hashed/auto-generated CSS classes (`_263bbd74`, etc.)
   throughout, so no updated class-name selector would have been stable
   anyway.
   - **Fix: rewrote `autoapply/search/linkedin.py` to use LinkedIn's "guest"
     jobs API** (`jobs-guest/jobs/api/seeMoreJobPostings/search` for
     listing, `jobs-guest/jobs/api/jobPosting/{id}` for full descriptions) —
     a well-known, stable, server-rendered, semantic-HTML endpoint
     (`.base-card`, `data-entity-urn="urn:li:jobPosting:<id>"`, a plain
     `<a href>` to `/jobs/view/...`) that many legitimate open-source
     LinkedIn scrapers use for exactly this reason. Verified live, once: 3
     real results (Unravel Carbon, Traveloka, TikTok), full ~5000-char
     descriptions, correct `apply_url`s, all in headless mode.
   - Search and apply are now cleanly separated: the guest API needs no
     login at all for search/description; `apply_url` still points at the
     real `/jobs/view/...` page, so `bot/apply/linkedin.py`'s Easy Apply
     flow (which DOES need the authenticated session) is untouched.
   - Kept the same pacing/challenge-detection discipline as the rest of this
     investigation: randomized 8-20s gaps between search combos, a further
     2-5s between result pages within a combo, 3-8s before each per-job
     description fetch — one extra guest-API request per job actually
     found, not per raw hit.
   - `tests/test_autoapply_search_linkedin_guest.py` (6 cases: field
     extraction, missing-field skipping, description hydration, challenge
     detection on the detail endpoint, empty-page pagination stop, authwall
     handling) replaces the old card-click-based LinkedIn tests, which
     tested a scraping approach that no longer matches reality.
- **Investigation discipline worth repeating for the next platform that
  breaks like this**: every live diagnostic request was single, deliberate,
  and spaced out — not a retry loop — specifically because Indeed's IP block
  earlier in this same session was made worse by exactly that pattern.
  Stopped mid-investigation at least twice to report a finding and get
  explicit direction before continuing, rather than assuming the goal was
  "keep trying things until it works."

## The "hang" was the review gate — earlier diagnosis WRONG (corrected 2026-09-26)
An earlier version of this section blamed an ~18-minute silent freeze on the
first job (Unravel Carbon, id 4458378051) on a stale Mongo TCP socket. **That
was wrong.** Other wrong theories from the same session: macOS App Nap, a
corrupt browser profile, the GIL, backgrounding, uvloop. None of them was
the cause, and neither was `caffeinate` or `uvicorn --loop asyncio`. Don't
reach for either again.

- **Real cause:** `apply_mode="review"` working as designed. The worker thread
  was blocked in `BotState.wait_for_review()` waiting on the Telegram
  Approve/Skip button. Nothing logged that it was waiting, and the heartbeat
  still said "running", so it looked like a hang. It "self-resolved" at the
  moment `/autoapply stop` was sent because stop sets the review event. That
  fit the facts exactly; the stale-socket story never did.
- **Fix = visibility:** `emit()` now logs every event. `_wait_for_review`
  logs "Waiting for your review decision in Telegram: …", sets heartbeat
  `status="awaiting_review"`, logs "Still waiting…" every
  `REVIEW_REMINDER_SECONDS` (600s), and logs the decision. **If the loop
  looks stuck, first check for an unanswered review prompt in Telegram.**
- **Kept, defensive only (not the fix):** `call_async`'s 45s
  `CALL_ASYNC_TIMEOUT_SECONDS` → `CallAsyncTimeout`, and the Motor client's
  explicit `serverSelectionTimeoutMS`/`connectTimeoutMS`/`socketTimeoutMS`
  in `autoapply/db.py`. Both are cheap bounds, and their comments now say so.
  Applying the same socket bounds to `app/db.py`/`todo_bot/db.py` is optional
  hardening, not a known bug.
- **Mistakes not to repeat:** the good browser profile was renamed while
  chasing the "corrupt profile" theory (since restored; it holds the `li_at`
  cookie, so never delete or rename it). The server was also `kill -9`'d
  repeatedly. Stop the loop with `/autoapply stop`. If you ever do hard-kill,
  also `pkill -f "user-data-dir=.../.autoapply_local"`, because a
  persistent-context Chrome can outlive its parent.

## Generation grounding, review payload, routing — fixed 2026-09-26
Once the review gate was visible, the review prompts showed the real
problems:

- **Blank/fabricated documents.** `.autoapply_local/profile/experiences/` was
  EMPTY, so resumes were a name plus placeholder text ("Please provide your
  work experience…"), and one cover letter invented a project and an "18%"
  metric. Fixes:
  - `scripts/seed_autoapply_profile.py` now imports the resume PDF with pypdf
    into `experiences/resume.txt`. The default is
    `~/Downloads/SuryaanshRathinam_Resume.pdf`; override it with argv[1].
    The script also copies `base_resume.pdf`, sets `fallback_resume_path`,
    fails loudly below `MIN_EXPERIENCE_CHARS`, and OWNS `company_blacklist`
    (ST Engineering variants), so a re-run can't wipe it.
  - `ai_engine.generate_documents` refuses to call the LLM with less than
    `MIN_EXPERIENCE_CHARS` of experience (`GenerationRejected`). Output is
    validated: no placeholder text; an `## Experience` section with at least
    3 bullets; every number must appear in the prompt (years and counts ≤10
    exempt); years-of-experience claims must appear in the EXPERIENCE text,
    not the JD (observed live: "3+ years" copied from a JD). There is one
    retry carrying the rejection reasons. A rejected resume falls back to the
    base resume, and the review prompt warns about it. A rejected cover
    letter is dropped (`None`) rather than sent. Temperature is 0.3.
    Tests: `test_autoapply_generation_guards.py`.
- **Review prompt** is HTML-escaped. It includes "Applies via: …", the job
  link, a base-resume warning and the cover letter (≤1500 chars), and
  attaches the actual resume PDF (`todo_telegram.send_document`), so what you
  approve is what gets sent.
- **Scoring:** `_has_phrase` word-boundary matching for blacklist, exclude,
  include, location and title. Plain substring matching let "ST Engineering"
  match "East Engineering". An exact title match against ANY target now beats
  a partial match (it used to take the first target that partially matched).
  Location is a hard disqualifier.
- **Dedup:** skipped jobs are recorded (`status="skipped"`), so they aren't
  re-prompted every cycle. LinkedIn hrefs are normalized to
  `https://www.linkedin.com/jobs/view/{id}/` (www, so the `.www` cookie
  applies).
- **Routing (the ATS appliers were unreachable).** Every LinkedIn result's
  apply_url is a linkedin.com URL, so everything went to the Easy Apply
  applier. The first real job (Unravel Carbon) is actually "Apply on company
  website" → careers-page.com, so Approve could only ever fail.
  - `apply/linkedin.resolve_apply_target` inspects the job page without
    clicking anything. It finds `button[aria-label*='Easy Apply']` or
    `a[aria-label*='Apply on company website']` and unwraps the
    `/safety/go/?url=` redirect. Both selectors were verified live.
  - `bot_loop._resolve_apply_target` then decides:
    - Easy Apply or login wall → linkedin;
    - external to Greenhouse/Lever/Ashby → that applier, with `apply_url`
      rewritten to the real ATS URL;
    - anything else (Workday, careers-page.com, unresolvable) →
      `_record_manual` (`status="manual_required"`, the real link stored, a
      MANUAL event emitted). No documents are generated, no review prompt is
      sent, and the job is deduped.
  - This runs BEFORE document generation, so no LLM calls are spent on jobs
    that can't be auto-submitted. Tests: `test_autoapply_apply_routing.py`.

## Indeed re-enabled + stale review buttons fixed (2026-09-26)
- **Indeed works only in a visible browser.** The IP block from the first
  unpaced run had expired. Probed live:
  - Plain HTTP gets a 403 Cloudflare challenge.
  - Headless is "Blocked - Indeed.com", both with bundled Chromium and with
    system Chrome in either headless mode.
  - Headed system Chrome loads sg.indeed.com with no challenge.

  So the seed now sets `enabled_platforms=["linkedin","indeed"]` and
  `apply_mode="watch"`. Watch is review-gated exactly like review; it only
  makes the browser visible. `bot_loop._searchable_platforms` drops Indeed
  when headless, without contacting it, and sends a NOTICE. **Do not try to
  make Indeed work headless by disguising the browser:** that's detection
  evasion, and repeated blocked hits are what caused the IP block.
- **`search/indeed.py` was rewritten against the live markup:**
  - Cards are `.job_seen_beacon` with `h3.jobTitle > a.jcs-JobTitle[data-jk]`
    (the old code looked for `h2`). The searcher clicks each card and reads
    the `#jobsearch-ViewjobPaneWrapper` pane, waiting until `vjk=<id>` and
    the pane title match. It never opens `/viewjob` directly, because that
    gets "Just a moment..." even headed.
  - Hidden cards are never clicked. A live card with id `789abcdef0123456`
    and a pane that never loaded looked like a honeypot.
  - Each results page is read in full before any job is yielded, because the
    loop navigates the shared page away. Later pages load by `&start=`.
  - The country site comes from the locations (sg.indeed.com). The country is
    appended to neighbourhood locations ("Outram" becomes "Outram,
    Singapore"), which the location hard-filter would otherwise drop.
- **Indeed routing:** apply_url is the pane's apply link.
  `_resolve_indeed_target` decides:
  - `smartapply.indeed.com` → IndeedApplier, which goes straight to the form.
  - A company-site redirect is followed in a NEW tab to find the real ATS.
  - `secure.indeed.com/auth` means the bot's browser isn't signed in:
    `INDEED_SIGNIN_NEEDED`, one NOTICE per run, NOT recorded, so the job is
    re-evaluated after sign-in.
  - A bare `/viewjob` link (no apply control) is manual.
- **IndeedApplier safety:**
  - A signed-out smartapply link shows "Sign In | Indeed Accounts" at the
    SAME URL, which portal_auth can't see. `on_indeed_signin_page` returns
    login_required instead of filling the sign-in form with the owner's email.
  - Success now requires Indeed's confirmation text or a post-apply URL; the
    original returned success on the Submit click alone.
  - The multi-step smartapply form handling is still UNVERIFIED live
    (verifying it means submitting a real application).
- **Sign in once:** stop the loop, then run
  `python scripts/autoapply_login.py indeed` (or `linkedin`). It opens the
  bot's own profile headed via BrowserManager. It exits by itself once the
  session cookie appears (Indeed: PPID/SOCK/SHOE; LinkedIn: li_at). Sign in with
  EMAIL, not "Continue with Google": Google refuses automation-controlled
  browsers, which is how the first Indeed attempt stalled.
- **Local-test webhook:** only the TO-DO bot is pointed at ngrok, and each ngrok
  restart gets a new URL. Set it directly with setWebhook, because
  `scripts/set_webhooks.py` sets BOTH bots, and the digest bot must stay on Render.
- **`detect_ats` matches the hostname now.** Substring matching on the whole
  URL made `secure.indeed.com/auth?continue=...greenhouse.io` and
  `/safety/go/?url=...` wrappers look like whatever ATS their query string
  mentioned.
- **Stale review buttons approved the wrong job (safety bug).** The buttons
  were a bare `aa_review:approve`, so tapping Approve on ANY old prompt
  approved whatever was pending. Five stale prompts from earlier runs were
  still in the chat.
  - Each review now gets a token: `aa_review:<action>:<token>`.
    `state.begin_review(token)` is called BEFORE the prompt is sent.
  - `set_review_decision(..., require_token=True)` refuses mismatched,
    missing or no-longer-pending taps, and the owner gets a "no longer
    active" reply.
  - Stop works from any prompt.

## Review queue, active hours, Workday, submit safety, dev-cron guard (2026-09-28)
- **Review queue (the loop never waits on the owner).** The loop blocked in
  memory on each review, and one unanswered prompt (MS Capital) stalled it for
  about 48h.
  - Reviews are now application docs: `pending_review` with a `review_token`.
    Buttons are `aa_review:<approve|skip|stop>:<token>`, and
    `aa_db.decide_review` changes the status atomically, so stale or doubled
    taps do nothing.
  - The loop claims `approved` docs (`claim_next_approved` sets `applying`)
    between search results and while idle. The bridge calls
    `bot_state.notify_work()` on Approve so it applies promptly.
  - Lifecycle: pending_review → approved → applying → applied | unconfirmed |
    error | manual_required | login_required (and pending_review → skipped).
    `recover_interrupted` turns a leftover `applying` into `unconfirmed` and
    NEVER re-queues it.
  - `max_pending_reviews` (10) caps LLM spend. It's checked BEFORE routing
    (which costs a page visit), and jobs skipped for it aren't recorded.
  - full_auto = queued straight as `approved`.
  - Telegram: `/autoapply pending | manual | retry <id>`. Retry is for
    login_required/error only, never unconfirmed.
  - The in-memory review gate in state.py is gone. The login gate remains, now
    bounded by `LOGIN_WAIT_SECONDS`.
- **Local day and active hours** (`autoapply/schedule.py`). `applied_today` is
  rebuilt from Mongo (`count_applied_since(day_start_utc(tz))`) on each new
  local day (`bot.timezone`) and on restart. `ScheduleConfig` is now enforced:
  outside the window there is no searching and no applying, and approvals stay
  queued. Overnight windows are supported. The seed configures 08:00–23:00
  daily but **enabled=False** during testing.
- **Submit safety (apply/base.py).** `apply()` used to retry any failure, and
  "clicked Submit, no confirmation" counted as a failure, so a real
  application could be sent up to 3 times.
  - Every final click goes through `_final_submit`.
  - After it, the only outcomes are success (the site's confirmation text or
    URL), a form error, or `submit_clicked`/unconfirmed. None of them is ever
    retried, including an exception after the click.
  - Greenhouse, Lever, Ashby and LinkedIn used to return success on the click
    alone (Ashby even when no confirmation was found).
- **Dry run:** `python scripts/autoapply_dryrun.py <job url>` fills a real
  form through the loop's own routing and `_apply_to_job(dry_run=True)`,
  stops before Submit, and saves a screenshot to `.autoapply_local/dryrun/`.
- **Workday** (`apply/workday.py`):
  - Verified live on NVIDIA's tenant: `adventureButton` → `applyManually` → a
    per-tenant sign-in page. Sign-in returns login_required (the owner signs
    in or creates the account in the bot's window, taps Done, and it retries);
    the fork's automatic account creation was removed.
  - The fork clicked `bottom-navigation-next-button` until it ran out, but
    that button reads **Submit** on the review page. Its label is now checked,
    so Submit only goes through `_final_submit`.
  - Form steps past sign-in are UNVERIFIED.
- **SmartRecruiters has no applier on purpose.** The oneclick form is behind
  DataDome: headless got a CAPTCHA, and after three test loads even real
  Chrome got a slider ("automated activity on your network"). Its jobs are
  recorded as manual ("bot-protected"). Don't probe it repeatedly.
- **Dev-cron guard (`app.config.crons_allowed_here`).**
  - A local server inherited `scheduler_enabled: true` and delivered the
    digest through the PRODUCTION bot (duplicates on 09-27 and 09-28).
  - Crons now run only when APP_ENV=prod, or with `DEV_RUN_SCHEDULERS=1`.
  - **Don't "fix" local runs with scheduler_enabled=false:** that path purges
    persisted jobs, and the to-do jobstore lives in `TODO_MONGO_DB=voice_todo`,
    the SAME database prod uses. A dev boot would have deleted production's
    reminder jobs.
  - The local to-do bot also serves real prod data whenever the webhook
    points at ngrok.

## Screening answers via Telegram, LinkedIn/Indeed-only scope, closed postings (2026-10-01)
- **Answering is now tap-or-reply** (`autoapply/screening.py`).
  - An applier that hits required questions with no saved answer returns
    `needs_answers=[{"text","kind","options"}]`, where kind is choice, select,
    number or text and the options are read from the form.
  - `screening.request_answers` sends one header message and then one
    message per question. Choice/select questions with ≤12 options get the
    form's real options as buttons (`aa_q:<qid>:<i>`). Everything else is a
    force-reply prompt; the owner's reply is routed by `todo_bot/main.py`
    (reply_to_message) → `autoapply_bridge.handle_reply`. Non-matching replies
    fall through to the to-do bot, and a db error falls through too.
  - Answers are saved in the `screening_answers` collection, keyed by the
    NORMALIZED question (`screening.normalize`), so LinkedIn's standard
    questions are answered once and reused. Full question text can contain
    ".", so it can't be a field name in the config doc.
  - `requeue_answered_applications` moves a `needs_answers` app back to
    `approved` once every one of its `question_keys` has an acceptable
    answer. No `/autoapply retry` is needed.
  - A saved answer the form still rejected is remembered on the question
    (`rejected`), NOT deleted (a keyword answer may be right elsewhere). It is
    re-asked, and the application won't re-queue on that same answer.
  - Matching order (`find_answer`): exact question, then the longest
    contained keyword, then EXACT profile labels (City/Country/Postal Code,
    exact only: "relocate to another city?" must not get "Singapore").
  - `/autoapply answer k=v` and `/autoapply answers` still work, and the
    legacy `profile.screening_answers` are merged in on read.
- **Scope:** `bot.auto_apply_platforms` = `["linkedin", "indeed"]`. A
  Greenhouse/Lever/Ashby/Workday hand-off still has an applier but is
  recorded as `manual_required` ("auto-apply is limited to …").
- **Closed postings:** LinkedIn's "No longer accepting applications" gives
  status `closed`, at routing time or at apply time (an old approval).
  Before, it was "Easy Apply button not found → manual".
- **Old approvals:** approving a still-pending review applies the STORED
  tailored resume, cover letter and link. Nothing is re-searched or
  re-generated, and there's no expiry yet. A deleted or decided review says
  "no longer active".
- `_final_submit` now sets `_submit_clicked` BEFORE `element.click()` (a
  click can dispatch and then raise, which must not be retried).

## First real LinkedIn run + hardening (2026-10-02)
- **5 real Easy Apply submissions**, all confirmed on LinkedIn's job page
  ("Application submitted"): MS Capital (#38), SHIELD (#40), Hays (#41),
  TCS (#42), Unison (#45). 13 screening answers were given via Telegram
  tap/reply, and apps re-queued themselves.
- **Confirmation bug (fixed):** LinkedIn re-renders right after Submit,
  destroying the context `_wait_for_confirmation` waited in, and ANY error
  counted as "not confirmed". MS Capital and Hays were sent but reported
  unconfirmed. Now only a timeout means no; other errors retry. LinkedIn also
  falls back to re-reading the job page (`confirm_on_job_page`, read-only).
  #38/#41 were re-marked applied after that check.
- **Cover-letter crash (fixed):** on the review page "Cover letter" also
  labels a read-only section; `get_by_label` matched it and `input_value()`
  threw (SHIELD, before Submit). Now `get_by_role("textbox", name=/cover letter/)`.
- **Follow-company (fixed, verified live):** the box is `div[role=checkbox]
  [aria-label^="Follow …"][aria-checked]` around a hidden input with an empty
  label. The old code read the label and never unticked it, so the 5 run
  companies are probably followed.
- "Location (city)" shows `urn:li:geo:…` on the review page. That is
  LinkedIn's own unlabelled, optional autocomplete; the bot doesn't touch it.
- **Headless by default:** `bot.headless=True`, and `apply_mode="watch"`
  forces a window. A headless Easy Apply dry run was verified end to end, but
  Indeed is skipped headless. The seed uses `review` + headless.
- **Search coverage (fixed):** each title×location combo gets ≤3 pages / ≤10
  NEW jobs, and the starting combo rotates per cycle. `is_seen(external_id)`
  (recorded in Mongo, or skipped this run) is checked BEFORE a description
  fetch, and seen jobs don't count. Results are sorted by date (`sortBy=DD`).
  "Remote" = `f_WT=2` on the real location. Both earlier live runs had only
  ever searched "AI Engineer"/Singapore.
- **Resilience:** `run_bot` wraps each cycle and backs off 30s→5min on
  failure (Mongo blip, Telegram timeout); only Stop ends it.
  `_healthy_page` relaunches a dead browser, and `_run_cycle` skips one bad
  job (`JOB_ERROR`) instead of abandoning the platform. Unrecorded outcomes
  (filtered, sign-in-needed, no resume) are `SKIPPED_FOR_RUN`.
- **Lost review prompts:** `/autoapply approve|skip <id>`; `/autoapply
  pending` re-sends each review with live buttons. The review text shrinks
  the RAW cover letter to fit 4000 chars (the old `[:4000]` on finished HTML
  could split an entity and get the whole message rejected).
- **Daily limit:** `unconfirmed` (Submit clicked) counts, via
  `SUBMITTED_STATUSES` + `submitted_at`. The BotConfig default per_day is now
  5 (it was 50, risky for a deploy that never ran the seed).
- **Run settings from Telegram:**
  - `/autoapply start [N] [linkedin|indeed]` sets per-run overrides
    (`max_reviews_per_run`, `enabled_platforms`), not saved.
  - `/autoapply config` shows the settings.
  - `/autoapply set <titles|locations|platforms|per_day|min_score|
    pending_cap|headless|schedule|blacklist add/remove> <value>` saves them.
    Note: `scripts/seed_autoapply_profile.py` overwrites them all except
    screening answers.

## Deployment shape: Telegram on Render, the job loop on the Mac (2026-10-02)
- **Why not Render for the loop (measured, not guessed):** the real image
  under a 512MB cap idles at 72MB for the whole service, but headless
  Chromium doing a LinkedIn Easy Apply was OOM-killed twice: once plain
  (392MB+ sampled, "Page crashed") and once with images/media/fonts blocked
  and fewer processes (506MB peak, then hung 13+ min on the dead browser).
  An OOM on Render would take the digest and public to-do bots down too.
  LinkedIn also trusts the home IP, and Indeed needs a visible browser.
- **The split (`autoapply/control.py`):** Render's to-do bot handles
  `/autoapply`, but `start`/`stop`/wake-ups/login taps are written to the
  `control` collection (`loop_control` doc). The Mac runs
  `scripts/autoapply_runner.py` (a launchd agent `com.autoapply.runner`,
  installed by `scripts/install_autoapply_runner.py`; logs in
  `.autoapply_local/runner.log`). It polls every 3s, starts/stops `bot_loop`,
  relays wake/login, and writes a `runner` heartbeat. `/autoapply status`
  shows "Mac runner online/offline", and stale means no heartbeat for 45s.
  - A run is resumed after a reboot if `desired` is still `running`.
  - A run that exits by itself (e.g. the loop lock is held) sets `desired`
    back to stopped, so it isn't restarted in a tight loop.
  - A runner lease (`locks` doc `runner`, 30s) means only one runner acts;
    others stand by. The loop lock (`bot_loop`, 10min) still means one loop.
  - `caffeinate -i` is held only while a run is active. A closed lid still
    sleeps the Mac.
  - `AUTOAPPLY_RUN_IN_PROCESS=1` runs the runner inside a local server
    (dev only). The Render image has NO browser.
- **Shared database:** Render needs `AUTOAPPLY_MONGO_DB=autoapply_dev`
  (render.yaml), plus the same `AUTOAPPLY_ENCRYPTION_KEY` as the Mac's
  `.env`, plus `TODO_OWNER_USER_ID`.
- **LinkedIn session lesson:** the session was used ONCE from a Linux Docker
  container (a different device fingerprint, same IP) and LinkedIn revoked
  `li_at` within the hour. The li_at session must only be used by the Mac
  profile it came from. `BrowserManager` seeding now only fills a MISSING
  session and never overwrites. The uploaded-session and profile-file
  storage (session_store) stays for a possible future cloud move. An expired
  session triggers the Telegram message to run
  `python scripts/autoapply_login.py linkedin` on the Mac.

### Still flagged, not built
- **The day/hour scheduler** (`core/scheduler.py`'s `BotScheduler` isn't
  ported) — needed before trusting `max_applications_per_day` over an
  unattended multi-day run; `applied_today`/`jobs_found_today` still don't
  reset at midnight.
- **Workday** — add once the other 5 appliers have proven out against real
  forms.

## Planned: AutoApply merge (job-application bot) — decided 2026-09-24, not yet built
A third co-hosted service, `autoapply/`, following the same mount pattern as `todo_bot/` and
`gh_approver/`. Source plan: `job-automation/Job Application Automation — Build & Deploy Plan for
Claude Code.md`. This section is the Phase-1 "merge strategy in writing" the plan requires before
any code lands — update it as the build actually progresses, don't just leave it as intent.

- **Fork**: the plan named `a-keshari/AutoApplyJob` as the base — that repo/account **does not
  exist** (404, no public repos). Forked `AbhishekMandapmalvi/AutoApply` directly instead (matches
  the plan's own description of the base tool exactly); it's at
  `https://github.com/suryaansh2002/AutoApply`, cloned locally under `job-automation/AutoApply/`.
- **Merge strategy — port to native FastAPI, don't bridge WSGI.** AutoApply ships as Flask +
  Flask-SocketIO (`async_mode="gevent"`) with a Playwright bot loop run in a background `threading.Thread`
  (see its `app.py`/`app_state.py`). This host is pure ASGI/asyncio with zero WSGI code anywhere, so:
  - Its `routes/*.py` Flask blueprints get rewritten as FastAPI routers, mounted the same way
    `todo_app`/`gh_app` are in `app/main.py` (own prefix, own lifespan-driven startup).
  - **Playwright itself is NOT converted to Playwright's async API.** Its sync API keeps running
    in a dedicated background thread exactly as AutoApply already does (`bot_thread` in
    `app_state.py`) — FastAPI routes only read/write thread-safe shared state to talk to it
    (`run_in_threadpool` for anything blocking). Rewriting the whole scraping/applying stack to
    async Playwright would be a much bigger, riskier port for no real benefit here.
  - **Flask-SocketIO's realtime dashboard is dropped**, not bridged — gevent's greenlet model has
    no clean bridge into this process's asyncio loop. Replace with polling (`GET /autoapply/status`)
    from the dashboard JS, or a native FastAPI `WebSocket` route later if push updates turn out to
    matter. Don't try to keep SocketIO alive through a WSGI shim.
- **AutoApply is built as a local single-user desktop tool — this matters for what Phase 2 has to
  migrate, not just "SQLite → Mongo":**
  - SQLite lives at a local `get_data_dir()` path; resumes/cover letters/job descriptions/browser
    profile (Playwright's persistent context / login cookies) are all plain files under that same
    dir; the Flask `SECRET_KEY` and API auth token are themselves generated once and persisted to
    local dotfiles (`.flask_secret`, `.api_token`) in that dir. **None of this survives Render** —
    no persistent disk on the free tier, and containers restart. All of it moves to Mongo/env vars
    per the plan's Phase 2, including the secret key and API token (generate once, store in Mongo
    or env, don't regenerate per boot or every login breaks).
  - It binds to `127.0.0.1` and its own lessons-learned notes say "never `0.0.0.0` for local-only
    applications" — that constraint no longer applies once this is a mounted sub-app behind
    uvicorn's own bind; don't carry the 127.0.0.1 assumption into the ported routes.
  - `shell/`, `autoapply.spec`, the PyWebView GUI launcher, and Electron tray code are the desktop
    packaging layer — **none of it gets ported.** Only `app.py`'s factory logic, `routes/`, `core/`,
    `bot/`, `config/`, `db/` are in scope.
  - AutoApply's own `.claude/CLAUDE.md` defines a 16-role "enterprise engineering framework" for
    itself (GitHub issues, branch-per-role, mandatory SAD/SRS docs, etc.) — **that governance does
    not apply to this integration work.** This repo's own lighter conventions (this file) govern.
- **PDF storage**: owner chose to keep generated resume/cover-letter PDFs **in MongoDB**, not
  object storage (R2/S3) — the plan flagged object storage as "optional but recommended" and the
  owner traded that recommendation for one fewer moving part/credential, matching "MongoDB Atlas as
  the sole datastore." Revisit only if document size or Mongo storage actually becomes a problem.
- **Prerequisites already satisfied by this repo** (don't re-collect these): Mongo Atlas
  (`mongodb+srv://`), Groq API key, `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` are all already set as
  this service's env vars. New ones needed for autoapply specifically: platform login credentials
  (LinkedIn/Indeed/Greenhouse/Lever/Workday/Ashby — **not yet provided**, deferred to right before
  Phase 6 deploy per the owner), and no separate Telegram bot token — alerts/commands route through
  this bot's existing `app/bot/telegram.py`, same pattern as `TODO_*`.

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
- **To-do bot: the Telegram callback round-trip has never been verified by a test.** Tap → edit
  message → toast is reasoned-about, not observed; it needs a real webhook. Same for the habit
  cards actually firing on schedule.
- **To-do bot cost constants are wrong.** `todo_bot/config.py`'s `groq_llm_usd_per_1m_*` are
  llama-3.3-70b's rates, left over from the decommissioned model. Only affects `/cost` estimates.
- **To-do bot has no unit tests.** The 20 tests in `tests/` are digest-only. Habits, the keyboard
  builder and the dashboard were verified by throwaway scripts against `voice_todo_dev`; worth
  promoting the useful ones into `tests/` if the bot keeps growing.
- **PR approver: the happy path is verified in production (2026-09-17), the FAILURE paths are
  not.** One real approval has gone through end to end. The 409 `self_approval` branch, the 502
  `bad_token`/`forbidden` branches and the 504 timeout have only ever been exercised against
  stubs, so their real-world wording is still assumption.
- **⚠️ PR approver: `shiv0112`'s token is over-scoped and needs rotating (added 2026-09-18).**
  It was requested with `repo` only; what came back carries `admin:enterprise`, `admin:org`,
  `admin:org_hook`, `admin:repo_hook`, `delete:packages`, `workflow`, `user`, `gist` and more —
  effectively full account control over the thout-ai org. The owner chose to ship it and rotate
  afterwards. **That token is in git history permanently, so the replacement is not complete
  until the old one is REVOKED on GitHub** (github.com/settings/tokens) — updating the YAML alone
  leaves it live. Ask for a `repo`-only token, update `github_accounts.yaml`, redeploy, confirm,
  then revoke.
- **PR approver: nobody can approve their own PR.** With `suryaansh2002` and `shiv0112`
  configured, each covers the other. A PR authored by both-or-neither of them still needs a third
  account. Verify authorship (`GET /repos/{o}/{r}/pulls/{n}` → `user.login`) before assuming a 409
  is a bug.
- **PR approver: no idempotency.** A retried request submits a second approving review. GitHub
  allows this and it is harmless, but a caller that retries on timeout will double-post.
- Test coverage is intentionally narrow (selection math + resilience). The bot surface and the LLM
  generation paths are validated by preview runs, not unit tests.

## Working style the user expects
- Be honest and measure before claiming — when something looks wrong, run a diagnostic and show
  the data rather than guessing.
- Test to the admin chat, get approval, then do anything that sends for real.
- Flag side effects, especially anything touching the shared DB or other people's accounts.
