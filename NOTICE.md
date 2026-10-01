# Notice and attribution

Parts of this project are derived from an MIT-licensed open-source project.
Its copyright notice is retained in [LICENSE](LICENSE), as the MIT License
requires of any copy containing substantial portions of the original.

## What came from the original

The job-search, scoring, document-generation and per-platform applier
foundations started as ports of the original's `bot/`, `core/` and `db/`
modules: the platform appliers (LinkedIn, Indeed, Greenhouse, Lever, Ashby,
Workday), the search engines, the scoring filter, the AI document engine,
the resume renderer and the data models.

## What is different here

The original is a local desktop/web application (Flask + SocketIO + SQLite,
a browser UI). This project is a different system built on that foundation:

- **Telegram-driven.** No web UI: everything is run, reviewed and answered
  from Telegram (`autoapply/telegram_bridge.py`), with per-job review prompts,
  token-bound buttons and tap-or-reply screening questions.
- **Split execution.** The browser loop runs on the owner's own machine
  (`scripts/runner.py`, a launchd agent) and takes commands through a shared
  MongoDB control document from a Telegram host that never runs a browser
  (`autoapply/control.py`).
- **MongoDB instead of SQLite and files.** Settings, the review queue,
  screening answers, locks and encrypted session state all live in Mongo.
- **Largely rewritten core.** The review queue, LinkedIn guest-API search,
  the LinkedIn Easy Apply flow (rebuilt against LinkedIn's 2026 dialog), the
  Indeed searcher, submit-safety rules (dry run, no retry after Submit,
  confirmation required), grounded-generation validators, scheduling and
  daily limits, and the resilience layer are new or substantially rewritten.
  See [docs/decisions.md](docs/decisions.md) for why.

Fresh git history: this repository does not carry the original's commit
history.
