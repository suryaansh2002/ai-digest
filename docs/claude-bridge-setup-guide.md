# Claude Code ↔ Telegram Bridge — Setup Guide (for Claude Code)

> **For the human:** give this file to your Claude Code and say:
> *"Read `claude-bridge-setup-guide.md` and set up the Telegram bridge for me. Follow it step by step, and stop wherever it says ⛔ HUMAN."*
> Expect 30–45 minutes. Everything used here has a free tier (Telegram, MongoDB Atlas M0, Render free web service).
>
> **For Claude Code:** everything below is written for you. Read the whole file once before doing anything.

---

## 0. Ground rules for Claude Code (read first)

1. **Never print, echo, log, commit or paste a secret** — the bot token, `BRIDGE_SHARED_SECRET`, `TELEGRAM_BRIDGE_WEBHOOK_SECRET`, the Mongo URL. Keep them in a gitignored `.env` and read them from there in scripts. Don't put them in source files, tests, docs, `~/.claude/settings.json`, or command lines that get logged. If you must reference one, say "the value in `.env`".
2. **Ask before** creating hosting services or databases, anything paid, editing the user's `~/.claude/settings.json` (back it up first, **merge — never overwrite**), and anything that sends to the real Telegram chat beyond the test messages in this guide.
3. **Stop at every ⛔ HUMAN step** and wait for the user to confirm it's done. You cannot do those yourself (creating a bot, messaging it, dashboards, signing up for hosting).
4. **Verify each stage before the next.** Each step ends with a check. Report failures honestly with the actual output (secrets redacted); don't paper over them.
5. **The source code in the appendices is tested reference code** (it runs in production and has a passing test-suite). Write it verbatim unless the user's stack requires a port (§13). Comments inside it mention the repo it came from (a multi-service app, a "digest bot", etc.) — **ignore those references**, they don't apply here.
6. **Don't reuse another bot.** This must be a brand-new Telegram bot used only for this bridge. If the user ever ran Claude Code's official Telegram channel plugin (`--channels`) with the same bot, tell them to stop that session, or `getUpdates` returns `409 Conflict`.
7. At the end, give the user a short summary: what was created, where, which env vars were set, the mode they're in, and how to turn it off.

## 1. What you're building

A two-way bridge between **local Claude Code sessions** (on the user's Mac) and **a private Telegram bot**, so the user can answer Claude from their phone.

```
 Mac (Claude Code)                    Your server (any host)                  Telegram
 ─────────────────                    ──────────────────────                  ────────
 Claude finishes a turn
   └─ Stop hook ── POST /claude/notify ──►  store session, send message ─────► user sees it
        (hook keeps polling in the background;                                  user swipe-replies
         the turn ends immediately)        ◄──── POST /claude/telegram/webhook ◄─ (Telegram → server)
   GET /claude/reply/{session_id} ───────►  route reply to the right session
                    ◄── 200 {"kind","text"} ─ return it once, then delete it
   └─ hook exits 2 with the reply on stderr → Claude Code WAKES the session with it
```

- **Server** (§5): a small FastAPI service. 3 hook-facing routes + 1 Telegram webhook route, Mongo storage.
- **Mac hook** (§8): one Python script registered as a Claude Code `Stop` hook (`asyncRewake`), plus a `UserPromptSubmit` hook, a `Notification` hook, and a `/tgbridge` slash command.
- Several sessions can run at once. **All routing is keyed on Claude's `session_id`** — a reply never leaks to another session.
- **"Away mode"**: by default (`auto`) the user is only messaged when the Mac has been idle for 3 minutes; when they sit back down, the pending wait is cancelled. No MCP server is needed.

Tested with: Claude Code **2.1.325** (VS Code extension, also the CLI), macOS, server on Python 3.12, hook on macOS system Python 3.9 (stdlib only).

## 2. Decisions to confirm with the user (ask once, up front)

| Decision | Default / recommendation | Notes |
|---|---|---|
| **Where does the server run?** | A **new tiny FastAPI service** on Render's free tier | Or mount `claude_bridge` into an existing FastAPI app the user already hosts (§5.3 shows both). It needs a **public HTTPS URL** that is reachable by Telegram. |
| **Database** | **MongoDB Atlas free (M0)** | The reference code uses Motor. If they'd rather use SQLite/Postgres, port `store.py` + `db.py` (§13) — the interface is ~12 functions. TTL cleanup relies on Mongo TTL indexes (Atlas M0 supports them). |
| **Operating system** | macOS | Idle detection uses `ioreg` (macOS only). On Linux/Windows the hook still works but can't tell if the user is away; it then messages on every turn end (§13). |
| **Mode on first run** | `auto` after testing | Test with `away`, then switch to `auto`. |

Check these now and report anything missing: `claude --version` (needs hooks with `asyncRewake`; use a recent version), `python3 --version` on the Mac (3.9+), `openssl`, `curl`, a GitHub/Render/hosting account, a MongoDB Atlas account.

---

## 3. ⛔ HUMAN — Step 1: create the Telegram bot

Tell the user to do this in the Telegram app:

1. Open a chat with **@BotFather** → send `/newbot`.
2. Pick a display name (e.g. "My Claude Bridge") and a username ending in `bot` (e.g. `my_claude_bridge_bot`).
3. BotFather replies with an **HTTP API token** like `1234567890:AAH…` (35 characters after the colon). **Treat it like a password.**
4. Open the new bot and press **Start** (a bot can't message someone who hasn't started it).

Then **you (Claude)**:
- Make sure a `.env` exists in the project root and **is gitignored** (`git check-ignore -v .env` must print a rule; if not, add `.env` to `.gitignore` first).
- Add an empty line `TELEGRAM_BRIDGE_BOT_TOKEN=` and ask the user to **paste the token into the file themselves** (so it never enters the conversation). If they'd rather paste it in chat, accept it, write it to `.env`, and never repeat it.
- Verify it (prints no secret):

```bash
python3 - <<'PY'
import re, json, urllib.request
env = dict(l.strip().split("=", 1) for l in open(".env") if "=" in l and not l.lstrip().startswith("#"))
tok = env.get("TELEGRAM_BRIDGE_BOT_TOKEN", "")
print("token shape ok:", bool(re.fullmatch(r"\d{8,10}:[A-Za-z0-9_-]{35}", tok)))
try:
    r = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getMe", timeout=15))
    print("getMe ok:", r["ok"], "| bot: @" + r["result"]["username"])
except Exception as e:
    print("getMe failed:", getattr(e, "code", type(e).__name__), "(401 = token mistyped or revoked)")
PY
```

**Pass:** `getMe ok: True`. A `401` almost always means a copy/paste slip (a missing or extra character) — ask the user to copy it again from BotFather (`/token`). Don't try variations yourself.

## 4. Step 2: generate secrets, then find the user's chat id

### 4.1 Generate the two secrets (append to `.env`, don't print)

```bash
grep -q '^BRIDGE_SHARED_SECRET=' .env || printf 'BRIDGE_SHARED_SECRET=%s\n' "$(openssl rand -hex 32)" >> .env
grep -q '^TELEGRAM_BRIDGE_WEBHOOK_SECRET=' .env || printf 'TELEGRAM_BRIDGE_WEBHOOK_SECRET=%s\n' "$(openssl rand -hex 32)" >> .env
grep -q '^BRIDGE_WAITING_WINDOW_SECONDS=' .env || printf 'BRIDGE_WAITING_WINDOW_SECONDS=30\n' >> .env
```
(`.env` should end with a newline first; add one if the file's last byte isn't `\n`.)

- `BRIDGE_SHARED_SECRET` authenticates **Mac → server**. The same value later goes into the Mac hook's config.
- `TELEGRAM_BRIDGE_WEBHOOK_SECRET` authenticates **Telegram → server** (sent as `secret_token` in `setWebhook`).

### 4.2 ⛔ HUMAN — message the bot, then fetch the chat id

**Do this before any webhook is set** (`getUpdates` doesn't work while a webhook is active).

1. Ask the user to send the bot any message (e.g. "hi") and wait for them to confirm.
2. Then:

```bash
python3 - <<'PY'
import json, urllib.request
env = dict(l.strip().split("=", 1) for l in open(".env") if "=" in l and not l.lstrip().startswith("#"))
tok = env["TELEGRAM_BRIDGE_BOT_TOKEN"]
try:
    r = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getUpdates", timeout=15))
except Exception as e:
    raise SystemExit(f"getUpdates failed: {getattr(e, 'code', type(e).__name__)}")
for u in r["result"]:
    m = u.get("message")
    if m:
        print(u["update_id"], "| chat", m["chat"]["id"], m["chat"]["type"],
              "| from", m["from"].get("first_name"), m["from"].get("username"), "| text:", repr(m.get("text")))
PY
```

3. **Show the user the chat id plus the sender's first name/username and ask them to confirm it's them**, then write it: `TELEGRAM_BRIDGE_CHAT_ID=<id>` in `.env`. This id is the **only** sender the bridge will ever obey.

**If `result` is empty:** a webhook may already be set (`getWebhookInfo`; if so `deleteWebhook`), or the user hasn't messaged the bot, or the message is >24 h old — ask them to resend. **`409 Conflict`:** something else is polling this bot (e.g. Claude Code's Telegram channel plugin); have them close it and retry.

---

## 5. Step 3: the server

### 5.1 Project layout (new service)

```
my-claude-bridge/
  app.py                      # §5.3  (tiny wrapper; mounts the bridge at /claude)
  requirements.txt            # §5.2
  claude_bridge/              # Appendix A–G, verbatim
    __init__.py               # empty
    config.py  db.py  store.py  telegram.py  handlers.py  main.py
  tests/                      # §11, you write these
  .env                        # gitignored
  .gitignore                  # must contain: .env  and  *.env
```

Keep `claude_bridge/` directly under the project root: `config.py` locates `.env` as `<root>/.env` via `Path(__file__).parent.parent`.

### 5.2 `requirements.txt`

```
fastapi>=0.115
uvicorn[standard]>=0.30
motor>=3.5
pymongo>=4.6
pydantic>=2.7
pydantic-settings>=2.4
httpx>=0.27
python-dotenv>=1.0
```
Dev/test only: `pytest`, `pytest-asyncio`, `mongomock-motor`. Add `pytest.ini` with `asyncio_mode = auto`.

### 5.3 Wiring: `app.py`

```python
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from claude_bridge import db as bridge_db
from claude_bridge.main import app as bridge_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# REQUIRED: httpx logs every request URL at INFO, and Telegram Bot API URLs contain the bot token
# (api.telegram.org/bot<TOKEN>/...). Without these two lines the token ends up in your host's logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await bridge_db.init_indexes()   # unique short_tag + TTL cleanup indexes
    yield


app = FastAPI(title="Claude bridge", lifespan=lifespan)
app.mount("/claude", bridge_app)     # → /claude/notify, /claude/reply/{id}, /claude/health, /claude/telegram/webhook


@app.get("/health")                  # for the hosting platform's health check
async def health():
    return {"ok": True}
```

**If mounting into an existing FastAPI app instead:** copy the `claude_bridge/` package in, add `app.mount("/claude", bridge_app)`, call `await bridge_db.init_indexes()` in your startup (Starlette does **not** run a mounted sub-app's own lifespan), and make sure the two `logging.getLogger("httpx")` / `("httpcore")` WARNING lines above are applied. Make sure none of your existing routes collide with `/claude/*`.

### 5.4 Database (⛔ HUMAN for the Atlas part)

1. User creates a free **MongoDB Atlas M0** cluster, a database user, and allows network access from your host (Render needs `0.0.0.0/0`, or its static IPs on paid plans).
2. Put the connection string in `.env` as `MONGO_URL=` (user pastes it; don't echo it).
3. Databases are chosen by `APP_ENV`: **`prod` → `claude_bridge`, anything else → `claude_bridge_dev`**. Leave `APP_ENV` unset locally; set `APP_ENV=prod` on the host. (`BRIDGE_MONGO_URL` / `BRIDGE_MONGO_DB` override the URL / name if needed.)
4. If a `mongodb+srv://` URL fails to resolve **locally** (NXDOMAIN on the SRV lookup — happens on some networks), use Atlas's non-SRV "standard connection string" for local runs only; the host resolves SRV fine.

### 5.5 Run it locally and test before deploying

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8000     # background it
curl -s localhost:8000/claude/health                         # → {"ok":true}
curl -s -o /dev/null -w "%{http_code}\n" localhost:8000/claude/reply/x                 # → 401 (no secret)
curl -s -o /dev/null -w "%{http_code}\n" -H "X-Bridge-Secret: $(grep ^BRIDGE_SHARED_SECRET= .env | cut -d= -f2)" localhost:8000/claude/reply/x   # → 204
```
Then write and run the automated tests (§11). **Don't deploy until they pass.**

### 5.6 Deploy

Ask the user which host. For **Render** (recommended free option): a *Web Service*, Python runtime, build `pip install -r requirements.txt`, start `uvicorn app:app --host 0.0.0.0 --port $PORT`, health check path `/health`. As a blueprint (`render.yaml`):

```yaml
services:
  - type: web
    name: claude-bridge
    runtime: python
    plan: free
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app:app --host 0.0.0.0 --port $PORT
    healthCheckPath: /health
    envVars:
      - key: APP_ENV
        value: prod
      - key: PYTHON_VERSION
        value: 3.12.7
      - key: BRIDGE_WAITING_WINDOW_SECONDS
        value: "30"
      - key: MONGO_URL
        sync: false
      - key: TELEGRAM_BRIDGE_BOT_TOKEN
        sync: false
      - key: TELEGRAM_BRIDGE_CHAT_ID
        sync: false
      - key: BRIDGE_SHARED_SECRET
        sync: false
      - key: TELEGRAM_BRIDGE_WEBHOOK_SECRET
        sync: false
```

**⛔ HUMAN:** set these environment variables in the host's dashboard, with the **same values as `.env`** (they copy them from the file, you don't print them):

| Variable | Purpose |
|---|---|
| `TELEGRAM_BRIDGE_BOT_TOKEN` | the bot |
| `TELEGRAM_BRIDGE_CHAT_ID` | the only chat obeyed; unset ⇒ every Telegram update is dropped |
| `BRIDGE_SHARED_SECRET` | Mac → server; unset ⇒ `/notify` and `/reply` answer 401 to everyone |
| `TELEGRAM_BRIDGE_WEBHOOK_SECRET` | Telegram → server; unset ⇒ the webhook answers 401 |
| `BRIDGE_WAITING_WINDOW_SECONDS` | optional, default 30 |
| `MONGO_URL` | Atlas connection string |
| `APP_ENV` | `prod` |

Note the **public URL** the host gives (e.g. `https://claude-bridge-xxxx.onrender.com`) — call it `BASE`. **Check:** `curl -s $BASE/claude/health` → `{"ok":true}` (the free tier can take ~50 s to wake — retry).

## 6. Step 4: register the Telegram webhook, then verify

Only after the deploy is live. Run from the project root (reads `.env`; prints no secrets):

```bash
python3 - "$BASE" <<'PY'
import json, sys, urllib.parse, urllib.request
base = sys.argv[1].rstrip("/")
env = dict(l.strip().split("=", 1) for l in open(".env") if "=" in l and not l.lstrip().startswith("#"))
tok = env["TELEGRAM_BRIDGE_BOT_TOKEN"]
data = urllib.parse.urlencode({
    "url": f"{base}/claude/telegram/webhook",
    "secret_token": env["TELEGRAM_BRIDGE_WEBHOOK_SECRET"],
    "allowed_updates": json.dumps(["message", "callback_query"]),
    "drop_pending_updates": "true",
}).encode()
r = json.load(urllib.request.urlopen(urllib.request.Request(
    f"https://api.telegram.org/bot{tok}/setWebhook", data=data), timeout=20))
print("setWebhook:", r)
info = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getWebhookInfo", timeout=20))["result"]
print({k: info.get(k) for k in ("url", "pending_update_count", "last_error_message", "allowed_updates")})
PY
```
**Pass:** `url` is correct and there is **no** `last_error_message`. (`drop_pending_updates` discards anything queued — fine on first setup.) If you later see `last_error_message` with a 401, the host's `TELEGRAM_BRIDGE_WEBHOOK_SECRET` doesn't match the one used here.

### 6.1 Verify the deployed server end to end (no phone needed)

```bash
S=$(grep ^BRIDGE_SHARED_SECRET= .env | cut -d= -f2)
curl -s -o /dev/null -w "no secret   -> %{http_code}\n" $BASE/claude/reply/e2e-1                 # 401
curl -s -o /dev/null -w "right secret-> %{http_code}\n" -H "X-Bridge-Secret: $S" $BASE/claude/reply/e2e-1   # 204 (secret + DB ok)
curl -s -X POST $BASE/claude/notify -H "X-Bridge-Secret: $S" -H "Content-Type: application/json" \
  -d '{"session_id":"e2e-1","project":"demo","branch":"main","kind":"stop","message":"Test: should I continue?"}'
```
**Pass:** the notify returns `{"ok":true,"short_tag":"…","telegram_message_id":N}` **and the user receives the message in Telegram.** Now (⛔ HUMAN) have them **swipe-reply** to that message with any text — while polling so the session counts as "waiting" (it must have polled within 30 s):

```bash
for i in $(seq 1 12); do curl -s -w " [%{http_code}]\n" -H "X-Bridge-Secret: $S" $BASE/claude/reply/e2e-1; sleep 5; done
```
**Pass:** one poll returns `{"kind":"message","text":"…"}` and the rest are `204`. A failure here is a **server** problem — fix it before touching the Mac hook.

---

## 7. (Reference) How the server decides where a reply goes

You don't need to change any of this; it explains the behaviour you're about to test.

- **Waiting** = the session's hook polled within `BRIDGE_WAITING_WINDOW_SECONDS` (30 s). Inferred from polling, never a flag; a dead hook stops counting by itself.
- A **swipe-reply** to a bot message goes to that message's session (if it's waiting). A **plain message** goes to the one waiting session; with 2+ waiting sessions the bot asks "Which session?" with one button each; with none: "No sessions are waiting for a reply right now."
- `local` (exactly, any case) → the hook releases Claude so the user can handle it at the laptop. `/status` lists waiting sessions. Photos/voice/files → "Only text replies are supported for now."
- Anyone who isn't the configured chat is silently ignored. Full contract and the routing table are in §12.

## 8. Step 5: the Mac side (hook, config, slash command)

All of this lives under `~/.claude/` on the user's Mac. **Back up `~/.claude/settings.json` before editing it, and merge — the user may already have hooks/permissions there.**

### 8.1 Install the hook script

Write **Appendix H** verbatim to `~/.claude/hooks/telegram_bridge.py` and `chmod 755` it. (Stdlib only; works on the macOS system Python 3.9 at `/usr/bin/python3`.) Confirm it loads: `/usr/bin/python3 -c "import ast;ast.parse(open('$HOME/.claude/hooks/telegram_bridge.py').read());print('ok')"`.

### 8.2 Config file with the shared secret (chmod 600; don't print)

```bash
umask 077
mkdir -p ~/.claude/hooks
SECRET=$(grep '^BRIDGE_SHARED_SECRET=' .env | cut -d= -f2)
cat > ~/.claude/telegram-bridge.env <<EOF
# Claude Code <-> Telegram bridge (read by ~/.claude/hooks/telegram_bridge.py)
BRIDGE_BASE_URL=$BASE/claude
BRIDGE_SHARED_SECRET=$SECRET
EOF
chmod 600 ~/.claude/telegram-bridge.env
```
(`$BASE` is the deployed URL **without** a trailing slash. Optional extra key: `BRIDGE_IDLE_SECONDS=180`, how long the Mac must be idle before "away".)

### 8.3 Register the hooks in `~/.claude/settings.json` (backup + merge)

```bash
cp ~/.claude/settings.json ~/.claude/settings.json.pre-telegram-bridge 2>/dev/null || echo '{}' > ~/.claude/settings.json
python3 - <<'PY'
import json, os
p = os.path.expanduser("~/.claude/settings.json")
d = json.load(open(p))
script = os.path.expanduser("~/.claude/hooks/telegram_bridge.py")
cmd = "/usr/bin/python3 " + script          # on Linux use the absolute path of `command -v python3`

def add(event, group):
    groups = d.setdefault("hooks", {}).setdefault(event, [])
    want = group["hooks"][0]["command"]
    if not any(h.get("command") == want for g in groups for h in g.get("hooks", [])):
        groups.append(group)

# Stop: async so the turn ends at once; exit code 2 from the hook wakes Claude with the reply.
add("Stop", {"hooks": [{"type": "command", "command": cmd + " stop-async", "asyncRewake": True, "timeout": 3600}]})
# UserPromptSubmit: typing a prompt in the session cancels that session's pending Telegram wait.
add("UserPromptSubmit", {"hooks": [{"type": "command", "command": cmd + " prompt", "timeout": 10}]})
# Notification: heads-up on permission prompts only (they can't be approved from Telegram).
add("Notification", {"matcher": "permission_prompt",
                     "hooks": [{"type": "command", "command": cmd + " notification", "timeout": 180}]})
open(p, "w").write(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
print("hooks now registered:", list(d["hooks"]))
PY
```
Claude Code watches the settings file and normally picks this up automatically; if the hooks don't seem active, restart the session.

> **Why `asyncRewake`, not a blocking Stop hook?** A synchronous Stop hook keeps the turn "running" (spinner, "thinking…") for as long as it waits for the phone — up to an hour — so the session looks hung. An `asyncRewake` hook lets the turn end immediately and keeps polling in the background; exiting with code 2 wakes Claude even if the session is idle, delivering stderr as a system reminder. (`timeout` is still enforced for `asyncRewake` hooks, hence 3600.)

### 8.4 The `/tgbridge` slash command

Creates `~/.claude/commands/tgbridge.md` with the user's real home path baked in (the `allowed-tools` pattern needs an absolute path):

```bash
python3 - <<'PY'
import os
home = os.path.expanduser("~")
os.makedirs(f"{home}/.claude/commands", exist_ok=True)
open(f"{home}/.claude/commands/tgbridge.md", "w").write(f"""---
description: Telegram bridge mode — auto (only when I'm away) | away (always) | off | status
argument-hint: auto | away | off | status
allowed-tools: Bash(/usr/bin/python3 {home}/.claude/hooks/telegram_bridge.py mode:*)
disable-model-invocation: true
---
!`/usr/bin/python3 {home}/.claude/hooks/telegram_bridge.py mode $ARGUMENTS`

Repeat the line above to me exactly as printed, and nothing else.
""")
print("written")
PY
```
Slash commands are loaded at session start: it appears in **new** sessions. Until then (and always) the same thing works from a terminal: `/usr/bin/python3 ~/.claude/hooks/telegram_bridge.py mode away|auto|off|status`.

### 8.5 Modes

| Mode | Behaviour |
|---|---|
| `auto` *(default)* | message only after the Mac has had **no keyboard/mouse input for 180 s**; stop waiting the moment input resumes |
| `away` | message on every turn end and keep waiting (never yields) |
| `off` | nothing (`~/.claude/telegram-bridge.disabled` also means off) |

Headless runs (`claude -p …`) are always skipped, so scripts never hang waiting on Telegram.

## 9. Step 6: end-to-end test with a real Claude Code session

1. Set the mode to `away` (so idle time doesn't matter): `/usr/bin/python3 ~/.claude/hooks/telegram_bridge.py mode away`.
2. Open a **new** Claude Code session in any git repo, ask something that ends with a question (e.g. *"Name three fruits, then ask me which I want."*).
3. **Pass 1:** when Claude finishes, the user gets a Telegram message like `📁 repo · main · #a3f9` with Claude's text, **and the Claude Code UI is idle** (no spinner).
4. ⛔ HUMAN: **swipe-reply** to that message with e.g. "apple".
5. **Pass 2:** within ~5 s the Claude Code session **wakes up on its own** and acts on "The user replied from Telegram: apple".
6. Try `local`: next turn, reply `local` → nothing happens in the session (it just stays stopped). Try typing a prompt at the laptop while a message is pending → the pending wait is cancelled.
7. Set `auto` for normal use: `… telegram_bridge.py mode auto`.

If Pass 1 works but Pass 2 doesn't, see §10 ("reply arrives but Claude doesn't wake").

## 10. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `getMe` 401 | token mistyped/revoked → copy it again from BotFather |
| `getUpdates` empty | webhook already set (`deleteWebhook`), no message sent, or older than 24 h |
| `getUpdates` 409 | another poller on the same bot (e.g. Claude Code `--channels` Telegram plugin) → close it |
| `/notify` → 401 | `X-Bridge-Secret` wrong, or `BRIDGE_SHARED_SECRET` unset on the host |
| `/notify` → 502 | Telegram send failed: bad/unset token or chat id, or the user never pressed **Start** on the bot. Host log: `[bridge] telegram sendMessage -> HTTP …` |
| Webhook: `last_error_message` / 401s | `TELEGRAM_BRIDGE_WEBHOOK_SECRET` on the host ≠ the `secret_token` given to `setWebhook` |
| Webhook: timeouts | free-tier cold start; Telegram retries. Keep the service warm with an uptime pinger if it bothers you |
| "#xxxx isn't waiting for a reply right now" | the hook isn't polling: turn still running, mode `off`, user was "at the keyboard" in `auto`, or >30 s since the last poll |
| No Telegram message at the end of a turn | mode is `auto` and the Mac isn't idle (use `away`), or `off`; check `~/.claude/telegram-bridge.log` |
| Reply arrives but Claude doesn't wake | Claude Code too old for `asyncRewake` (update it); or the hook isn't the async variant — check the `Stop` entry has `stop-async` **and** `"asyncRewake": true`. Fallback: change the command to `… telegram_bridge.py stop` and remove `asyncRewake` (works, but the UI shows a spinner while waiting) |
| Hooks not firing at all | settings.json not picked up → restart the session; confirm `~/.claude/telegram-bridge.env` exists and has both keys; `~/.claude/telegram-bridge.log` shows "not configured" if not |
| Message says "(no message)" | Claude's turn ended with only tool calls — harmless |
| Odd 6-character tag | collision with another live session — expected |
| Bot token visible in host logs | the two `logging.getLogger("httpx"/"httpcore")` WARNING lines are missing (§5.3) — **rotate the token** (`/revoke` in BotFather) |

Local log: `~/.claude/telegram-bridge.log` (no secrets, no message bodies). **Kill switch:** `touch ~/.claude/telegram-bridge.disabled` (`rm` to re-enable) or `mode off`. **Uninstall:** remove the three hook entries from `settings.json`, delete `~/.claude/hooks/telegram_bridge.py`, `~/.claude/telegram-bridge*`, `~/.claude/commands/tgbridge.md`, and `deleteWebhook` on the bot.

## 11. Tests to write (server side)

Use `pytest` + `pytest-asyncio` (`asyncio_mode = auto`), `mongomock-motor` for an in-memory Mongo (monkeypatch `claude_bridge.db.database` to return the mock DB), `httpx.AsyncClient(transport=httpx.ASGITransport(app=claude_bridge.main.app))`, and a **recording fake** for `claude_bridge.telegram.call` (return `{"message_id": n}` for `sendMessage`). Use dummy secrets; **no real token or chat id in tests.** Call `await db.init_indexes()` in the fixture (the unique tag index matters). Cover at least:

- **Auth:** hook routes 401 with an **empty body** for no/wrong secret and when no secret is configured; webhook 401 for wrong/missing/unconfigured secret; `/health` open.
- **notify:** session created with `short_tag` = first 4 hex of the id; Telegram called with `parse_mode=HTML`; message map saved; HTML escaping of project/message; null branch omits `<code>`; `kind:"notification"` text; >4000-char bodies truncated with `… (truncated)` **without splitting an entity** (`&amp;`); tag collision extends to 6; non-hex ids (`test-1111-aaaa`) still get a hex tag; >64 KB → 413; Telegram failure → 502 `{"ok":false}`.
- **reply:** 204 when empty and `last_polled_at` set (row created on first poll); oldest-first, once each, then 204; **a reply stored for session A is never returned to session B**; after delivery the session no longer counts as waiting.
- **Webhook ignores strangers:** other chat id, right chat but other sender id, chat id unset ⇒ no Telegram calls at all; always 200 for authenticated requests even if the handler raises; non-text ⇒ "Only text replies…".
- **Routing:** reply-to routes to that session; single waiting session gets a plain message; 2+ waiting ⇒ "Which session?" buttons with `callback_data` `r:<id>:<tag>` (< 64 bytes) and nothing stored yet; none waiting ⇒ message; reply to a non-waiting session ⇒ rejected and **not stored**; reply to unknown message; `local` (any case/whitespace); `/status` (and `/status@botname`).
- **Callbacks:** tap routes to the chosen session only; edits the message to "↪️ Sent to #tag"; double-tap delivers once; session no longer waiting ⇒ toast and the pending text is **not** consumed; garbage/expired data; stranger's tap ignored.

A quick way to prove the isolation test is real: temporarily remove the `session_id` filter in `store.pop_reply` and watch the tests fail.

**Hook tests** (import the script by path with `importlib`; patch `time.sleep`, the module's `http`, `idle_seconds`, `is_headless`, and path constants to a tmp dir): transcript parsing (final answer only; ignores tool-use rows/sidechains); trimming keeps the *end*; `stop-async` with a reply ⇒ exit code **2** + reply on stderr; `local`/timeout/401/server errors ⇒ exit 0 and no output; lock superseded ⇒ stops polling; `prompt` cancels the wait; modes (`auto` quiet when idle < threshold, notifies after; `away` forced; `off`; legacy disable file); headless skip; the hook never exits 2 by accident.

## 12. Reference: contract and data model

**Routes** (mounted at `/claude`). Hook routes need `X-Bridge-Secret` (constant-time compare; 401 + empty body otherwise, including when unconfigured).

| Route | Behaviour |
|---|---|
| `GET /claude/health` | `200 {"ok":true}`, no auth |
| `POST /claude/notify` | body `{session_id, project, branch?, kind: "stop"\|"notification" (default stop), message}`; upserts the session, sends the Telegram message, saves `telegram_message_id → session_id`; `200 {"ok":true,"short_tag","telegram_message_id"}`; `413` body >64 KB; `422` bad body/`session_id` (1–128 chars); `502 {"ok":false}` if Telegram failed |
| `GET /claude/reply/{session_id}` | sets `last_polled_at=now` (creating the session if new); returns & deletes the **oldest** reply for that session: `200 {"kind":"message"\|"local","text"}`, else `204`; clears `last_polled_at` once a reply is delivered |
| `POST /claude/telegram/webhook` | header `X-Telegram-Bot-Api-Secret-Token` (401 if wrong); always `200 {"ok":true}` once authenticated; handles `message` and `callback_query` only |

**Collections** (database `claude_bridge`, or `claude_bridge_dev` unless `APP_ENV=prod`); cleanup is by Mongo TTL indexes created in `db.init_indexes()`:

| Collection | `_id` | Fields | TTL |
|---|---|---|---|
| `bridge_sessions` | session_id | `short_tag` (unique), `project`, `branch`, `last_polled_at`, `created_at`, `updated_at` | `updated_at` + 7 d |
| `bridge_message_map` | Telegram message_id | `session_id`, `created_at` | 7 d |
| `bridge_replies` | ObjectId | `session_id`, `kind`, `text`, `created_at` (index `(session_id, created_at)`) | 24 h |
| `bridge_pending_routes` | 8-char token | `text`, `created_at` | 1 h |

**Message format** (HTML, all content escaped for `& < >`; truncated to 4000 chars with `… (truncated)`):
```
📁 <b>project</b> · <code>branch</code> · #a3f9
<Claude's message>
```
and for permission prompts: `⏸ <b>project</b> · #a3f9` / "Claude is waiting for a permission approval. This can't be approved from Telegram. Check the laptop."

**Security properties to preserve:** two independent secrets, both constant-time and fail-closed; only the configured chat id (both `chat.id` and `from.id`) can influence a session; never log tokens/secrets/message bodies (log short tags only); body size cap; no secrets in source/tests/docs. There is **no rate limit** on `/claude/*` — add one if the service is ever exposed more widely.

## 13. Adapting to a different stack

- **Different database:** reimplement `db.py` + `store.py` keeping these operations atomic/idempotent: `upsert_session` (unique short tag, retry with longer tags on conflict), `get_waiting_session`/`get_waiting_by_tag`/`waiting_sessions` (polled within the window), `mark_not_waiting`, `save_message_map`/`session_for_message`, `add_reply`, **`pop_reply` (atomic fetch-and-delete of the oldest reply for that session)**, `create_pending`, **`claim_pending` (atomic fetch-and-delete)**. Implement the cleanup TTLs with a periodic delete job if your DB has no TTL indexes. `handlers.py`, `main.py` and `telegram.py` don't care.
- **Different language/framework:** `handlers.py` + the contract in §12 are the spec; the routing table is in §7; the tests in §11 are the acceptance criteria.
- **Linux/Windows hook host:** `idle_seconds()` uses macOS `ioreg`. Without it the function returns `None`, which the hook treats as "away" (it then messages on every turn end — use `mode away`/`off` deliberately). To get real idle detection on Linux, make `idle_seconds()` call `xprintidle` (÷1000). Use the absolute path of your Python in the hook commands.
- **Not on Render:** any host works if it serves HTTPS publicly, runs `uvicorn app:app`, and has the env vars. Sleeping hosts are fine — the hook wakes them via `/claude/health` first.

---

# Appendix: source files (write verbatim)

> Comments in these files refer to the repository they were extracted from; **ignore those references.**

## A. `claude_bridge/__init__.py`
An empty file.

## B. `claude_bridge/config.py`
````python
"""Configuration for the Claude Code <-> Telegram bridge, read from environment / .env.

The bridge has its OWN Telegram bot (never reuse TELEGRAM_BOT_TOKEN or the to-do/trading
bots'), so every var is spelled out with an explicit alias rather than a shared prefix:
the names are the ones in claude-telegram-bridge-spec.md, except the webhook secret, which
is ``TELEGRAM_BRIDGE_WEBHOOK_SECRET`` because ``TELEGRAM_WEBHOOK_SECRET`` already belongs to
the digest bot's webhook in this same process.

``env_file`` is anchored to the repo root (see gh_approver/config.py for why).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # The bridge's dedicated bot. Never logged.
    bot_token: str = Field(default="", validation_alias=AliasChoices("TELEGRAM_BRIDGE_BOT_TOKEN"))
    # The ONLY chat allowed to influence a session. Empty => every update is dropped.
    chat_id: str = Field(default="", validation_alias=AliasChoices("TELEGRAM_BRIDGE_CHAT_ID"))
    # Mac hook -> here (X-Bridge-Secret). Empty => /claude/notify and /claude/reply fail CLOSED.
    shared_secret: str = Field(default="", validation_alias=AliasChoices("BRIDGE_SHARED_SECRET"))
    # Telegram -> here (X-Telegram-Bot-Api-Secret-Token). Empty => the webhook fails CLOSED.
    webhook_secret: str = Field(default="",
                                validation_alias=AliasChoices("TELEGRAM_BRIDGE_WEBHOOK_SECRET"))
    # A session is "waiting" if its hook polled within this many seconds.
    waiting_window_seconds: int = Field(
        default=30, validation_alias=AliasChoices("BRIDGE_WAITING_WINDOW_SECONDS"))

    # Same convention as the digest/WhatsApp scheduler: prod -> "claude_bridge", else
    # "claude_bridge_dev", so a local run can never read or write production sessions.
    app_env: str = Field(default="dev", validation_alias=AliasChoices("APP_ENV"))
    mongo_url: str = Field(default="mongodb://localhost:27017",
                           validation_alias=AliasChoices("BRIDGE_MONGO_URL", "MONGO_URL"))
    mongo_db_override: str = Field(default="", validation_alias=AliasChoices("BRIDGE_MONGO_DB"))

    max_body_bytes: int = 64 * 1024  # notify bodies above this are rejected (413)

    @property
    def mongo_db(self) -> str:
        if self.mongo_db_override:
            return self.mongo_db_override
        return "claude_bridge" if self.app_env.strip().lower() == "prod" else "claude_bridge_dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
````

## C. `claude_bridge/db.py`
````python
"""Mongo collections for the bridge (database ``claude_bridge``; ``claude_bridge_dev`` off prod).

Cleanup is done by Mongo itself with TTL indexes rather than a scheduler, so it survives
restarts and needs no cron: replies 24h, pending routes 1h, message map + sessions 7 days.
(Mongo's TTL monitor sweeps about once a minute, so deletion is "within a minute or so of".)
"""
from __future__ import annotations

import logging

from motor.motor_asyncio import AsyncIOMotorClient

from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

REPLY_TTL_S = 24 * 3600
PENDING_TTL_S = 3600
SESSION_TTL_S = 7 * 24 * 3600

_client: AsyncIOMotorClient | None = None


def database():
    """The bridge database. A function (not a module global) so tests can swap it out and so
    the client is only built once the event loop is running."""
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongo_url, tz_aware=True, serverSelectionTimeoutMS=15000)
    return _client[settings.mongo_db]


def sessions():
    return database()["bridge_sessions"]


def message_map():
    return database()["bridge_message_map"]


def replies():
    return database()["bridge_replies"]


def pending_routes():
    return database()["bridge_pending_routes"]


async def init_indexes() -> None:
    await sessions().create_index("short_tag", unique=True)
    await sessions().create_index("last_polled_at")
    await sessions().create_index("updated_at", expireAfterSeconds=SESSION_TTL_S)
    await message_map().create_index("created_at", expireAfterSeconds=SESSION_TTL_S)
    await replies().create_index([("session_id", 1), ("created_at", 1)])
    await replies().create_index("created_at", expireAfterSeconds=REPLY_TTL_S)
    await pending_routes().create_index("created_at", expireAfterSeconds=PENDING_TTL_S)
    log.info("[bridge] indexes ready (db %s)", settings.mongo_db)
````

## D. `claude_bridge/store.py`
````python
"""All reads/writes of bridge state. Every lookup that can leak a reply is keyed on session_id."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from claude_bridge import db
from claude_bridge.config import settings

# 4 hex chars; extended when it collides with a session active in the last 7 days. A unique
# index on short_tag plus TTL-expiry of sessions after 7 days makes "collides" exactly that.
TAG_LENGTHS = (4, 6, 8, 10, 12)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _waiting_cutoff() -> datetime:
    return utcnow() - timedelta(seconds=settings.waiting_window_seconds)


def tag_candidate(session_id: str, length: int) -> str:
    """First ``length`` hex chars of the session id (a UUID in practice). Ids with too few hex
    characters (e.g. the manual-test id "test-1111-aaaa") are topped up from a hash of the id,
    so the tag is always hex and always stable for a given session."""
    hexchars = "".join(c for c in session_id.lower() if c in "0123456789abcdef")
    return (hexchars + hashlib.sha256(session_id.encode()).hexdigest())[:length]


# ---------- sessions ----------

async def upsert_session(session_id: str, *, project: str | None = None,
                         branch: str | None = None, polled: bool = False) -> dict:
    """Create the session on first sight (assigning its short_tag), otherwise refresh it.
    ``project``/``branch`` are only touched when ``project`` is given (notify); a poll alone
    never overwrites them."""
    now = utcnow()
    set_: dict = {"updated_at": now}
    if project is not None:
        set_["project"] = project[:100]
        set_["branch"] = branch[:100] if branch else None
    if polled:
        set_["last_polled_at"] = now

    async def _update():
        return await db.sessions().find_one_and_update(
            {"_id": session_id}, {"$set": set_}, return_document=ReturnDocument.AFTER)

    doc = await _update()
    if doc:
        return doc
    base = {
        "_id": session_id,
        "project": (project or "unknown")[:100],
        "branch": branch[:100] if branch else None,
        "last_polled_at": now if polled else None,
        "created_at": now,
        "updated_at": now,
    }
    for length in TAG_LENGTHS:
        doc = {**base, "short_tag": tag_candidate(session_id, length)}
        try:
            await db.sessions().insert_one(doc)
            return doc
        except DuplicateKeyError:
            # Either a tag collision (try a longer tag) or a concurrent first-sight of this
            # same session (it exists now, so just refresh it).
            doc = await _update()
            if doc:
                return doc
    raise RuntimeError("could not assign a unique short_tag")


async def get_session(session_id: str) -> dict | None:
    return await db.sessions().find_one({"_id": session_id})


async def get_waiting_session(session_id: str) -> dict | None:
    """The session, but only if its hook polled within the waiting window."""
    return await db.sessions().find_one(
        {"_id": session_id, "last_polled_at": {"$gte": _waiting_cutoff()}})


async def get_waiting_by_tag(tag: str) -> dict | None:
    return await db.sessions().find_one(
        {"short_tag": tag, "last_polled_at": {"$gte": _waiting_cutoff()}})


async def waiting_sessions() -> list[dict]:
    cur = db.sessions().find({"last_polled_at": {"$gte": _waiting_cutoff()}}) \
        .sort("last_polled_at", -1).limit(20)
    return await cur.to_list(20)


async def mark_not_waiting(session_id: str) -> None:
    """Called when a reply is handed to the hook: it stops polling and Claude resumes, so the
    session must not keep looking "waiting" for the rest of the window."""
    await db.sessions().update_one({"_id": session_id}, {"$set": {"last_polled_at": None}})


# ---------- telegram message id -> session ----------

async def save_message_map(telegram_message_id: int, session_id: str) -> None:
    await db.message_map().replace_one(
        {"_id": telegram_message_id},
        {"_id": telegram_message_id, "session_id": session_id, "created_at": utcnow()},
        upsert=True)


async def session_for_message(telegram_message_id: int) -> str | None:
    doc = await db.message_map().find_one({"_id": telegram_message_id})
    return doc["session_id"] if doc else None


# ---------- replies ----------

async def add_reply(session_id: str, kind: str, text: str) -> None:
    await db.replies().insert_one(
        {"session_id": session_id, "kind": kind, "text": text, "created_at": utcnow()})


async def pop_reply(session_id: str) -> dict | None:
    """Oldest undelivered reply for THIS session, atomically removed so a retried poll can't
    deliver it twice."""
    return await db.replies().find_one_and_delete(
        {"session_id": session_id}, sort=[("created_at", 1), ("_id", 1)])


# ---------- pending routes (message typed while several sessions wait) ----------

async def create_pending(text: str) -> str:
    pending_id = secrets.token_urlsafe(6)  # 8 chars; keeps callback_data far under 64 bytes
    await db.pending_routes().insert_one({"_id": pending_id, "text": text, "created_at": utcnow()})
    return pending_id


async def claim_pending(pending_id: str) -> dict | None:
    """Fetch-and-delete, so a double tap on a button can only be routed once."""
    return await db.pending_routes().find_one_and_delete({"_id": pending_id})
````

## E. `claude_bridge/telegram.py`
````python
"""Thin Telegram Bot API client + message formatting for the bridge.

The bot token sits in every request URL, so nothing here logs a URL, a raw exception message
(httpx puts the URL in them) or a request body — only the method name, status and Telegram's
own ``description``.
"""
from __future__ import annotations

import html
import logging

import httpx

from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

API = "https://api.telegram.org"
MAX_TEXT = 4000  # Telegram's limit is 4096; leave headroom
TRUNC_SUFFIX = "… (truncated)"

NOTIFICATION_BODY = ("Claude is waiting for a permission approval. This can't be approved "
                     "from Telegram. Check the laptop.")


def esc(s: str) -> str:
    """HTML-escape the three characters Telegram's HTML mode cares about."""
    return html.escape(s, quote=False)


async def call(method: str, payload: dict) -> dict | list | bool | None:
    """POST one Bot API method. Returns Telegram's ``result``, or None on any failure."""
    if not settings.bot_token:
        log.error("[bridge] telegram %s skipped: TELEGRAM_BRIDGE_BOT_TOKEN is not set", method)
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"{API}/bot{settings.bot_token}/{method}", json=payload)
    except httpx.HTTPError as e:
        log.error("[bridge] telegram %s failed: %s", method, type(e).__name__)
        return None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200 or not data.get("ok"):
        log.error("[bridge] telegram %s -> HTTP %s: %s", method, r.status_code, data.get("description"))
        return None
    return data.get("result", True)


async def send(chat_id: int | str, text: str, reply_markup: dict | None = None) -> int | None:
    """sendMessage (HTML). Returns the new message_id, or None on failure."""
    payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                     "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    result = await call("sendMessage", payload)
    return result.get("message_id") if isinstance(result, dict) else None


async def edit(chat_id: int | str, message_id: int, text: str) -> None:
    # No reply_markup on purpose: that also removes the inline keyboard.
    await call("editMessageText", {"chat_id": chat_id, "message_id": message_id,
                                   "text": text, "parse_mode": "HTML"})


async def answer_callback(callback_query_id: str, text: str) -> None:
    await call("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})


# ---------- formatting (spec section 4) ----------

def _fit(prefix: str, body: str) -> str:
    """prefix + escaped body, truncated so the whole thing is <= MAX_TEXT. Truncation happens on
    the RAW text, one character at a time against the escaped length, so it can never cut an
    entity like ``&amp;`` in half."""
    escaped = esc(body)
    if len(prefix) + len(escaped) <= MAX_TEXT:
        return prefix + escaped
    budget = MAX_TEXT - len(prefix) - len(TRUNC_SUFFIX)
    out, used = [], 0
    for ch in body:
        piece = esc(ch)
        if used + len(piece) > budget:
            break
        out.append(piece)
        used += len(piece)
    return prefix + "".join(out) + TRUNC_SUFFIX


def format_stop(project: str, branch: str | None, tag: str, message: str) -> str:
    header = f"📁 <b>{esc(project)}</b>"
    if branch:
        header += f" · <code>{esc(branch)}</code>"
    header += f" · #{tag}\n"
    return _fit(header, message.strip() or "(no message)")


def format_notification(project: str, tag: str) -> str:
    return f"⏸ <b>{esc(project)}</b> · #{tag}\n{NOTIFICATION_BODY}"
````

## F. `claude_bridge/handlers.py`
````python
"""Telegram update handling: who may talk, and which Claude Code session a message is for.

Routing rules are the table in claude-telegram-bridge-spec.md section 6. Everything that can
reach a session is gated on the owner's chat id first; everything else is dropped silently.
"""
from __future__ import annotations

import hmac
import logging

from claude_bridge import store, telegram as tg
from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

NO_WAITING = "No sessions are waiting for a reply right now."
UNKNOWN_TARGET = "I can't tell which session that's for. Reply to one of my session messages."
TEXT_ONLY = "Only text replies are supported for now."
GONE = "That session isn't waiting anymore."
HELP = ("Reply to one of my session messages to answer that session. If only one session is "
        "waiting you can just type. Send <code>local</code> to handle it at the laptop. "
        "/status lists waiting sessions.")


def secrets_match(supplied: str | None, expected: str) -> bool:
    """Constant-time compare. Fails closed when the expected secret is unset."""
    if not expected or not supplied:
        return False
    return hmac.compare_digest(supplied.encode(), expected.encode())


def _is_owner(chat_id, from_id) -> bool:
    """Both the chat and the sender must be the configured owner id. In a private chat the two
    are the same number; checking both means a group the owner happens to be in can't be used."""
    owner = settings.chat_id.strip()
    if not owner or chat_id is None or from_id is None:
        return False
    return str(chat_id) == owner and str(from_id) == owner


def _label(sess: dict) -> str:
    return f"#{sess['short_tag']} {sess.get('project') or 'unknown'}"


async def _deliver(session: dict, text: str) -> str:
    """Queue the text for the session's hook. Returns the confirmation to show."""
    text = text.strip()
    if text.lower() == "local":
        await store.add_reply(session["_id"], "local", "")
        what = f"↪️ Sent to #{session['short_tag']} (handle it at the laptop)"
    else:
        await store.add_reply(session["_id"], "message", text)
        what = f"↪️ Sent to #{session['short_tag']}"
    log.info("[bridge] reply queued for #%s", session["short_tag"])
    return what


async def handle_update(update: dict) -> None:
    if "callback_query" in update:
        await _handle_callback(update["callback_query"])
    elif "message" in update:
        await _handle_message(update["message"])
    # anything else (edited messages, channel posts, ...) is ignored


async def _handle_message(msg: dict) -> None:
    chat_id = (msg.get("chat") or {}).get("id")
    if not _is_owner(chat_id, (msg.get("from") or {}).get("id")):
        return  # strangers get nothing, not even an error

    text = msg.get("text")
    if text is None:  # photo, voice note, file, sticker...
        await tg.send(chat_id, TEXT_ONLY)
        return
    stripped = text.strip()
    if not stripped:
        return

    command = stripped.split()[0].split("@")[0].lower() if stripped.startswith("/") else ""
    if command == "/status":
        waiting = await store.waiting_sessions()
        if not waiting:
            await tg.send(chat_id, "No sessions are waiting.")
        else:
            lines = []
            for s in waiting:
                line = f"#{s['short_tag']} {tg.esc(s.get('project') or 'unknown')}"
                if s.get("branch"):
                    line += f" ({tg.esc(s['branch'])})"
                lines.append(line)
            await tg.send(chat_id, "\n".join(lines))
        return
    if command in ("/start", "/help"):
        await tg.send(chat_id, HELP)
        return

    replied_to = msg.get("reply_to_message")
    if replied_to:
        session_id = await store.session_for_message(replied_to.get("message_id"))
        if session_id is None:
            await tg.send(chat_id, UNKNOWN_TARGET)
            return
        session = await store.get_waiting_session(session_id)
        if session is None:
            known = await store.get_session(session_id)
            who = f"#{known['short_tag']}" if known else "That session"
            await tg.send(chat_id, f"{who} isn't waiting for a reply right now.")
            return
        await tg.send(chat_id, await _deliver(session, stripped))
        return

    waiting = await store.waiting_sessions()
    if not waiting:
        await tg.send(chat_id, NO_WAITING)
    elif len(waiting) == 1:
        await tg.send(chat_id, await _deliver(waiting[0], stripped))
    else:
        pending_id = await store.create_pending(stripped)
        keyboard = {"inline_keyboard": [
            [{"text": _label(s)[:60], "callback_data": f"r:{pending_id}:{s['short_tag']}"}]
            for s in waiting]}
        await tg.send(chat_id, "Which session?", reply_markup=keyboard)


async def _handle_callback(cq: dict) -> None:
    message = cq.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if not _is_owner(chat_id, (cq.get("from") or {}).get("id")):
        return
    cq_id = cq.get("id")

    parts = (cq.get("data") or "").split(":")
    if len(parts) != 3 or parts[0] != "r":
        await tg.answer_callback(cq_id, GONE)
        return
    _, pending_id, tag = parts

    session = await store.get_waiting_by_tag(tag)
    if session is None:
        await tg.answer_callback(cq_id, GONE)
        return
    # Claim (fetch + delete) only after the session checks out, so a stale tap doesn't eat the
    # text; and claim atomically so a double tap can't route it twice.
    pending = await store.claim_pending(pending_id)
    if pending is None:
        await tg.answer_callback(cq_id, GONE)
        return

    await _deliver(session, pending["text"])
    await tg.answer_callback(cq_id, f"Sent to #{session['short_tag']}")
    if message.get("message_id") is not None:
        await tg.edit(chat_id, message["message_id"], f"↪️ Sent to #{session['short_tag']}")
````

## G. `claude_bridge/main.py`
````python
"""Claude Code <-> Telegram bridge, mounted at /claude by app/main.py.

    POST /claude/notify               hook -> Telegram   (X-Bridge-Secret)
    GET  /claude/reply/{session_id}   hook polls for my reply (X-Bridge-Secret); 204 when none
    GET  /claude/health               unauthenticated; wakes a sleeping Render instance
    POST /claude/telegram/webhook     Telegram -> here   (X-Telegram-Bot-Api-Secret-Token)

The webhook lives under /claude (not /telegram/webhook as the spec says) because the digest
bot already owns /telegram/webhook at the root of this same process.

Routing is keyed on session_id throughout; see store.py / handlers.py.
"""
from __future__ import annotations

import logging
from typing import Literal

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ValidationError

from claude_bridge import handlers, store, telegram as tg
from claude_bridge.config import settings

log = logging.getLogger("claude-bridge")

app = FastAPI(title="Claude Code <-> Telegram bridge")

MAX_SESSION_ID = 128


class Unauthorized(Exception):
    pass


@app.exception_handler(Unauthorized)
async def _unauthorized(_request: Request, _exc: Unauthorized) -> Response:
    # Empty body on purpose: nothing to tell a caller who guessed wrong.
    return Response(status_code=401)


def _require_secret(supplied: str | None) -> None:
    """401 with NO detail on a missing/wrong secret (and when none is configured)."""
    if not handlers.secrets_match(supplied, settings.shared_secret):
        raise Unauthorized


class NotifyRequest(BaseModel):
    session_id: str
    project: str = "unknown"
    branch: str | None = None
    kind: Literal["stop", "notification"] = "stop"
    message: str = ""


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.post("/notify")
async def notify(request: Request,
                 x_bridge_secret: str | None = Header(default=None, alias="X-Bridge-Secret")):
    _require_secret(x_bridge_secret)

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.max_body_bytes:
        return JSONResponse({"ok": False}, status_code=413)
    raw = await request.body()
    if len(raw) > settings.max_body_bytes:
        return JSONResponse({"ok": False}, status_code=413)
    try:
        body = NotifyRequest.model_validate_json(raw)
    except ValidationError:
        return JSONResponse({"ok": False}, status_code=422)
    if not body.session_id or len(body.session_id) > MAX_SESSION_ID:
        return JSONResponse({"ok": False}, status_code=422)

    session = await store.upsert_session(body.session_id, project=body.project, branch=body.branch)
    tag = session["short_tag"]

    if body.kind == "notification":
        text = tg.format_notification(session["project"], tag)
    else:
        text = tg.format_stop(session["project"], session["branch"], tag, body.message)

    message_id = await tg.send(settings.chat_id, text) if settings.chat_id else None
    if message_id is None:
        log.error("[bridge] notify for #%s: Telegram send failed", tag)
        return JSONResponse({"ok": False}, status_code=502)

    await store.save_message_map(message_id, body.session_id)
    log.info("[bridge] notify %s for #%s -> telegram message %s", body.kind, tag, message_id)
    return {"ok": True, "short_tag": tag, "telegram_message_id": message_id}


@app.get("/reply/{session_id}")
async def reply(session_id: str,
                x_bridge_secret: str | None = Header(default=None, alias="X-Bridge-Secret")):
    _require_secret(x_bridge_secret)
    if len(session_id) > MAX_SESSION_ID:
        return JSONResponse({"ok": False}, status_code=422)

    session = await store.upsert_session(session_id, polled=True)
    doc = await store.pop_reply(session_id)
    if doc is None:
        return Response(status_code=204)
    # The hook stops polling once it has a reply (Claude resumes), so don't let the session
    # keep counting as "waiting" for the rest of the window.
    await store.mark_not_waiting(session_id)
    log.info("[bridge] reply delivered to #%s (%s)", session["short_tag"], doc["kind"])
    return {"kind": doc["kind"], "text": doc["text"]}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(
        default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    if not handlers.secrets_match(x_telegram_bot_api_secret_token, settings.webhook_secret):
        raise Unauthorized
    # Authenticated: ALWAYS answer 200, even if handling blows up, or Telegram retries the
    # same update over and over.
    try:
        update = await request.json()
        if isinstance(update, dict):
            await handlers.handle_update(update)
    except Exception:
        log.exception("[bridge] webhook handling failed")
    return {"ok": True}
````

## H. `~/.claude/hooks/telegram_bridge.py` (on the Mac)
````python
#!/usr/bin/env python3
"""Claude Code hook: mirror a session to Telegram and let you answer from your phone.

Installed on the Mac as ~/.claude/hooks/telegram_bridge.py (source of truth: this file; copy it
over after editing). Python 3.9 stdlib only, because it runs under /usr/bin/python3.

    telegram_bridge.py stop-async    Stop hook, registered with "asyncRewake": true (the default setup). The
                                     turn ends at once and the UI is free; this keeps polling in the
                                     background. On a reply it writes it to stderr and exits 2, which
                                     wakes Claude (even if the session is idle) with the reply as a
                                     system reminder. "local", a timeout or any failure exits 0 quietly.
    telegram_bridge.py stop          The same, but SYNCHRONOUS: holds the turn open (spinner and all)
                                     and prints {"decision":"block","reason":...}. Kept as a fallback.
    telegram_bridge.py prompt        UserPromptSubmit hook: you typed a prompt in this session, so any
                                     background Telegram wait for it is obsolete and is cancelled.
    telegram_bridge.py notification  Notification hook (permission prompts). Sends a heads-up and
                                     returns at once: a permission can't be approved from Telegram.

    telegram_bridge.py mode [auto|away|off|status]
                                     Show or set the mode (stored in ~/.claude/telegram-bridge.mode):
                                       auto (default)  message only while you're AWAY from the Mac (no
                                                       keyboard/mouse input for BRIDGE_IDLE_SECONDS, 180 by
                                                       default); stop waiting the moment you come back
                                       away            always message and keep waiting (e.g. you're
                                                       watching from elsewhere, or about to leave)
                                       off             never message (same as the old .disabled file)

Headless `claude -p` runs are always skipped: nobody is there to read Telegram, and a script would
sit for up to an hour waiting on a reply.

Server contract: claude_bridge/main.py. Config (BRIDGE_BASE_URL, BRIDGE_SHARED_SECRET,
BRIDGE_IDLE_SECONDS) is read from ~/.claude/telegram-bridge.env, or the environment.

Hard rule: this script must NEVER break or stall Claude by accident, so every failure path ends in
exit 0 with no output (= "let Claude stop normally"). It never exits 2 (that would block the stop).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude")).expanduser()
CONFIG_PATH = Path(os.environ.get("TELEGRAM_BRIDGE_CONFIG", str(CLAUDE_DIR / "telegram-bridge.env")))
DISABLE_PATH = CLAUDE_DIR / "telegram-bridge.disabled"   # legacy kill switch == mode "off"
MODE_PATH = CLAUDE_DIR / "telegram-bridge.mode"
MODES = ("auto", "away", "off")
DEFAULT_IDLE_SECONDS = 180
LOG_PATH = CLAUDE_DIR / "telegram-bridge.log"
LOCK_DIR = CLAUDE_DIR / "telegram-bridge-state"   # one lock file per session: who is polling for it

POLL_INTERVAL_S = 5
MAX_WAIT_S = 55 * 60          # stay under the hook's own timeout in settings.json (3600s)
WAKE_TIMEOUT_S = 90           # Render's free tier can take ~50s to wake from sleep
MAX_POLL_FAILURES = 60        # ~5 min of consecutive errors (e.g. a Render redeploy) then give up
MAX_MESSAGE_CHARS = 3500      # server truncates at ~4000; this keeps a margin
HTTP_TIMEOUT_S = 20


def log(msg: str) -> None:
    """Append to a small local log. Never put secrets or message bodies in here."""
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 200_000:
            LOG_PATH.write_text("")
        with LOG_PATH.open("a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def load_config() -> dict:
    cfg: dict = {}
    try:
        for line in CONFIG_PATH.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    for k in ("BRIDGE_BASE_URL", "BRIDGE_SHARED_SECRET"):
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    return cfg


# ---------- mode + presence ----------

def get_mode() -> str:
    if DISABLE_PATH.exists():
        return "off"
    try:
        mode = MODE_PATH.read_text().strip().lower()
    except OSError:
        return "auto"
    return mode if mode in MODES else "auto"


def idle_seconds():
    """Seconds since the last keyboard/mouse input on this Mac, or None if it can't be read."""
    try:
        out = subprocess.run(["/usr/sbin/ioreg", "-c", "IOHIDSystem"], capture_output=True,
                             text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
    return int(m.group(1)) / 1e9 if m else None


def user_is_away(threshold: float) -> bool:
    idle = idle_seconds()
    return True if idle is None else idle >= threshold  # can't tell -> err towards notifying


def user_came_back() -> bool:
    """Input since the previous poll: idle is shorter than one poll interval."""
    idle = idle_seconds()
    return idle is not None and idle < POLL_INTERVAL_S + 1


def is_headless() -> bool:
    """True when the nearest `claude` ancestor was started with -p/--print (a script, not a
    session). Interactive sessions, including the VS Code extension's, are launched without it."""
    pid = os.getppid()
    for _ in range(8):
        try:
            comm = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True,
                                  text=True, timeout=3).stdout.strip()
            if os.path.basename(comm) == "claude":
                args = subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True,
                                      text=True, timeout=3).stdout
                return re.search(r"\s(?:-p|--print)(?:\s|$)", args) is not None
            ppid = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True,
                                  text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return False
        if not ppid.isdigit() or int(ppid) <= 1:
            return False
        pid = int(ppid)
    return False


def mode_command(arg: str) -> int:
    arg = (arg or "status").strip().lower()
    if arg in MODES:
        MODE_PATH.write_text(arg + "\n")
        try:
            DISABLE_PATH.unlink()  # the legacy switch would otherwise keep overriding the mode
        except OSError:
            pass
    elif arg != "status":
        print("usage: mode [auto|away|off|status]")
        return 1
    cfg = load_config()
    threshold = _idle_threshold(cfg)
    mode, idle = get_mode(), idle_seconds()
    meaning = {
        "auto": f"Telegram only after {int(threshold)}s without keyboard/mouse input; stops waiting when you're back",
        "away": "Telegram on every turn end, and keeps waiting for your reply",
        "off": "no Telegram messages at all",
    }[mode]
    seen = "unknown" if idle is None else f"{int(idle)}s"
    print(f"Telegram bridge mode: {mode} — {meaning}. (Mac idle right now: {seen})")
    return 0


def _idle_threshold(cfg: dict) -> float:
    try:
        return float(cfg.get("BRIDGE_IDLE_SECONDS") or DEFAULT_IDLE_SECONDS)
    except ValueError:
        return DEFAULT_IDLE_SECONDS


# ---------- one poller per session ----------

def _lock_path(session_id: str) -> Path:
    return LOCK_DIR / (re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:100] + ".lock")


def take_lock(session_id: str) -> str:
    """Become THE poller for this session. An older poller notices its token is gone and stops."""
    token = f"{os.getpid()}-{time.time()}"
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    _lock_path(session_id).write_text(token)
    return token


def holds_lock(session_id: str, token: str) -> bool:
    try:
        return _lock_path(session_id).read_text() == token
    except OSError:
        return False


def release_lock(session_id: str, token: str) -> None:
    if holds_lock(session_id, token):
        try:
            _lock_path(session_id).unlink()
        except OSError:
            pass


def run_prompt(payload: dict) -> int:
    try:
        _lock_path(payload["session_id"]).unlink()
    except OSError:
        pass
    return 0


# ---------- HTTP ----------

def http(method: str, base: str, path: str, secret: str | None = None, body: dict | None = None,
         timeout: float = HTTP_TIMEOUT_S):
    """Returns (status, parsed_json_or_None). Raises on network errors only."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if secret:
        req.add_header("X-Bridge-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:  # 4xx/5xx still carry a status we want to see
        status, raw = e.code, e.read()
    try:
        return status, (json.loads(raw) if raw else None)
    except ValueError:
        return status, None


def wake_server(base: str) -> bool:
    """Render sleeps when idle; /health needs no auth and wakes it. Retry until it answers."""
    deadline = time.time() + WAKE_TIMEOUT_S
    while True:
        try:
            status, _ = http("GET", base, "/health", timeout=30)
            if status == 200:
                return True
        except (urllib.error.URLError, OSError):
            pass
        if time.time() >= deadline:
            return False
        time.sleep(3)


# ---------- what Claude just said ----------

def last_assistant_text(transcript_path: str | None) -> str:
    """The final answer of the turn: the run of assistant text blocks after the last tool result.
    The transcript is JSONL with one content block per line."""
    if not transcript_path:
        return ""
    try:
        lines = Path(transcript_path).expanduser().read_text().splitlines()
    except OSError:
        return ""
    parts: list = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("isSidechain"):
            continue
        role = (row.get("message") or {}).get("role")
        if role == "user":
            break  # a tool result or the user's prompt: everything after it is this turn's answer
        if role != "assistant":
            continue  # bookkeeping rows (titles, request logs, ...)
        content = row["message"].get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            texts = [b.get("text", "") for b in content if b.get("type") == "text"]
            if texts:
                parts.append("\n".join(texts))
    return "\n\n".join(reversed([p for p in parts if p.strip()])).strip()


def trim(text: str, limit: int = MAX_MESSAGE_CHARS) -> str:
    """Keep the END: the question Claude is asking is nearly always the last thing it says."""
    text = text.strip()
    return text if len(text) <= limit else "…" + text[-(limit - 1):]


def git(cwd: str, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def project_and_branch(cwd: str):
    root = git(cwd, "rev-parse", "--show-toplevel") or cwd
    branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    return os.path.basename(root.rstrip("/")) or "unknown", (None if branch in (None, "HEAD") else branch)


# ---------- the two hooks ----------

def send_notify(base: str, secret: str, body: dict) -> bool:
    for attempt in range(3):
        try:
            status, _ = http("POST", base, "/notify", secret, body)
        except (urllib.error.URLError, OSError):
            status = None
        if status == 200:
            return True
        if status == 401:
            log("notify: 401 (BRIDGE_SHARED_SECRET wrong?) - giving up")
            return False
        time.sleep(2 * (attempt + 1))
    log("notify: failed after 3 attempts")
    return False


def wait_for_reply(base: str, secret: str, session_id: str, stop_if_back: bool = False,
                   still_current=None):
    """Poll until a reply arrives. Returns the reply dict, or None to let Claude stop normally
    (no reply in time, server trouble, or - in auto mode - you sat back down at the Mac)."""
    deadline = time.time() + MAX_WAIT_S
    failures = 0
    while time.time() < deadline:
        if still_current is not None and not still_current():
            log("superseded (new prompt or newer wait for this session) - no longer waiting")
            return None
        try:
            status, data = http("GET", base, f"/reply/{session_id}", secret)
        except (urllib.error.URLError, OSError):
            status, data = None, None
        if status == 200 and isinstance(data, dict):
            return data
        if status == 204:
            failures = 0
            if stop_if_back and user_came_back():
                log("user is back at the Mac - no longer waiting")
                return None
        elif status == 401:
            log("poll: 401 - giving up")
            return None
        else:
            failures += 1
            if failures >= MAX_POLL_FAILURES:
                log("poll: too many consecutive failures - giving up")
                return None
        time.sleep(POLL_INTERVAL_S)
    log("poll: no reply before MAX_WAIT_S")
    return None


def run_stop(payload: dict, base: str, secret: str, stop_if_back: bool = False,
             rewake: bool = False) -> int:
    session_id = payload["session_id"]
    cwd = payload.get("cwd") or os.getcwd()
    message = payload.get("last_assistant_message") or ""
    for _ in range(3):  # the transcript can lag the hook by a moment
        if message.strip():
            break
        message = last_assistant_text(payload.get("transcript_path"))
        if not message.strip():
            time.sleep(0.4)
    project, branch = project_and_branch(cwd)

    if not wake_server(base):
        log("server did not wake in time - skipping")
        return 0
    if not send_notify(base, secret, {"session_id": session_id, "project": project, "branch": branch,
                                      "kind": "stop", "message": trim(message)}):
        return 0

    token = take_lock(session_id) if rewake else None
    try:
        reply = wait_for_reply(base, secret, session_id, stop_if_back,
                               (lambda: holds_lock(session_id, token)) if rewake else None)
    finally:
        if rewake:
            release_lock(session_id, token)
    if not reply or reply.get("kind") == "local":
        return 0  # no answer, or "local": you'll handle it at the laptop
    text = (reply.get("text") or "").strip()
    if not text:
        return 0
    # What Claude is told, so say where it came from.
    note = f"The user replied from Telegram: {text}"
    if rewake:
        print(note, file=sys.stderr)   # exit 2 + stderr = wake Claude with this message
        return 2
    print(json.dumps({"decision": "block", "reason": note}))
    return 0


def run_notification(payload: dict, base: str, secret: str) -> int:
    ntype = payload.get("notification_type")
    if ntype and ntype != "permission_prompt":
        return 0  # idle reminders etc. aren't worth a push
    cwd = payload.get("cwd") or os.getcwd()
    project, branch = project_and_branch(cwd)
    if wake_server(base):
        send_notify(base, secret, {"session_id": payload["session_id"], "project": project,
                                   "branch": branch, "kind": "notification",
                                   "message": payload.get("message") or ""})
    return 0


def main(argv: list) -> int:
    mode_arg = argv[1] if len(argv) > 1 else "stop"
    if mode_arg == "mode":
        return mode_command(argv[2] if len(argv) > 2 else "status")
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or not payload.get("session_id"):
            return 0
        if mode_arg == "prompt":
            return run_prompt(payload)   # always, whatever the mode: cancels a pending wait
        mode = get_mode()
        if mode == "off":
            return 0
        cfg = load_config()
        base, secret = cfg.get("BRIDGE_BASE_URL"), cfg.get("BRIDGE_SHARED_SECRET")
        if not base or not secret:
            log("not configured (BRIDGE_BASE_URL / BRIDGE_SHARED_SECRET) - skipping")
            return 0
        if is_headless():
            return 0
        if mode == "auto" and not user_is_away(_idle_threshold(cfg)):
            return 0  # you're at the keyboard; Claude's own UI is enough
        if mode_arg == "notification":
            return run_notification(payload, base, secret)
        return run_stop(payload, base, secret, stop_if_back=(mode == "auto"),
                        rewake=(mode_arg == "stop-async"))
    except Exception as e:  # never let a bug here break or stall Claude
        log(f"unexpected {type(e).__name__}: {e}")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
````
