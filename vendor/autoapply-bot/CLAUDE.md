# CLAUDE.md — notes for AI coding sessions

Read [README.md](README.md) first. The full docs are in [docs/](docs/), and
[docs/decisions.md](docs/decisions.md) explains why things are the way they
are: read it before "fixing" anything that looks odd.

## What this is
A Telegram-controlled job-application bot.

- The **job loop runs on the owner's Mac**: `scripts/runner.py`, a launchd
  agent `com.autoapply.runner`.
- **Telegram commands run on a host**. In the owner's setup that's the
  `ai-digest` service on Render, which vendors this repo at
  `vendor/autoapply-bot` via git subtree. Others can poll from the runner
  (`install_runner.py --telegram`, `autoapply/telegram_poll.py`).
- **Never poll the owner's bot or delete its webhook**: the to-do bot's
  webhook is served by ai-digest on Render.
- The two sides talk only through MongoDB (`autoapply/control.py`).

## Never do these
- **Never use the LinkedIn session (`.autoapply_local/profile/browser_profile`)
  from another machine, container or VM.** LinkedIn revoked it the one time
  it was used from Docker.
- **Never approve, submit or answer screening questions on the owner's
  behalf.** Never guess an answer (work authorisation, years, salary).
- **Never retry after a Submit click.** Never return `success=True` without
  the site's confirmation. Final clicks go through
  `BaseApplier._final_submit`.
- **Never try to bypass CAPTCHAs or bot defences** (DataDome, Cloudflare).
  Keep live probing minimal: defences escalate (an Indeed IP block, an
  Indeed "Verify you are human" flag after one headless load,
  SmartRecruiters CAPTCHAs). **Never load Indeed headless**, not even once.
- **Never commit `.env`, `profile.yaml` or `.autoapply_local/`.** They hold
  personal data and the session.
- **Never regenerate `AUTOAPPLY_ENCRYPTION_KEY`.** It decrypts the stored LLM
  key and session.
- **Don't add the original upstream author's name anywhere** except the
  LICENSE copyright line (the owner's request). That line must stay: the MIT
  License requires it.

## Working here
- Tests: `.venv/bin/python -m pytest -q` (hermetic; mongomock; no network).
  Add a regression test named after the live symptom for every bug found
  live.
- Real-site checks: `scripts/dry_run.py <url> --headless` (Indeed: without
  `--headless`). It fills the form and stops before Submit. Stop the loop
  first (the profile can only be open once).
- Browser modes: LinkedIn headless, Indeed always in a visible window, on one
  profile (`bot_loop._headless_for`, `BrowserManager.use_mode`).
- After changing runner-side code: `scripts/install_runner.py` restarts the
  agent.
- After changing the Telegram side: release to ai-digest
  ([docs/development.md](docs/development.md#releasing-to-ai-digest)).
- Mongo is reached from the loop thread only via `call_async`
  (run_coroutine_threadsafe). Don't use `asyncio.run` inside the loop.
- Settings: env `AUTOAPPLY_*`, with un-prefixed fallbacks. User settings come
  from `profile.yaml` via `scripts/seed_profile.py` (which overwrites;
  screening answers are kept), or from `/autoapply set` (reverted by a
  re-seed).
