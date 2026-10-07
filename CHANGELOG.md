# Changelog

## Unreleased

- **Indeed is on hold**: it isn't contacted by default (`enabled_platforms`
  defaults to `[linkedin]`), because Indeed refuses the bot's browser with a
  "Verify you are human" check. The README, configuration docs and
  decisions.md say so.
- `scripts/login.py indeed --verify`: opens Indeed in the bot's profile so
  you can pass a "Verify you are human" check yourself (the bot never clicks
  it). The Telegram challenge notice points to it. Finding: Indeed currently
  refuses the bot's browser even when a person ticks the box (see
  decisions.md), so Indeed is on hold.
- **LinkedIn "Date posted" filter**: `/autoapply set posted day|week|month|any`
  (or `search.posted_within` in `profile.yaml`) limits LinkedIn searches to
  jobs posted in the last 24 hours, week or month. Shown in `/autoapply config`.
- **Unconfirmed LinkedIn applications are re-checked**, read-only, at the
  start of each cycle (up to 3 a cycle, the last 7 days). The ones LinkedIn's
  job page shows as submitted become `applied`, with a Telegram notice. The
  job-page fallback right after Submit now retries a timed-out reload once.
  Three real submissions (#38, #41, #59) had needed checking by hand.
- **Cover-letter fact check**: a second LLM pass lists claims about you that
  the resume doesn't support. Any claim rejects the draft (one retry with
  the claims named), and the check fails closed. The prompt forbids padding
  such as invented practices or "mentoring" claims, and keeps each role's
  own verbs. Flagged sentences are cut out first, and the trimmed letter is
  kept if it passes every check again. Only otherwise is it regenerated.
- **The resume is sent as-is; only the cover letter is written per job.**
  Resume tailoring is removed (`RESUME_PROMPT`, `validate_resume`,
  `resume_renderer.py`, the `resume_versions` collection and the `reportlab`
  dependency are gone). `ai_engine.generate_cover_letter` writes the cover
  letter from the job description, grounded in your resume's text and
  validated as before. The review message names the resume PDF instead of
  attaching it to every review. See docs/decisions.md, "Base resume as-is".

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
