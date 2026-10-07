# Setup

AutoApply has two halves that share one MongoDB database:

1. **The runner, on your Mac.** It runs the job loop: a real Chrome profile,
   your LinkedIn session, your home IP.
2. **The Telegram side**: something that receives your `/autoapply …`
   commands, button taps and replies and hands them to
   `autoapply.telegram_bridge`. It never launches a browser. Two ways:
   - **Polling, inside the runner (simplest).** The runner also asks Telegram
     for new messages. One machine, no server, no public URL:
     `scripts/install_runner.py --telegram`.
   - **A webhook host** (Render, a VPS…), for when the bot already lives in
     another service, as in the owner's setup.

The halves never talk directly. Commands are written to Mongo and the runner
polls for them every 3 seconds. `/autoapply status` tells you whether the
runner is online.

**Shortest path to a working bot:** sections 1–5 and 7 below, choosing
`install_runner.py --telegram` in section 5. Section 6 is only for a webhook
host.

---

## 1. Prerequisites

| Need | Notes |
|---|---|
| macOS with Python 3.11+ | The runner installs as a launchd agent and keeps the Mac awake with `caffeinate`. **Linux** works too, with the provided systemd unit ([below](#linux-systemd)). Windows isn't supported. |
| Google Chrome | Used for visible-window runs and sign-in. Headless runs use Playwright's own Chromium. |
| MongoDB | Atlas free tier is fine. The Mac and the host must use the **same cluster and database**. |
| A Telegram bot | Create one with @BotFather (`/newbot`). You need its token and your own numeric Telegram user id (e.g. from @userinfobot). **Use a bot of its own** if you'll poll: a bot already served by a webhook elsewhere can't also be polled. |
| An LLM API key | Groq by default (`GROQ_API_KEY`). Anthropic, OpenAI, Google and DeepSeek are supported in `ai_engine.py`. |
| Your resume as a **text-based** PDF | Sent as-is with every application; its text grounds every cover letter. A scanned image won't work. |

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
.venv/bin/python scripts/install_runner.py --telegram  # runner + Telegram here (no webhook host)
# or
.venv/bin/python scripts/install_runner.py             # runner only; Telegram via a webhook host (section 6)

.venv/bin/python scripts/install_runner.py --status    # state / pid / where Telegram is served
```

This installs the `com.autoapply.runner` launch agent:

- it starts at login and restarts if it crashes;
- it logs to `.autoapply_local/runner.log`;
- it only **runs** the loop when you send `/autoapply start`;
- it holds `caffeinate -i` (no idle sleep) only while a run is active;
- with `--telegram`, it also **polls Telegram** for your commands, taps and
  replies (`autoapply/telegram_poll.py`). Plain re-installs keep that choice;
  `--no-telegram` turns it off.

The first start can take a minute or two. macOS may ask whether Python may
access the folder; allow it. Then send your bot `/autoapply status`. The
reply should say **Mac runner: 🟢 online**.

If the bot already has a webhook (it's served somewhere else), polling
refuses to start rather than take the bot over. The runner logs: "This bot
has a webhook set …". Either use a separate bot, or, if nothing else needs
that webhook, remove it once with
`.venv/bin/python scripts/telegram_poll.py --delete-webhook` (stop it with
Ctrl-C), then restart the runner.

Uninstall with `scripts/install_runner.py --uninstall`.

### Linux (systemd)

A user unit is provided at `deploy/linux/autoapply-runner.service` (runner +
Telegram polling). It assumes the repo is at `~/autoapply-bot`; edit the
paths otherwise.

```bash
mkdir -p ~/.config/systemd/user
cp deploy/linux/autoapply-runner.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now autoapply-runner
loginctl enable-linger "$USER"            # keep running while logged out
journalctl --user -u autoapply-runner -f  # logs (also .autoapply_local/runner.log)
```

- Install Google Chrome (or Chromium) for visible-window runs. Indeed always
  needs a window: in a desktop session the unit uses `DISPLAY=:0`; on a
  server, run it under `xvfb-run` (see the comment in the unit), or drop
  Indeed (`/autoapply set platforms linkedin`).
- There's no `caffeinate`; the runner logs that once and carries on. Make
  sure the machine doesn't suspend.
- `scripts/login.py` needs a display too (it opens a window to sign in).

## 6. Telegram host (webhook) — optional

Skip this if you installed the runner with `--telegram`: polling already
serves the bot.

A webhook host is any Telegram bot webhook that hands AutoApply its traffic.
It suits a bot that's already served by another app. The contract (all
`async`, in `autoapply.telegram_bridge`):

| Telegram update | Call | Returns |
|---|---|---|
| message `/autoapply <args>` | `handle_command(chat_id, user_id, args)` | — |
| callback_query with data starting `aa_review:`, `aa_login:` or `aa_q:` | `handle_callback(user_id, data)` | `True` if it was AutoApply's |
| text message that **replies to** another message | `handle_reply(chat_id, user_id, reply_to_message_id, text)` | `True` if it answered a screening question, else handle it yourself |

The host process must also call `await autoapply.db.connect()` at startup,
and have the same Mongo, encryption-key and Telegram variables as the Mac.

Acknowledge each button tap (`answerCallbackQuery`) before calling
`handle_callback`, or Telegram shows a spinner on it.

The simplest webhook host reuses the poller's router
(`autoapply.telegram_poll.dispatch`), so it behaves exactly like polling:

```python
# host.py  —  run with: uvicorn host:app --port 8080
import os
from fastapi import FastAPI, Header, HTTPException, Request
from autoapply import db
from autoapply.telegram_poll import dispatch

SECRET = os.environ["TELEGRAM_WEBHOOK_SECRET"]   # any random string
app = FastAPI()

@app.on_event("startup")
async def startup():
    await db.connect()

@app.post("/telegram/webhook")
async def webhook(request: Request,
                  x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    if x_telegram_bot_api_secret_token != SECRET:   # only Telegram knows the secret
        raise HTTPException(status_code=403)
    await dispatch(await request.json())
    return {"ok": True}
```

Deploy it somewhere with a public HTTPS URL and the same environment as the
Mac (`.env`). Then register the webhook once:

```bash
curl "https://api.telegram.org/bot$AUTOAPPLY_TELEGRAM_BOT_TOKEN/setWebhook" \
     -d url=https://<your-host>/telegram/webhook \
     -d secret_token=$TELEGRAM_WEBHOOK_SECRET \
     -d 'allowed_updates=["message","callback_query"]'
```

Check it with `.../getWebhookInfo`. Install the runner **without**
`--telegram` (a webhook and polling can't share a bot).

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
3. `/autoapply start 1 linkedin` does a one-job run. Any other text to the
   bot gets a short hint, and `/autoapply help` lists every command.
4. A review arrives with the cover letter. Approve it.
5. Answer any screening questions (tap or reply).
6. You get "Applied to …".

Before trusting a new platform, run a dry run against a real job:
`.venv/bin/python scripts/dry_run.py <job url> --headless`. It fills the
form, stops before Submit, and saves a screenshot to `.autoapply_local/dryrun/`.
