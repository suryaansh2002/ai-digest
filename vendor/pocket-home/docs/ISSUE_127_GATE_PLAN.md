# Issue #127: a reliable, cheaper local gate (design for review)

Issue: [#127](https://github.com/suryaansh2002/pocket-home/issues/127)

Branch: `feature/127-reliable-gate`, from main `5a2d2e0`+ (2026-11-14). **Design only until the open questions at
the end are answered.** Hosted CI stays off; nothing here weakens what is checked.

## Baseline (from the local receipts)

- 56 receipts in `frontend/test-results/pre-pr/`; of the 16 **full** runs only **5 passed the first time**.
- A clean full run takes about **30 minutes**: the two browser stages are about 12.5 minutes each (25 of the 30);
  the backend and database stages together are about 7; everything else is under 2.
- A failing run usually stops at the Chromium stage after about **19 minutes**, so each failure costs most of a run
  and leaves the later stages untried.
- Since the receipts, three more things were learned the hard way: (1) static errors are found one stage at a time,
  so #126 needed three separate runs to clear three small lint-type failures; (2) a laptop that sleeps mid-run makes
  Playwright's wall clock report hours against minutes on the gate's own monotonic clock and produces up to 19
  unrelated timeouts (the gate cannot currently tell this from real failures); (3) a failing run shows only the
  last 10,000 characters of one log, so which journeys failed has to be dug out by hand.

## First slice (this PR)

### 1. All the cheap static stages run together

`format:check`, `lint`, `typecheck`, `catalog:check`, `audio:check`, `objects:check`, `browser discovery`, backend
lint and format, art lint and format run **even if one fails**, and the gate then stops **before** the heavy stages,
printing every failure together. The expensive stages (coverage, build, database, browsers) still stop at the first
failure as today. The exit code is non-zero, the receipt lists each failed static stage, and `--resume` works as
before.

### 2. Say when the machine slept

Every stage records its wall-clock and monotonic duration. A gap of more than a minute means the machine was
suspended: the stage is marked `slept_seconds` and, if it failed, the failure is reported as **inconclusive: the
machine slept for about N minutes, rerun with --resume** (a distinct exit code, 75), not as a test failure. On macOS
the gate also holds the machine awake for its own lifetime (`caffeinate -dimsu -w <pid>`), which does nothing if the
laptop is on battery with the lid closed, so the detection stays. No battery prompts or warnings (that is the
owner's to manage).

### 3. Name the failures

When a stage fails, parse its log for failing journeys and tests (Playwright's numbered list and its trailing
summary, pytest's `FAILED` lines, vitest's `FAIL` lines) and put them in `report.json` under the stage as
`failed_tests`, and print them as a short list at the end instead of only the last 10,000 characters of a log.

### 4. Reuse the backend and database stages across commits when their inputs are identical

`--resume` only reuses stages from the **same commit**. Most frontend-only PRs leave `backend/` untouched, yet re-run
about 7 minutes of database stages on every new commit. Each of those stages declares its inputs (`backend/`,
`frontend/scripts/`, `frontend/package.json`, `scripts/`), the receipt records the git tree ids of those paths, and a
stage is reused when an **earlier passing receipt has the same ids for the same stage and command**, with the
receipt naming the commit it came from. Frontend static stages and both browser engines are never reused across
commits (their inputs are the whole app). Reuse can be turned off with `--no-reuse`.

### Tests

Unit tests for the gate runner (`backend/tests/test_pre_pr_runner.py`): static failures are all reported and the
heavy stages are not started; the sleep detector (a wall-clock jump marks a stage and a failed one becomes exit 75;
no jump changes nothing); the failure parsers (Playwright, pytest, vitest, nothing to parse); input fingerprints
(same tree reuses, a changed file or a different command does not, a failed or docs-only receipt never reuses,
`--no-reuse`). `docs/TESTING.md` is updated.

## Later phases (not in this PR, each its own review)

- **Classify a failure**: rerun just the failing journeys a few times and record "every time" versus "sometimes".
- **Settled-state helpers** for the journeys (canvas laid out, furniture session ready, presence synced, realtime
  joined) and a check for new fixed sleeps.
- **Seed the pet simulation and the clock** in browser runs.
- **Fix the host-port startup race at its cause** (reserve ports without a gap) for every disposable stack.
- **Order and parallelism**: the most failure-prone journeys first; the two browser engines side by side if the
  machine allows.

## Decisions (2026-11-14, from the user)

1. Reuse across commits is **on by default** (`--no-reuse` turns it off).
2. A machine that slept exits **75** (inconclusive), never as a pass.
3. The later phases were also approved to do.

## What was built

- **First slice:** the cheap static stages all run together; failing tests are named; a sleeping machine is flagged
  (exit 75) and `caffeinate` holds it awake; backend and database stages are reused across commits when their git
  tree ids are identical.
- **Second phase:** failing browser journeys are classified by rerunning them; disposable stacks start more reliably
  (ports below the OS range and bound on every interface, five retries with growing pauses, a wait for teardown); a
  canary set of the journeys that fail most runs first in both engines; shared settled-state waits plus a test that
  rejects new fixed sleeps; the pet simulation is seeded in browser runs (development server only).
- **Deliberately not built:** the two browser engines side by side, and a fake clock. Both would trade reliability
  for speed, which is the opposite of this issue. They can be revisited with measurements from the receipts these
  changes now record.

## How to tell it worked

The receipts now carry `inputs`, `reused`, `slept_seconds`, `failed_tests` and `classification`, so the first-run pass
rate, the time per stage and the kind of every failure can be read back from `frontend/test-results/pre-pr/`.
