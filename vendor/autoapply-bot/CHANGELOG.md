# Changelog

## Unreleased

- **Built-in Telegram host**: `scripts/install_runner.py --telegram` makes
  the runner poll Telegram (`autoapply/telegram_poll.py`), so the whole bot
  runs on one machine with no webhook or server. It refuses to take over a
  bot that has a webhook. `scripts/telegram_poll.py` runs it on its own, and
  `/autoapply help` lists the commands.
- **Linux**: a systemd user unit (`deploy/linux/autoapply-runner.service`).
- Setup docs: two Telegram options (polling / webhook, with `setWebhook`
  and secret-token verification), and a Linux section.
- Indeed-only window: the bot stays headless, and only the Indeed part of
  each run opens a visible Chrome window (same profile and sessions).
  Indeed no longer needs `headless off`.
- Indeed: back off for 6h after a "Verify you are human" challenge, with a
  Telegram notice. The Blocked page is reported clearly.
- Indeed Apply (smartapply) applier, rebuilt against the live form and
  verified by dry run up to the final Submit. It uploads the tailored CV and
  verifies it's the selected card, answers screener questions from saved
  answers (pick-one, pick-several, text, number, select), and waits for the
  single-page app's late step changes.
- Pick-several screening questions in Telegram (comma-separated replies).
- Cross-platform duplicate detection: near-identical roles at the same
  company are skipped, and similar ones get a warning in the review.
- CAPTCHA detection counts only a visible challenge (Google's invisible
  reCAPTCHA badge is ignored).

## 1.0.0 — 2026-10-02

First standalone release (fresh history). Previously developed inside the
owner's `ai-digest` service.

### Running it
- Telegram control with owner-only commands (`/autoapply start [N]
  [linkedin|indeed] | stop | status | pending | approve | skip | manual |
  retry | answers | config | set`) and per-review, token-bound buttons.
- Split execution: the job loop runs on the owner's Mac (launchd runner), and
  the Telegram host never runs a browser. The two sides use a Mongo control
  doc, a runner heartbeat and leases (one runner, one loop).

### Search and tailoring
- LinkedIn search via the guest API across all title × location pairs,
  newest first, with dedup before any request.
- Routing before tailoring: Easy Apply is auto-applied, and company-site
  hand-offs go to the manual list.
- Grounded resume and cover-letter generation, with validators, a retry and
  a fallback to your real resume.
- Review queue: the loop never blocks; `pending_review` → `approved` →
  `applied`, with a pending cap and a per-run cap.

### Applying
- Screening questions asked in Telegram (buttons or replies), saved per
  question and reused, with automatic re-queue.
- LinkedIn Easy Apply against the 2026 dialog: the tailored resume is
  uploaded and verified, the phone is set from the profile, and "follow
  company" is unticked.
- Submit safety: dry runs, no retry after Submit, and success only on the
  site's confirmation (with a job-page fallback).

### Limits and reliability
- Daily limit on the local day (rebuilt from the database, live-adjustable)
  and active hours.
- Resilience: cycle backoff, per-job isolation, browser relaunch, LinkedIn
  session checks with a Telegram notice on expiry.
- Indeed search (headed only).
- Appliers for Greenhouse, Lever, Ashby and Workday exist but are disabled
  by default (`auto_apply_platforms`).
