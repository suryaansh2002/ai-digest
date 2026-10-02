# Setup

AutoApply has two halves that share one MongoDB database:

1. **The runner, on your Mac.** It runs the job loop: a real Chrome profile,
   your LinkedIn session, your home IP.
2. **The Telegram host, anywhere** (Render, a VPS, your Mac). A Telegram bot
   whose webhook routes `/autoapply …` commands, button taps and replies into
   `autoapply.telegram_bridge`. It never launches a browser.

They never talk directly. The host writes commands to Mongo and the runner
polls for them every 3 seconds. Both can be down independently, and
`/autoapply status` tells you which.

---

## 1. Prerequisites

| Need | Notes |
|---|---|
| macOS with Python 3.11+ | The runner uses launchd and `caffeinate`. Linux works with a systemd unit instead (not provided). |
| Google Chrome | Used for visible-window runs and sign-in. Headless runs use Playwright's own Chromium. |
| MongoDB | Atlas free tier is fine. The Mac and the host must use the **same cluster and database**. |
| A Telegram bot | Create one with @BotFather. You need its token and your own numeric Telegram user id (e.g. from @userinfobot). |
| An LLM API key | Groq by default (`GROQ_API_KEY`). Anthropic, OpenAI, Google and DeepSeek are supported in `ai_engine.py`. |
| Your resume as a **text-based** PDF | Its text grounds every tailored document. A scanned image won't work. |

## 2. Install (on the Mac)

```bash
git clone https://github.com/<you>/autoapply-bot.git
cd autoapply-bot
python3.11 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m playwright install chromium     # browser for headless runs
.venv/bin/python -m pytest -q                       # optional: no network, ~10s
```

## 3. Configure

### `.env`

```bash
cp .env.example .env
```

Fill in the values (reference: [configuration.md](configuration.md#environment-variables)):

- `AUTOAPPLY_MONGO_URL` and `AUTOAPPLY_APP_ENV`. The database is
  `AUTOAPPLY_MONGO_DB` when `APP_ENV=prod`, otherwise `AUTOAPPLY_MONGO_DB_DEV`.
  Whichever it is, it must be the database the host uses too.
- `AUTOAPPLY_ENCRYPTION_KEY`: generate one with
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
  and put the **same** value on the host. It encrypts your LLM key and
  session cookies in Mongo, so never regenerate it once data exists.
- `AUTOAPPLY_TELEGRAM_BOT_TOKEN` and `AUTOAPPLY_OWNER_CHAT_ID` (your user id).
- `AUTOAPPLY_GROQ_API_KEY`.

### `profile.yaml`

```bash
cp profile.example.yaml profile.yaml
```

This file holds your details, the path to your resume PDF, your company
blacklist (e.g. your current employer), job titles, locations and limits.
It's git-ignored. Field reference:
[configuration.md#profileyaml](configuration.md#profileyaml).

### Seed

```bash
.venv/bin/python scripts/seed_profile.py
```

This imports your resume's text into
`.autoapply_local/profile/experiences/resume.txt` and copies the PDF to
`base_resume.pdf`, uploading both to Mongo too. It also saves your settings
(LLM key encrypted). Re-run it whenever you edit `profile.yaml`. It
**overwrites** settings changed with `/autoapply set`, but keeps your saved
screening answers.

## 4. Sign in to LinkedIn (once)

```bash
.venv/bin/python scripts/login.py linkedin
```

A Chrome window opens at LinkedIn's sign-in page.

- Sign in with **email/password or the emailed code**, not "Continue with
  Google". Google refuses sign-in from automation-controlled browsers.
- The window closes by itself once the `li_at` session cookie appears.
- The session lives in `.autoapply_local/profile/browser_profile/` and is also
  uploaded, encrypted, to Mongo.

> **Never use that session from another machine or container.** LinkedIn
> revoked it within the hour the one time it was used from a Docker
> container, even on the same IP. See [decisions.md](decisions.md#linkedin-session-revocation).

Indeed (optional, for Indeed Apply): `.venv/bin/python scripts/login.py indeed`.
It's the same browser profile. Indeed's part of each run opens a Chrome
window on the Mac, because Indeed blocks headless browsers; LinkedIn stays
headless.

## 5. Install the runner (launchd)

```bash
.venv/bin/python scripts/install_runner.py           # install + start
.venv/bin/python scripts/install_runner.py --status  # state / pid
```

This installs the `com.autoapply.runner` launch agent:

- it starts at login and restarts if it crashes;
- it logs to `.autoapply_local/runner.log`;
- it only **runs** the loop when you send `/autoapply start`;
- it holds `caffeinate -i` (no idle sleep) only while a run is active.

The first start can take a minute or two. macOS may ask whether Python may
access the folder; allow it.

Uninstall with `scripts/install_runner.py --uninstall`.

## 6. Telegram host

The host is any Telegram bot webhook that hands AutoApply its traffic. The
contract (all `async`, in `autoapply.telegram_bridge`):

| Telegram update | Call | Returns |
|---|---|---|
| message `/autoapply <args>` | `handle_command(chat_id, user_id, args)` | — |
| callback_query with data starting `aa_review:`, `aa_login:` or `aa_q:` | `handle_callback(user_id, data)` | `True` if it was AutoApply's |
| text message that **replies to** another message | `handle_reply(chat_id, user_id, reply_to_message_id, text)` | `True` if it answered a screening question, else handle it yourself |

The host process must also call `await autoapply.db.connect()` at startup,
and have the same Mongo, encryption-key and Telegram variables as the Mac.

A minimal FastAPI webhook:

```python
from fastapi import FastAPI, Request
from autoapply import db, telegram_bridge as bridge

app = FastAPI()

@app.on_event("startup")
async def startup():
    await db.connect()

@app.post("/telegram/webhook")
async def webhook(request: Request):
    update = await request.json()
    if cq := update.get("callback_query"):
        await bridge.handle_callback(cq["from"]["id"], cq.get("data", ""))
        return {"ok": True}
    msg = update.get("message") or {}
    text, user, chat = msg.get("text", ""), msg.get("from", {}), msg.get("chat", {})
    if text.startswith("/autoapply"):
        await bridge.handle_command(chat["id"], user["id"], text.partition(" ")[2])
    elif reply := (msg.get("reply_to_message") or {}).get("message_id"):
        await bridge.handle_reply(chat["id"], user["id"], reply, text)
    return {"ok": True}
```

Verify the `X-Telegram-Bot-Api-Secret-Token` header in production.

### The ai-digest deployment (Render)

In the owner's deployment, the host is the **to-do bot** inside the
`ai-digest` service on Render. That repo vendors this one with `git subtree`
at `vendor/autoapply-bot` (no private-repo access needed at build time), and
the to-do bot forwards the three call types above. Updating it is covered in
[development.md](development.md#releasing-to-ai-digest).

Render environment variables:

| Variable | Value |
|---|---|
| `AUTOAPPLY_MONGO_DB` | the database the Mac uses (`autoapply_dev` in the owner's setup, since prod's `APP_ENV=prod` would otherwise pick `autoapply`) |
| `AUTOAPPLY_ENCRYPTION_KEY` | identical to the Mac's |
| `TODO_OWNER_USER_ID` (or `AUTOAPPLY_OWNER_CHAT_ID`) | your Telegram id |
| `AUTOAPPLY_API_KEY` | only for the HTTP API |
| `MONGO_URL`, `TODO_TELEGRAM_BOT_TOKEN` | already set for the host bots, and reused |

## 7. First run

1. `/autoapply status` should show **Mac runner: 🟢 online**.
2. `/autoapply config` shows your settings. "isn't reachable" means the
   encryption key or database name is wrong.
3. `/autoapply start 1 linkedin` does a one-job run.
4. A review arrives with the tailored PDF. Approve it.
5. Answer any screening questions (tap or reply).
6. You get "Applied to …".

Before trusting a new platform, run a dry run against a real job:
`.venv/bin/python scripts/dry_run.py <job url> --headless`. It fills the
form, stops before Submit, and saves a screenshot to `.autoapply_local/dryrun/`.
