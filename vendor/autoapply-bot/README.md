# AutoApply

A job-application bot you run from Telegram. It searches LinkedIn (and
Indeed, currently on hold) for roles that match your targets, writes a cover letter for each job
from its description, **grounded only in your real resume**, sends each one
to you for review, and submits it with your resume (as-is, never rewritten)
through LinkedIn Easy Apply or Indeed Apply once you approve. It asks you for
any screening question it doesn't have an answer to, so it never guesses.

```
 You (Telegram)                  Telegram side                        Your Mac
 ───────────────                 ─────────────                        ──────────────────────────
                                 polled by the runner (simplest),
                                 or a webhook host (e.g. Render)
 /autoapply start 5 linkedin ──▶ telegram_bridge ──writes──▶ MongoDB ◀──polls── runner (launchd)
                                                    (control,          │
 Review: Approve / Skip   ◀────────────── messages ────────────────────┤  bot_loop
 "Years of Python?" → 4   ──▶ telegram_bridge ──▶ MongoDB ──wake──────▶│   ├ search LinkedIn (headless)
 "Applied to … ✓"         ◀────────────── messages ────────────────────┘   │  + Indeed (Chrome window)
                                                                           ├ cover letter (LLM)
                                                                           └ apply (Playwright)
```

The browser work runs on **your own machine**, not in the cloud. On a cloud
instance headless Chromium was measured running out of memory in 512 MB, and
LinkedIn revokes a session that suddenly appears on a datacenter IP or a
different device. The Telegram side needs no browser. The simplest setup
runs it inside the runner too (it polls Telegram), so the whole bot is one
Mac plus a MongoDB database. It can also be a webhook on any host.

## What it does

- **Searches** LinkedIn's public job listings (Easy Apply postings by
  default) and Indeed for every title × location you set, newest first. It
  skips jobs it has already seen without even loading them, and remembers
  filtered ones for the run.
- **Filters and scores**: location is a hard requirement, the company
  blacklist uses whole-word matching (so "ST Engineering" never blocks "East
  Engineering"), and titles are matched.
- **Skips duplicates**: the same role at the same company, already applied
  to or waiting (often the same job on both LinkedIn and Indeed), is skipped
  before any LLM call. A merely similar one is still reviewed, with a warning
  naming the earlier application.
- **Routes before spending anything**: it opens each job to see how it
  actually takes applications. LinkedIn Easy Apply and Indeed Apply are
  auto-applied. Anything else (Workday, company career sites,
  SmartRecruiters…) goes to your apply-by-hand list with the real link.
- **Sends your resume as-is.** It is never rewritten: employers get the PDF
  you seeded, for every job.
- **Writes a cover letter** per job with an LLM (Groq by default) from the
  job description, then **validates** it: no placeholder text, no number or
  "X years" claim that isn't in your real resume, and a second LLM pass
  fact-checks every claim about you against your resume (invented
  responsibilities, seniority or "mentored juniors"-style padding are
  rejected). A draft that fails gets one retry with the reasons, then is
  dropped (or replaced by your template) rather than sent.
- **Asks you to review** each job in Telegram, with the cover letter and the
  name of the resume that will go out. The bot keeps searching while reviews
  wait.
- **Applies** after you approve: your contact details, your resume (uploaded
  and verified as the selected one), the cover letter, and saved answers to
  screening questions. It unticks "follow company" and submits.
- **Asks the questions it can't answer**, one Telegram message each: tap an
  option, reply with a number or text, or list several options for a
  pick-several question. Answers are saved per question and reused, so the
  same question is asked only once, ever.
- **Confirms** every submission: it only counts as applied when the site
  confirms it. That's LinkedIn's "application sent" (or "Application
  submitted" on the job page), or Indeed's "Your application has been
  submitted".

## Safety rules (by design)

- **Nothing is submitted without your approval** (in `review`/`watch` mode).
  Review buttons are tied to one job: a stale button from an old message can't
  approve a different one.
- **Never guesses** a screening answer, a salary, a number of years or your
  work authorisation.
- **Never submits twice**: nothing is retried after the Submit click. If no
  confirmation appears, the application is marked `unconfirmed` for you to
  check, never resubmitted.
- **Never sends an old resume**: if your resume can't be attached and
  confirmed selected, it stops rather than let the site's stored one go out.
- **Daily limit and active hours**, counted on your local day and rebuilt from
  the database (a restart can't reset them).
- **Owner-only**: every command and button checks your Telegram id. If that
  isn't configured, nobody can use them.
- **Dry-run mode** fills a real form and stops before Submit
  (`scripts/dry_run.py`).

## Quick start

Full guide: **[docs/setup.md](docs/setup.md)**. In short, on your Mac:

```bash
git clone <this repo> autoapply-bot && cd autoapply-bot
python3.11 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m playwright install chromium
cp .env.example .env              # Mongo URL, encryption key, Telegram bot token + your id, Groq key
cp profile.example.yaml profile.yaml   # your details, resume path, targets, limits
.venv/bin/python scripts/seed_profile.py        # load settings + import your resume
.venv/bin/python scripts/login.py linkedin      # sign in once (email, not Google)
.venv/bin/python scripts/login.py indeed        # same, for Indeed (optional)
.venv/bin/python scripts/install_runner.py --telegram   # runner + Telegram, started at login (launchd)
```

`--telegram` makes the runner serve your bot by polling Telegram, so there's
no server or webhook to set up. Use a bot of its own. (Already serving the
bot from another app? Skip `--telegram` and use a
[webhook host](docs/setup.md#6-telegram-host-webhook--optional) instead.)
Linux: [systemd unit](docs/setup.md#linux-systemd). Then message your bot:

```
/autoapply status          → "Mac runner: 🟢 online"
/autoapply start 1 linkedin
```

## Everyday use

| You want to | Send |
|---|---|
| A test run of 5 jobs | `/autoapply start 5 linkedin` |
| Run with no cap | `/autoapply start` |
| Check it | `/autoapply status` · `/autoapply config` |
| Stop | `/autoapply stop` |
| Reviews waiting / approve a lost one | `/autoapply pending` · `/autoapply approve 12` |
| Jobs to apply to by hand | `/autoapply manual` |
| A cover letter for one of those / mark it applied | `/autoapply letter 12` · `/autoapply done 12` |
| Change a setting | `/autoapply set per_day 5` (send `/autoapply set` for the list) |

All commands and buttons: **[docs/telegram.md](docs/telegram.md)**.

## Platforms

| Platform | Search | Auto-apply | Notes |
|---|---|---|---|
| LinkedIn | ✅ public job listings | ✅ Easy Apply | Verified live (real applications submitted). Runs headless. |
| Indeed | ⏸ **on hold** | ⏸ built, dry-run verified | **Not working at the moment.** Indeed's Cloudflare shows the bot's browser a "Verify you are human" check that keeps coming back even when you tick it yourself, while a normal Chrome loads fine. The bot doesn't defeat such checks, so Indeed is off by default. The applier is finished and dry-run verified up to the final Submit; re-test with `scripts/login.py indeed --verify`, and if it clears, `/autoapply set platforms linkedin, indeed`. Details: [decisions.md](docs/decisions.md#indeed). |
| Greenhouse, Lever, Ashby, Workday | — (reached via hand-offs) | 🔒 off by default | Appliers exist, but `auto_apply_platforms` limits submitting to LinkedIn/Indeed for now. |
| SmartRecruiters, Oracle, Taleo, company sites | — | ❌ | Recorded for applying by hand (`/autoapply manual`). |

## Documentation

| | |
|---|---|
| [docs/setup.md](docs/setup.md) | Installing the runner (macOS / Linux), Telegram (polling or webhook), first run |
| [docs/telegram.md](docs/telegram.md) | Every command, button and flow |
| [docs/configuration.md](docs/configuration.md) | Environment variables, `profile.yaml`, live settings |
| [docs/architecture.md](docs/architecture.md) | Components, the review queue, the control protocol, data model |
| [docs/operations.md](docs/operations.md) | Runbook: logs, the runner, LinkedIn sessions, troubleshooting |
| [docs/development.md](docs/development.md) | Tests, dry runs, adding an applier, releasing |
| [docs/decisions.md](docs/decisions.md) | Why it's built this way — measurements and lessons |
| [CHANGELOG.md](CHANGELOG.md) | Release notes |

## Repository layout

```
autoapply/            the package
  bot_loop.py         the job loop: search → route → cover letter → queue → apply
  control.py          remote control (Mongo control doc) + the runner
  telegram_bridge.py  /autoapply commands, buttons, typed answers
  telegram_poll.py    Telegram by long polling (the built-in host)
  telegram.py         minimal Telegram Bot API client
  dedup.py            cross-platform duplicate detection
  screening.py        screening questions: matching answers, asking you
  apply/              per-platform appliers (+ base.py: submit-safety rules)
  search/             LinkedIn (guest API) and Indeed searchers
  ai_engine.py        cover letter (LLM) + validators
  filter.py           scoring / blacklist / ATS detection
  db.py               MongoDB data layer           schedule.py  local day + active hours
  browser.py          Playwright persistent profile  session_store.py  GridFS blobs
scripts/              runner, install_runner, telegram_poll, login, seed_profile, dry_run, search_preview
deploy/linux/         systemd user unit for the runner
tests/                pytest suite (mongomock; no network)
docs/                 documentation
```

## Limitations

- **Your Mac must be awake** for runs. With the lid closed, runs pause and
  pick up again when it wakes. `/autoapply status` shows when the runner is
  offline.
- **LinkedIn prohibits automated tools** in its user agreement. Keep the
  volume low (the default is 3/day) and review what's sent; your account
  carries the risk.
- **Most jobs aren't Easy Apply**: roughly 60% of results go to company sites
  and land on the apply-by-hand list.
- **A LinkedIn re-login needs you**: when the session expires you get a
  Telegram message, then run `scripts/login.py linkedin` on the Mac.
- **Indeed opens a Chrome window** on the Mac for its part of each run
  (search, and applying approved Indeed jobs). Indeed blocks headless
  browsers. Drop it with `/autoapply set platforms linkedin` to never see a
  window.
- **Indeed's bot defence can flag your network** ("Verify you are human").
  The bot never solves it: it tells you, leaves Indeed alone for 6 hours,
  and carries on with LinkedIn.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
