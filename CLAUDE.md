# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md).
This file is the "what you'll wish you'd known" — conventions, gotchas, current status, and
the safe way to test.

## What this is
One FastAPI process hosting **several separate products** that share a repo and a container —
and nothing else:

1. **The digest** (`app/`) — fetch AI/ML news → score with Groq → rank/dedupe → store in
   MongoDB → deliver to Telegram, plus an on-demand bot (`/ask`, deep-read, paper-maths) over
   the archive. **Personal**: the owner plus a short comped-friends delivery list.
2. **The voice to-do bot** (`todo_bot/`, mounted at `/todo`) — voice/text tasks and daily habit
   tracking. **Open to anyone** since 2026-09-14, with onboarding and an admin dashboard.

3. **The GitHub PR auto-approver** (`gh_approver/`, mounted at `/gh`) — one endpoint that
   approves a PR as whichever of the owner's GitHub accounts the request names. **Owner-only**,
   via a static `x-api-key`. Added 2026-09-17.
4. **The trading lab** (`vendor/trading-lab`, mounted at `/trading`) — an LLM paper-trading bot
   on Alpaca **paper**, with its own Telegram ops bot and Mongo database. **Owner-only**. Added
   2026-10-18; see [Trading lab](#trading-lab-paper-trading--lives-in-its-own-repo-vendored-here-added-2026-10-18).

5. **The WhatsApp scheduler** (`wa_scheduler/`, mounted at `/wa`) — one-off messages sent from
   the owner's **personal** WhatsApp number at a set time. **Owner-only**. Added 2026-10-20; see
   [WhatsApp scheduler](#whatsapp-scheduler-wa_scheduler--added-2026-10-20).
6. **The Claude Code bridge** (`claude_bridge/`, mounted at `/claude`) — answer local Claude Code
   sessions from Telegram: a Mac-side hook posts each finished turn to a DEDICATED bot, and your
   reply is routed back to the right session by `session_id`. **Owner-only** (one chat id, two
   fail-closed secrets). Added 2026-11-18; see [Claude Code bridge](#claude-code-bridge-claude_bridge--added-2026-11-18).
   Full docs: [docs/claude-bridge-server.md](docs/claude-bridge-server.md).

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
- **`claude_bridge/`** — the Claude Code <-> Telegram bridge, mounted at `/claude`. `main.py` (routes +
  auth), `handlers.py` (owner check + routing rules + callbacks), `store.py` (all state access),
  `telegram.py` (client + formatting), `db.py` (collections + TTL indexes), `hook/` (the Mac-side
  hook; not imported by the server). Own Mongo db (`claude_bridge`, `_dev` off prod); its indexes are
  created from `app/main.py`'s sibling startup.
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

## AutoApply (job-application bot) — lives in its own repo, vendored here
- **Source of truth: github.com/suryaansh2002/autoapply-bot** (private). This
  repo vendors it with `git subtree` at `vendor/autoapply-bot` (the Dockerfile
  runs `pip install --no-deps ./vendor/autoapply-bot`; locally it's
  `pip install -e vendor/autoapply-bot --no-deps`). **Don't edit
  `vendor/autoapply-bot/` here.** Change it in autoapply-bot, then:
  `git subtree pull --prefix=vendor/autoapply-bot https://github.com/suryaansh2002/autoapply-bot.git main --squash`.
  Its own docs (README, docs/, CLAUDE.md) cover the design, history and lessons.
- **What runs where:**
  - The job loop (Playwright) runs on the owner's Mac, from the autoapply-bot
    checkout (launchd agent `com.autoapply.runner`).
  - This service only hosts the Telegram side. It must **never** launch a
    browser here: headless Chromium was measured OOM-killed in 512MB, which
    would take the digest and to-do bots down too. The image has no browser
    on purpose.
- **Wiring in this repo:**
  - `todo_bot/main.py` routes `/autoapply …` → `autoapply.telegram_bridge.handle_command`;
    callbacks starting `aa_review:`/`aa_login:`/`aa_q:` → `handle_callback`;
    and a text reply to another message → `handle_reply` (if it returns False,
    the message is a normal to-do instruction; covered by
    `tests/test_todo_reply_routing.py`).
  - `app/main.py` mounts `autoapply.main:app` at `/autoapply` (read-only API,
    behind `AUTOAPPLY_API_KEY`) and connects `autoapply.db` at startup.
    `AUTOAPPLY_RUN_IN_PROCESS=1` runs the runner inside this server (local
    testing only).
- **Render env vars:** `AUTOAPPLY_MONGO_DB=autoapply_dev` (the Mac's db —
  commands reach the Mac through it), `AUTOAPPLY_ENCRYPTION_KEY` (identical to
  the Mac's), `TODO_OWNER_USER_ID` (the only account /autoapply answers),
  `AUTOAPPLY_API_KEY`. `MONGO_URL` and `TODO_TELEGRAM_BOT_TOKEN` are reused.
- **Local Telegram testing:** point ONLY the to-do bot's webhook at ngrok (set
  it directly with setWebhook; `scripts/set_webhooks.py` sets BOTH bots), and
  restore `https://ai-digest-ahn5.onrender.com/todo/telegram/webhook` afterwards.

## Trading lab (paper trading) — lives in its own repo, vendored here (added 2026-10-18)
- **Source of truth: github.com/suryaansh2002/trading-test-bot** (private), vendored with
  `git subtree` at `vendor/trading-lab`. **Don't edit it here.** Change it there, then:
  `git subtree pull --prefix=vendor/trading-lab https://github.com/suryaansh2002/trading-test-bot.git main --squash`.
  Its `HANDOVER.md` and `docs/` (verification, llm_baseline, deployment) cover the design.
- **What it is:** a multi-agent LLM (QuantHarness) trader on an Alpaca **PAPER** account. It's
  hard-wired to paper: the code refuses to start unless `ALPACA_IS_PAPER=true`, and the
  always-on part's Alpaca client has the paper URL as a constant. Its own Telegram bot (NOT
  `TELEGRAM_BOT_TOKEN`), its own Mongo database (`trading_lab`; dev runs default to `trading_lab_dev`).
- **What runs where (memory is the constraint):**
  - The always-on part (`lab.service`) runs in THIS process: Telegram webhook at
    `/trading/telegram/webhook`, a scheduler firing at :31 ET on trading days (Alpaca calendar),
    a 60 s monitor + digests, and `GET /trading/health`. It's light: measured ~74 MB standalone, and
    this whole container idles at ~88 MB with it running.
  - Each hourly iteration is a **child process** (`python -m lab.iteration`) that loads the heavy
    stack (LangGraph, matplotlib, TA-Lib, pandas), trades, journals and exits. Memory comes back
    every hour, and if it's ever OOM-killed the kernel picks the child, not uvicorn.
    QuantHarness's 600-dpi chart alone peaked at ~570 MB, so `chart_max_dpi: 150` in its
    config.yaml is load-bearing; don't raise it.
- **Gating:** starts only if `TRADING_ENABLED=true` (render.yaml), so dev runs of this app don't
  register its webhook or trade. If `lab` isn't installed (a local venv without its deps),
  `/trading` simply isn't mounted. Startup failures are logged and skipped, never fatal.
- **Restarts/deploys:** state lives in Mongo + Alpaca. Order ids are derived from the decision bar,
  so a re-run can't double-submit. A deploy mid-session triggers a catch-up iteration ~60 s after
  boot if the last one is over 50 min old. Bracket stops sit at Alpaca, so they keep working while
  this is down.
- **Monitoring:** the in-process monitor can't report this process dying, so point an uptime monitor
  at `/trading/health` (503 when no iteration has completed on schedule during market hours).
- **Local testing:** run it standalone from the trading-test-bot checkout
  (`scripts/run_service.py`, Telegram long polling). It refuses to long-poll while a webhook is
  registered, so it can't silently steal the production bot.

## Pocket Home server (push notifications) — lives in its own repo, vendored here (added 2026-10-30)
- **Source of truth: github.com/suryaansh2002/pocket-home** (private), vendored with `git subtree` at
  `vendor/pocket-home` (the whole repo comes along; only `backend/` is installed, the rest is excluded in
  `.dockerignore`). **Don't edit it here.** Change it there, then:
  `git subtree pull --prefix=vendor/pocket-home https://github.com/suryaansh2002/pocket-home.git main --squash`.
- **What it is:** the server extras of a private two-person pixel-room PWA (Supabase + Vercel): Web Push
  subscribe/unsubscribe, a "your partner posted" hook and a daily reminder. Stateless: no Mongo, no startup hook,
  no scheduler here (pg_cron and a Supabase trigger call it). Memory/CPU: negligible.
- **Wiring:** `app/main.py` mounts `pocket_home.main:app` at `/pocket` (optional import, like the trading lab).
  `GET /pocket/health`; `POST|DELETE /pocket/v1/push/subscribe` (Supabase user token);
  `POST /pocket/v1/hooks/quest-posted` and `/pocket/v1/jobs/daily-reminder` (`x-webhook-secret`). Dockerfile:
  `pip install --no-deps ./vendor/pocket-home/backend`; its one extra dependency, `pywebpush`, is in `requirements.txt`.
  Tests: `tests/test_pocket_home_mount.py`.
- **Env vars (render.yaml):** all `POCKET_`-prefixed (so they can't clash with the rest): `POCKET_SUPABASE_URL`,
  `POCKET_SUPABASE_ANON_KEY`, `POCKET_SUPABASE_SERVICE_ROLE_KEY` (secret), `POCKET_WEBHOOK_SECRET`,
  `POCKET_VAPID_PUBLIC_KEY`, `POCKET_VAPID_PRIVATE_KEY`, `POCKET_VAPID_SUBJECT`, `POCKET_CORS_ORIGINS`.
  Unset = it answers 401/503, it never breaks the other services. The Supabase trigger/cron SQL lives in
  pocket-home (`backend/supabase/push_hooks.sql`) and points at `https://ai-digest.suryaanshrathinam.com/pocket`.

## WhatsApp scheduler (`wa_scheduler/`) — added 2026-10-20
One-off (never recurring) messages from the owner's own number. The owner says "message X at
T", Claude calls `POST /wa/messages` with `x-api-key: $WA_API_KEY`
(`{to: "+65…", text, send_at: ISO WITH offset, label?}`); `GET /wa/messages`, `DELETE
/wa/messages/{id}`, `GET /wa/status`. Times are stored UTC and echoed in `Asia/Singapore`.

- **Unofficial client, by decision.** WhatsApp has no API for personal numbers; this links as a
  companion device (Settings > Linked devices, shown as "Scheduler") via **neonize** (Python over
  Go's whatsmeow). It breaks WhatsApp's ToS; the owner accepted the ban risk on their main number.
  NOT whatsapp-web.js/Puppeteer — Chromium OOMs in this 512MB container.
- **neonize is never imported by the server.** It loads a Go runtime over FFI; a crash there
  would kill every product in the process. The server (`main.py`) only stores messages and runs a
  30 s poll loop; when something is due it runs `python -m wa_scheduler.send` as a child, which
  restores the session, connects, sends, saves the session, exits. Keep it that way.
- **The session is a SQLite file, persisted in Mongo GridFS** (`whatsapp.session`; dev:
  `whatsapp_dev`). Render's disk is wiped on deploy. Paired LOCALLY with
  `APP_ENV=prod .venv/bin/python -m wa_scheduler.pair` (QR, or `--phone` for a code). The DB
  follows `APP_ENV` like the digest's, so a dev pairing is never used by prod.
- **Never resend on doubt.** A message is claimed atomically (`pending → sending`); one stuck in
  `sending` (child died) is marked failed and reported as "MAY have been delivered", not retried.
  Pending messages more than `max_late_minutes` (60) overdue are failed + reported, not sent late.
  A Mongo lease lock keeps one WhatsApp connection at a time (two kick each other off).
- **Keepalive**: a connect every `keepalive_hours` (72) with nothing to send, so the linked device
  isn't dropped for inactivity and a dead session is noticed before a real message is due.
- Every send/failure is reported to the owner's chat through the DIGEST bot, plain text.
- Runs only with `WA_ENABLED=true` (render.yaml) AND `crons_allowed_here()`; the API works anywhere.
- Image needs `libmagic1` (neonize imports python-magic) — in the Dockerfile.

## Claude Code bridge (`claude_bridge/`) — added 2026-11-18
Two-way link between local Claude Code sessions (a Stop hook on the owner's Mac) and a DEDICATED
Telegram bot, mounted at `/claude`. The spec file was deleted after the build (it held a bot token).
The Mac-side hook is built separately against the contract below.

- **Routes:** `POST /claude/notify`, `GET /claude/reply/{session_id}` (both `X-Bridge-Secret`,
  constant-time, empty-body 401, fail CLOSED when `BRIDGE_SHARED_SECRET` unset), `GET /claude/health`
  (open), `POST /claude/telegram/webhook` (`X-Telegram-Bot-Api-Secret-Token`).
- **Deviates from the spec in two places, both because the digest already owns the name:** the
  webhook is `/claude/telegram/webhook` (not `/telegram/webhook`), and its secret is
  `TELEGRAM_BRIDGE_WEBHOOK_SECRET` (not `TELEGRAM_WEBHOOK_SECRET`). Don't "fix" either.
- **Own bot, own database:** `TELEGRAM_BRIDGE_BOT_TOKEN` (never the digest's/to-do's), Mongo db
  `claude_bridge` (`claude_bridge_dev` unless `APP_ENV=prod`). Collections keep the spec's names
  (`bridge_sessions`, `bridge_message_map`, `bridge_replies`, `bridge_pending_routes`).
- **Everything is keyed on `session_id`** (`store.pop_reply` filters on it; tested). "Waiting" is
  *inferred* from `last_polled_at` within `BRIDGE_WAITING_WINDOW_SECONDS`, never a flag, so a dead
  hook stops counting by itself. One deliberate addition: delivering a reply clears
  `last_polled_at`, because the hook stops polling then and the session would otherwise look
  "waiting" for up to 30 s more and swallow a plain message meant for another one.
- **Only `TELEGRAM_BRIDGE_CHAT_ID` can influence a session** — both `chat.id` AND `from.id` must
  match; anything else is dropped silently. Unset => drops everything.
- **Cleanup is Mongo TTL indexes** (`db.init_indexes`, run from `app/main.py`'s sibling startup),
  not a scheduler: replies 24h, pending routes 1h, message map + sessions 7d.
- **No rate limit** on `/claude/*`: the repo has no rate-limit helper (spec: skip and note it).
  The shared secret is the only gate.
- **Logs carry short tags and ids only** — never the token, secrets or message bodies. Telegram
  errors are logged as method + status + Telegram's `description`, never the URL (it embeds the token).
- Tests: `tests/test_claude_bridge.py` (Mongo = mongomock-motor, Telegram = recording fake).

**Mac-side hook** (`claude_bridge/hook/telegram_bridge.py`, installed 2026-11-18). Source of truth is
the repo; the live copy is `~/.claude/hooks/telegram_bridge.py` (COPY it over after editing — no
symlink, so moving the repo can't break it). Registered globally in `~/.claude/settings.json`:
`Stop` -> `stop-async` with **`"asyncRewake": true`** (timeout 3600), `UserPromptSubmit` -> `prompt`,
`Notification` (matcher `permission_prompt`). Config + secret live in `~/.claude/telegram-bridge.env`
(chmod 600; `BRIDGE_BASE_URL`, `BRIDGE_SHARED_SECRET`); local log `~/.claude/telegram-bridge.log` (no
secrets or bodies); per-session poll locks in `~/.claude/telegram-bridge-state/`.
- **Flow (async, 2026-11-18):** wake Render via `/health` -> `notify` -> the turn ENDS immediately
  (UI free) while the hook keeps polling `reply` every 5s for up to 55 min. A reply is written to stderr
  with exit 2, which per the docs wakes Claude even when idle, as a system reminder. `local`, a timeout
  or ANY failure exits 0 silently. **Why not synchronous:** the first version blocked the turn
  (`{"decision":"block",...}`), so in `away` mode the spinner ran for up to 55 min and the session looked
  hung. `stop` still exists in the script as that fallback (swap the hook command back and drop
  `asyncRewake`). Docs: `asyncRewake` keeps its `timeout` enforced; plain `async` doesn't.
- **One poller per session:** each Stop takes `state/<session>.lock`; an older poller sees its token gone
  and stops. The `prompt` hook deletes the lock, so typing a prompt in the session cancels the pending
  Telegram wait (a reply that races the cancel is still delivered, never dropped).
- **Modes** (`/tgbridge auto|away|off|status` in Claude Code, or `python3 ~/.claude/hooks/telegram_bridge.py
  mode ...`; state in `~/.claude/telegram-bridge.mode`): `auto` (DEFAULT) messages only when the Mac has
  had no keyboard/mouse input for `BRIDGE_IDLE_SECONDS` (180; read from `ioreg` HIDIdleTime) and stops
  waiting the moment input resumes; `away` always messages and never yields; `off` never. The old
  `~/.claude/telegram-bridge.disabled` file still means `off`. If idle time can't be read it errs
  towards notifying. Esc at the laptop also works (Stop doesn't run on interrupts); the server stops
  counting the session as waiting within 30s either way.
- **Headless `claude -p` runs are skipped** (`is_headless`: nearest `claude` ancestor process has
  `-p`/`--print`). Checked 2026-11-18: the VS Code extension launches `claude` WITHOUT `-p`, so its
  sessions are unaffected. Do NOT detect headless via the transcript's `entrypoint` field: it is
  inherited from the parent env (a `claude -p` run from inside VS Code reports `claude-vscode`).
- **Block cap:** only relevant to the synchronous fallback (the async hook never blocks a stop). Claude Code caps consecutive Stop-hook blocks at 8 by default (`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`;
  `0` disables — verified in the env-vars docs). `~/.claude/settings.json` `env` sets it to 1000, not 0, so
  a runaway hook still has a net. It applies to sessions started after the edit.
- Sends the TAIL of long messages (the question is at the end); prefers the Stop input's
  `last_assistant_message`, falls back to parsing the transcript.
- Tests: `tests/test_claude_bridge_hook.py`.

## Dev-cron guard (`app.config.crons_allowed_here`) — added 2026-09-28
- A local server inherited `scheduler_enabled: true` and delivered the daily
  digest through the PRODUCTION bot (duplicates on 09-27 and 09-28). Now crons
  run only when `APP_ENV=prod`, or with `DEV_RUN_SCHEDULERS=1`.
- **Don't "fix" local runs with `scheduler_enabled=false`:** that path purges
  persisted jobs, and the to-do jobstore lives in `TODO_MONGO_DB=voice_todo`,
  the SAME database prod uses. A dev boot would have deleted production's
  reminder jobs.
- The local to-do bot serves real prod data whenever its webhook points at a
  local tunnel.

## Digest LLM backend switched from Groq to free providers — 2026-10-28
`GROQ_API_KEY` stopped being valid, taking the whole digest down (scoring,
summarizing, `/ask`, deep-read all go through `app/digest/pipeline.py`'s one
`_chat()` entry point). Replaced with the three-provider free fallback the
trading lab (`vendor/trading-lab`) already runs for its own daily job:
**NVIDIA -> OpenRouter -> Gemini**, all OpenAI-compatible, all free.

- **`_PROVIDERS` in `pipeline.py`** holds the ordered list (base URL, settings
  attr for the key, model, `extra_body` to disable "thinking" so a reasoning
  model doesn't burn its whole output budget on it, a hard wall-clock timeout
  via `asyncio.wait_for` — SDK timeouts alone don't catch OpenRouter's
  keep-alive whitespace — and a daily cap).
- **Never retry the same provider.** A provider's failures cluster (the
  lab's own data: ~20-50% of calls fail for a while after the first failure),
  so any error — including a timeout — moves on to the next provider
  immediately. The one exception: a response that looks like a rejected
  JSON-mode response gets ONE same-provider retry without `response_format`
  (same shape as the old Groq-specific `json_validate_failed` handling,
  generalized since not every provider degrades as strictly as Groq did).
  An empty completion (e.g. thinking still ate the budget) is also treated
  as that provider's failure, not a successful empty answer.
- **Quota is shared with the trading lab.** NVIDIA has no cap; OpenRouter
  (50/day total) and Gemini (500/day total) are split, and this project's
  slice is the `daily_cap` in `_PROVIDERS` (5 / 400) — conservative, since
  the trading lab's own daily job uses most of the shared pool. Calls are
  counted in the new `provider_usage` collection (`app/db.py`), keyed
  `"<provider>:<UTC date>"`, incremented BEFORE the call (so an attempt
  counts against the slice even if it fails) and checked before any capped
  provider is tried. The reset boundary is approximated as UTC midnight for
  both providers, even though Gemini's real reset is midnight Pacific — a
  few hours of slop, not worth modeling precisely for a 5-400 call budget.
- **No per-call pricing any more** — `GROQ_PRICING`/`_est_cost` are gone;
  `llm_usage.est_cost_usd` is just `0.0` since every current provider is a
  free tier. `model` in that collection is now `"<provider>/<model>"` (e.g.
  `nvidia/nemotron-3.5-super-vl-120b-a12b`) so a day's usage is still
  attributable per provider.
- **The `model=` kwarg to `_chat()` is now vestigial.** The two reasoning
  call sites (`/ask`, `/summarisemath`) still pass `model=_reasoning_model()`
  but `_chat` ignores it — the free providers have one fixed model each, no
  bigger/reasoning-vs-default split to choose between. Left in place rather
  than touched, since removing it would mean editing both call sites for no
  behavior change.
- **Groq itself is untouched everywhere else** — `todo_bot/` still uses
  `GROQ_API_KEY`/`TODO_GROQ_API_KEY` for intent parsing and transcription via
  its own client (`groq` package). Only the digest's `_chat()` moved off it.
  `requirements.txt` now has both `groq` (todo_bot) and `openai` (digest).
- **Not yet done: the actual key values.** `NVIDIA_API_KEY`/
  `OPENROUTER_API_KEY`/`GEMINI_API_KEY` are new `Settings` fields (optional —
  the app starts fine without them, `_chat` just has fewer providers to try
  and will raise "all LLM providers failed" once none are configured or all
  fail). The keys themselves live in `.env.shared-llm` (not in this repo, not
  pasted into any prompt) — add them to this repo's local `.env` AND to the
  Render dashboard (`sync:false`, same as the other secrets) before the next
  scheduled run needs them. Tests (`tests/test_resilience.py`) cover the
  fallback/cap/retry logic with `_call_provider` mocked — no real key or
  network needed to verify the LOGIC, but nothing will actually score or
  summarize a real digest until real keys are in place.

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
