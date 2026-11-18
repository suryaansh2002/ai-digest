# Claude Code ↔ Telegram Bridge — Server

The server half of a two-way bridge between local Claude Code sessions (a hook on the owner's Mac)
and a dedicated Telegram bot. It lives in this repo as the `claude_bridge/` package and is
mounted at **`/claude`** inside the same FastAPI process / Render service as everything else.

```
 Mac (Claude Code)                    Render (this service)                    Telegram
 ─────────────────                    ─────────────────────                    ────────
 Claude finishes a turn
   └─ Stop hook ── POST /claude/notify ──►  upsert session, send message ──────► you see it
                                            remember  message_id → session
   hook polls every 5 s                                                          you swipe-reply
   GET /claude/reply/{session_id} ───────►  ◄── POST /claude/telegram/webhook ◄─ (Telegram → server)
                                            route the reply to the right session
                  ◄── 200 {"kind","text"} ─ hand it over once, delete it
   └─ Claude continues in the same session
```

Several sessions can run at once. **Every piece of routing is keyed on `session_id`**; a reply for
one session is never returned to another (there is a test for exactly that).

- Client side (the Mac hook): [`claude_bridge/hook/telegram_bridge.py`](../claude_bridge/hook/telegram_bridge.py)
  — summarised in [§11](#11-the-client-the-mac-hook); the server doesn't depend on its internals.
- Operational notes for maintainers: the "Claude Code bridge" section of [CLAUDE.md](../CLAUDE.md).

---

## 1. Files

```
claude_bridge/
  main.py        FastAPI app: /notify, /reply/{id}, /health, /telegram/webhook (+ auth, size limit)
  handlers.py    Telegram update handling: owner check, routing rules, callbacks, /status
  store.py       every read/write of bridge state (sessions, message map, replies, pending routes)
  telegram.py    Bot API client (httpx) + message formatting/escaping/truncation
  db.py          Motor collections + index creation (TTL cleanup lives here)
  config.py      settings from env / .env
  hook/          the Mac-side Claude Code hook (client; not imported by the server)
tests/test_claude_bridge.py        44 server tests (mongomock-motor + a recording Telegram fake)
tests/test_claude_bridge_hook.py   hook tests
```

`app/main.py` imports the sub-app, mounts it at `/claude`, and calls `db.init_indexes()` from the
sibling-startup block (Starlette doesn't run a mounted sub-app's own lifespan).

## 2. Configuration

All read from environment variables (or the repo-root `.env`, anchored by path so it works from any
working directory). Nothing is hardcoded; nothing here is ever logged.

| Variable | Required | Purpose |
|---|---|---|
| `TELEGRAM_BRIDGE_BOT_TOKEN` | yes | The bridge's **own** bot. Never reuse the digest / to-do / trading bots' tokens. |
| `TELEGRAM_BRIDGE_CHAT_ID` | yes | The owner's personal chat id — the **only** sender that can influence a session. Unset ⇒ every Telegram update is dropped. |
| `BRIDGE_SHARED_SECRET` | yes | Mac → server auth (`X-Bridge-Secret`). Unset ⇒ `/notify` and `/reply` answer 401 to everyone (fails closed). |
| `TELEGRAM_BRIDGE_WEBHOOK_SECRET` | yes | Telegram → server auth (`X-Telegram-Bot-Api-Secret-Token`, set via `setWebhook`'s `secret_token`). Unset ⇒ the webhook answers 401 (fails closed). |
| `BRIDGE_WAITING_WINDOW_SECONDS` | no (30) | A session is "waiting" if its hook polled within this many seconds. |
| `BRIDGE_MONGO_URL` / `MONGO_URL` | no | Mongo connection; falls back to the shared `MONGO_URL`. |
| `BRIDGE_MONGO_DB` | no | Overrides the database name (see §4). |
| `APP_ENV` | (shared) | `prod` ⇒ database `claude_bridge`; anything else ⇒ `claude_bridge_dev`. |

Generate secrets with `openssl rand -hex 32`. On Render they are `sync: false` entries in
`render.yaml` (values live in the dashboard); locally they live in the gitignored `.env`.

> **Naming note.** The webhook secret is `TELEGRAM_BRIDGE_WEBHOOK_SECRET`, not
> `TELEGRAM_WEBHOOK_SECRET`: that name already belongs to the digest bot's webhook in this same
> process. Likewise the bridge's webhook path is `/claude/telegram/webhook`, because the digest owns
> `/telegram/webhook`. Don't "unify" either.

## 3. HTTP API

### Authentication

`/notify` and `/reply/*` require the header `X-Bridge-Secret: <BRIDGE_SHARED_SECRET>`, compared in
constant time (`hmac.compare_digest` on bytes). A missing or wrong secret — or no secret configured —
returns **`401` with an empty body** (nothing to tell a caller who guessed wrong).

### `GET /claude/health`
No auth. `200 {"ok": true}`. The hook calls it first to wake a sleeping Render instance.

### `POST /claude/notify`
Called by the hook when Claude finishes a turn (or hits a permission prompt).

```json
{
  "session_id": "a3f9c2e1-....",
  "project": "api-server",
  "branch": "feat/auth",
  "kind": "stop",
  "message": "Done with the refresh-token logic. Should I add rate limiting?"
}
```

| Field | Notes |
|---|---|
| `session_id` | Required string, 1–128 chars. Claude Code's session id. |
| `project` | Default `"unknown"`. Clipped to 100 chars. |
| `branch` | Nullable. Clipped to 100 chars. |
| `kind` | `"stop"` (default) = Claude finished a turn; `"notification"` = permission prompt. Anything else ⇒ 422. |
| `message` | Default `""`. Ignored for `kind: "notification"`. |

What it does, in order:
1. Upserts the session (§4) — assigns its `short_tag` on first sight, refreshes `project`/`branch`.
2. Formats the Telegram message (§6) and sends it to `TELEGRAM_BRIDGE_CHAT_ID`.
3. Saves `telegram_message_id → session_id` in the message map.
4. Responds.

| Status | Body | When |
|---|---|---|
| `200` | `{"ok": true, "short_tag": "a3f9", "telegram_message_id": 123}` | sent |
| `401` | *(empty)* | bad/missing secret |
| `413` | `{"ok": false}` | body over 64 KB (checked on `Content-Length` and again on the real body) |
| `422` | `{"ok": false}` | invalid JSON/fields, bad `kind`, empty or >128-char `session_id` |
| `502` | `{"ok": false}` | the Telegram send failed, **including** token or chat id not configured |

The session row is created even when the Telegram send fails (step 1 precedes step 2). On a 502 the
error is logged as method + HTTP status + Telegram's own `description` — never the URL, which
contains the bot token.

### `GET /claude/reply/{session_id}`
Polled by the waiting hook (~every 5 s).

1. Sets `last_polled_at = now` on the session, creating the row if it doesn't exist (project
   `"unknown"` until a `notify` fills it in). A poll never overwrites `project`/`branch`.
2. Atomically removes and returns the **oldest** undelivered reply for **this** session
   (`find_one_and_delete`, sorted by `created_at` then `_id`), so a retried poll can't deliver twice:
   - `200 {"kind": "message", "text": "yes, add rate limiting"}`
   - `200 {"kind": "local", "text": ""}` — "I'll handle it at the laptop"
3. Otherwise `204` with no body.

After handing over a reply the server clears the session's `last_polled_at` (the hook stops polling
once it has a reply and Claude resumes, so the session must not keep *looking* "waiting" for up to
30 s more). `401` as above; `422 {"ok": false}` for a `session_id` over 128 chars.

### `POST /claude/telegram/webhook`
Telegram → server. Registered with `setWebhook` (see §10).

- Wrong or missing `X-Telegram-Bot-Api-Secret-Token` ⇒ `401`, empty body.
- Any authenticated request gets **`200 {"ok": true}` no matter what** — including ignored updates and
  even if handling throws (the exception is logged). Otherwise Telegram would retry the same update
  forever.
- Only `message` and `callback_query` updates are handled; everything else (edited messages, channel
  posts, …) is ignored.

## 4. Data model

Mongo database **`claude_bridge`** when `APP_ENV=prod`, **`claude_bridge_dev`** otherwise (a local
run can never touch production sessions). It is the same Atlas cluster the rest of the repo uses;
no new database server or add-on. Collection names follow the original design.

| Collection | `_id` | Fields | Cleanup (TTL index) |
|---|---|---|---|
| `bridge_sessions` | `session_id` | `short_tag` (unique), `project`, `branch`, `last_polled_at` (nullable), `created_at`, `updated_at` | `updated_at` + 7 days |
| `bridge_message_map` | Telegram `message_id` | `session_id`, `created_at` | `created_at` + 7 days |
| `bridge_replies` | ObjectId | `session_id`, `kind` (`message`\|`local`), `text`, `created_at`; index `(session_id, created_at)` | `created_at` + 24 h |
| `bridge_pending_routes` | 8-char random token | `text`, `created_at` | `created_at` + 1 h |

**Cleanup is done by Mongo itself** (TTL indexes created by `db.init_indexes()` at startup), not by a
scheduler — it survives restarts and needs no cron. Mongo's TTL monitor sweeps roughly once a minute,
so deletion happens "within a minute or so" of expiry.

### `short_tag`
The 4-hex-char label shown as `#a3f9`. It is the first 4 hex characters of the session id (so for a
UUID it's just its first four hex digits). Ids with fewer hex characters (e.g. `test-1111-aaaa`) are
topped up from a SHA-256 of the id, so a tag is always hex and always stable for a session. It is
**unique** (index). On a collision with a live session the tag is extended — 6, 8, 10, then 12
characters. Because sessions expire after 7 days, "collides" means "collides with a session active
in the last 7 days".

### "Waiting"
A session is **waiting** when `now − last_polled_at ≤ BRIDGE_WAITING_WINDOW_SECONDS`. It is
*inferred from polling*, never a flag: a crashed, killed or timed-out hook simply stops polling and
drops out of the waiting set by itself. This one definition drives routing (§5), `/status`, and the
"isn't waiting" rejections. `kind: "notification"` messages don't start a wait (the hook doesn't poll
for them), so a reply to one is answered with "isn't waiting".

## 5. Telegram webhook behaviour

### Who may talk
Every update is first checked against `TELEGRAM_BRIDGE_CHAT_ID`: **both** `chat.id` **and** `from.id`
must equal it (in a private chat they're the same number; requiring both means a group the owner
happens to be in can't be used). Anything else is **dropped silently** — no reply, no log of content.
If the chat id isn't configured, everything is dropped.

### Routing a text message
Evaluated top to bottom:

| # | Situation | Action |
|---|---|---|
| 1 | No `text` (photo, voice note, file, sticker…) | Reply **"Only text replies are supported for now."** |
| 2 | `/status` (also `/status@botname`) | List waiting sessions as `#a3f9 api-server (feat/auth)` (branch omitted if none), one per line — or **"No sessions are waiting."** Up to 20, most recently polled first. |
| 3 | `/start` or `/help` | A one-paragraph usage hint. (Not Claude input.) |
| 4 | A **reply** to a bot message that is in the message map, and that session is waiting | Target = that session. |
| 5 | A reply to a mapped message whose session is **not** waiting | **"#a3f9 isn't waiting for a reply right now."** Nothing is stored. (If the session row has already expired: "That session isn't waiting for a reply right now.") |
| 6 | A reply to a message **not** in the map | **"I can't tell which session that's for. Reply to one of my session messages."** |
| 7 | Not a reply, exactly **1** session waiting | Target = that session. |
| 8 | Not a reply, **2+** waiting | Store the text as a pending route and send **"Which session?"** with one inline button per waiting session (§5.2). |
| 9 | Not a reply, **0** waiting | **"No sessions are waiting for a reply right now."** |

Once a target is chosen the text is trimmed. If it is exactly `local` (case-insensitive) a reply of
`kind: "local"` is stored (empty text); otherwise `kind: "message"` with the text. The bot confirms
with **"↪️ Sent to #a3f9"** (or **"↪️ Sent to #a3f9 (handle it at the laptop)"** for `local`).

### 5.2 Callback queries (the "Which session?" buttons)
Button label: `#a3f9 api-server` (clipped to 60 chars). `callback_data` is `r:<pendingId>:<short_tag>`
— well under Telegram's 64-byte limit.

On a tap (owner-checked like any update):
1. Malformed data, unknown/expired tag, or the session no longer waiting ⇒ toast **"That session isn't waiting anymore."**
2. Otherwise the pending text is **claimed atomically** (fetch-and-delete). This happens only *after*
   the session checks out — a stale tap doesn't consume the text — and being atomic, a double tap can
   route it only once (the second tap gets the toast above).
3. The reply is stored (same `local` rule), the toast says **"Sent to #a3f9"**, and the "Which session?"
   message is edited to **"↪️ Sent to #a3f9"** (which also removes the buttons).

## 6. Telegram message format

All outgoing messages use `parse_mode: "HTML"`, and **all** project/branch/message content is
HTML-escaped (`&`, `<`, `>`) because Claude's output is full of code and angle brackets.

```
📁 <b>api-server</b> · <code>feat/auth</code> · #a3f9
Done with the refresh-token logic. Tests pass. Should I also add rate limiting to /login?
```
(the `· <code>branch</code>` part is omitted when there is no branch), and for `kind: "notification"`:

```
⏸ <b>api-server</b> · #a3f9
Claude is waiting for a permission approval. This can't be approved from Telegram. Check the laptop.
```

**Length.** Telegram's limit is 4096. If the formatted text would exceed **4000** characters the body is
truncated and `… (truncated)` is appended. Truncation is done on the raw text one character at a time
against the *escaped* length, so it can never cut an entity such as `&amp;` in half. (The Mac hook
trims to ~3500 first, keeping the *end* of Claude's message.) A message with an empty body is sent as
`(no message)`.

## 7. End-to-end example

1. The hook `POST /notify` for session `a3f9c2e1-…` (project `api-server`). Server: new session, tag
   `a3f9`; sends the message; Telegram returns `message_id` 501; map `501 → a3f9c2e1-…`.
2. The hook starts polling `GET /reply/a3f9c2e1-…` every 5 s → `204`, `204`, … Each poll refreshes
   `last_polled_at`, so the session is *waiting*.
3. You swipe-reply to message 501 with "yes, add rate limiting". Telegram → `POST /telegram/webhook`.
   Owner ✓ → reply-to → `501` is in the map → session waiting ✓ → stored as a `message` reply →
   bot answers "↪️ Sent to #a3f9".
4. The next poll returns `200 {"kind":"message","text":"yes, add rate limiting"}`; the reply is
   deleted and the session stops counting as waiting.

If two sessions are waiting and you type without swiping, you get the "Which session?" buttons
instead (rule 8).

## 8. Security

- **Two independent secrets**, both constant-time and both fail-closed; the Mac and Telegram never share one.
- **Single authorised sender**: only `TELEGRAM_BRIDGE_CHAT_ID` can influence any session; strangers get no response at all.
- **No secrets in logs.** Logging carries short tags and ids only — never the token, either secret, or message bodies. Telegram failures log method + status + `description` (never the URL). The repo's `httpx` logger is also pinned to WARNING because its INFO lines contain the token-bearing URL.
- **Input bounds**: `notify` bodies over 64 KB are rejected (413); `session_id` ≤ 128 chars; project/branch clipped to 100; replies and pending text are TTL-expired.
- **Isolation**: reply retrieval filters on `session_id`; `callback_data` carries only a one-time pending id and a tag, and the target session is re-validated (exists *and* waiting) at tap time.
- **No rate limiting** on `/claude/*`: the repo has no rate-limit helper, so the shared secret is the only gate. Add one if this is ever exposed more widely.
- **No secrets in source, tests, fixtures or docs** — tests use dummy values only.

## 9. Behaviours worth knowing

- **Replies can be stranded.** A reply is only accepted while the session is waiting, but if the hook
  stops polling between your reply being stored and its next poll (you sat back down at the Mac, you
  hit Esc), the reply stays queued until that session next polls — or 24 h passes. The next time
  that session starts a wait it receives the stale reply immediately.
- **Webhook work is inline.** The handler does its Telegram calls (15 s timeout each) before returning
  200; there is no background queue. Fine for one user, and it keeps ordering simple.
- **Cold starts.** On Render's free tier the instance sleeps; the hook hits `/health` first and allows
  up to 90 s for it to wake. The webhook has the same cold-start delay, but Telegram retries
  deliveries that fail.
- **One reply per poll.** Queued replies are delivered oldest first, one per `GET /reply`.
- **TTL lag.** Expired documents can linger for about a minute.
- **Single owner, text only.** No multi-user routing, no attachments.

## 10. Deployment and setup

1. **Env vars** on Render (Environment): the four secrets/ids in §2, plus `BRIDGE_WAITING_WINDOW_SECONDS` (already in `render.yaml` as `30`).
2. **Deploy.** Verify: `curl https://<host>/claude/health` → `{"ok":true}`.
3. **Register the webhook** (token and secret from the environment; don't paste them into shared places):
   ```bash
   curl -s "https://api.telegram.org/bot$TELEGRAM_BRIDGE_BOT_TOKEN/setWebhook" \
     --data-urlencode "url=https://<host>/claude/telegram/webhook" \
     --data-urlencode "secret_token=$TELEGRAM_BRIDGE_WEBHOOK_SECRET" \
     --data-urlencode 'allowed_updates=["message","callback_query"]' \
     -d drop_pending_updates=true
   ```
4. **Verify**: `getWebhookInfo` shows the right `url` and no `last_error_message`.
5. **Find your chat id** (first time only): with *no webhook set*, message the bot, then
   `getUpdates` and read `result[].message.chat.id`. A `409 Conflict` means something else is
   long-polling that bot (e.g. the Telegram channel plugin when Claude Code runs with `--channels`).
6. **Rotating the bot token**: update `.env` and Render, then re-run `setWebhook` (the webhook belongs
   to the bot). Rotating either secret: update Render + the Mac config (`BRIDGE_SHARED_SECRET`) /
   re-run `setWebhook` (webhook secret).

### Manual test
```bash
curl -X POST https://<host>/claude/notify \
  -H "X-Bridge-Secret: $BRIDGE_SHARED_SECRET" -H "Content-Type: application/json" \
  -d '{"session_id":"test-1111-aaaa","project":"demo","branch":"main","kind":"stop","message":"Test: should I continue?"}'

# poll so the session counts as waiting, then swipe-reply in Telegram within 30 s
curl -i https://<host>/claude/reply/test-1111-aaaa -H "X-Bridge-Secret: $BRIDGE_SHARED_SECRET"
```

### Troubleshooting

| Symptom | Likely cause |
|---|---|
| `/notify` → 401 | `X-Bridge-Secret` wrong, or `BRIDGE_SHARED_SECRET` unset on Render |
| `/notify` → 502 | Telegram send failed: bad/unset bot token or chat id, or the owner never started the bot. Look for `[bridge] telegram sendMessage -> HTTP …` in the logs |
| Replies never arrive | `getWebhookInfo` (URL/`last_error_message`); webhook secret mismatch (401s); session not polling inside the window |
| "isn't waiting for a reply right now" | The hook isn't polling (turn still running, hook killed, mode off, or the 30 s window lapsed) |
| Webhook 401 from Telegram | `TELEGRAM_BRIDGE_WEBHOOK_SECRET` on Render ≠ the `secret_token` used in `setWebhook` |
| Tag looks odd (e.g. 6 chars) | A collision with another live session — expected |

## 11. The client (the Mac hook)

Short version of what the server expects (details in the hook's docstring and CLAUDE.md):

- Registered globally in `~/.claude/settings.json`: a `Stop` hook (`stop-async`, `"asyncRewake": true`),
  a `UserPromptSubmit` hook (`prompt`), and a `Notification` hook with matcher `permission_prompt`.
- On a turn end: `GET /health` (wake) → `POST /notify` → poll `GET /reply/{id}` every 5 s for up to 55 min.
  The turn ends immediately so the UI is free; a reply makes the hook exit 2 with the text on stderr,
  which Claude Code uses to wake the session.
- Config and the shared secret live in `~/.claude/telegram-bridge.env`. A `/tgbridge auto|away|off|status`
  command switches between messaging only when the Mac is idle, always, or never.

## 12. Tests

`.venv/bin/python -m pytest tests/test_claude_bridge.py` — in-memory Mongo (mongomock-motor) and a
recording Telegram fake, so no network, no real token and no real chat id. Covers: notify (session
created, Telegram called, map saved, escaping, truncation, tag collisions, 413/502, auth); reply
(204 when empty, oldest-first once, `last_polled_at`, stops-waiting-after-delivery); webhook auth and
owner filtering; every row of the routing table; `local`; `/status`; callbacks (routing, double tap,
stale session, garbage data, strangers); and **session isolation** (a reply for session A is never
returned to session B). The hook has its own `tests/test_claude_bridge_hook.py`.

## 13. Differences from the original design brief

For anyone comparing with the spec this was built from (since deleted):

| Spec | As built | Why |
|---|---|---|
| Webhook at `/telegram/webhook` | `/claude/telegram/webhook` | the digest bot already owns that path |
| Env `TELEGRAM_WEBHOOK_SECRET` | `TELEGRAM_BRIDGE_WEBHOOK_SECRET` | same name already used by the digest |
| Cleanup via sweep/scheduler | Mongo TTL indexes | survives restarts, no cron |
| "Waiting" purely from `last_polled_at` | …plus `last_polled_at` is cleared when a reply is delivered | otherwise a session looks waiting for up to 30 s after its hook stopped polling |
| Sender check on chat id | chat id **and** sender id | a group can't be used to inject |
| — | `/start` and `/help`, and 413/422 responses | so those inputs aren't forwarded to Claude / get a clear status |
| Rate limit "if a helper exists" | none | no helper in the repo |
