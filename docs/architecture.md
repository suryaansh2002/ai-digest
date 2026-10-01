# Architecture

## Components

```
                ┌──────────────────────── MongoDB (one database) ────────────────────────┐
                │ config · applications · screening_answers · screening_questions ·      │
                │ control (loop_control, runner) · locks · feed_events · resume_versions │
                │ GridFS: tailored_resumes · profile_files · sessions · apply_screenshots │
                └───────▲──────────────────────────────────────────────────▲─────────────┘
                        │ commands, decisions, answers                     │ poll 3s, heartbeat
   Telegram ◀──▶  Telegram host                                       Mac: scripts/runner.py
                  autoapply.telegram_bridge                            autoapply.control.run_runner
                  (never runs a browser)                                └─ autoapply.bot_loop (thread)
                                                                          ├ search/ (LinkedIn, Indeed)
                                                                          ├ filter.py, screening.py
                                                                          ├ ai_engine.py + resume_renderer.py
                                                                          └ apply/ (Playwright)
                        ▲ notifications go straight from the Mac to Telegram (autoapply.telegram)
```

- **`telegram_bridge`**, on the host: commands, button taps, typed answers.
  It only reads and writes Mongo, plus `autoapply.control` requests.
- **`control.run_runner`**, on the Mac:
  - polls the `loop_control` doc;
  - starts and stops `bot_loop` and relays wake-ups and login decisions;
  - writes a `runner` heartbeat (stale after 45s = "offline");
  - holds a **runner lease** (`locks/runner`, 30s), so only one runner acts;
    others stand by.
- **`bot_loop.run_bot`**, a worker thread in the runner process.
  - Mongo is reached through `call_async`: `run_coroutine_threadsafe` onto
    the runner's event loop, bounded at 45s.
  - It takes a **loop lease** (`locks/bot_loop`, 10 min, renewed), so there's
    only ever one loop, across machines.

## A run, step by step

1. `/autoapply start 5 linkedin`: the bridge sets `loop_control.desired =
   running`, increments `run_seq`, and stores `overrides`.
2. The runner sees it, starts `bot_loop` with the overrides, and holds
   `caffeinate`.
3. **Cycle** (`_run_cycle`):
   1. **Apply queued approvals first** (`_process_queue`).
   2. **Search**. For each title × location (rotating start, ≤3 pages, ≤10
      new each), the searcher yields only **unseen** jobs: `is_seen` checks
      Mongo and the run's skip set before any job page is fetched.
   3. **Score** (`filter.score_job`). A failure is skipped for the rest of
      the run.
   4. **Route** (`_resolve_apply_target`, inspection only):
      - LinkedIn Easy Apply goes to `linkedin`;
      - "Apply on company website" is unwrapped and classified by host
        (`detect_ats`);
      - closed postings are recorded as `closed`;
      - anything not in `auto_apply_platforms` is recorded as
        `manual_required`, with no LLM spend.
   5. **Tailor** (`ai_engine.generate_documents`), with validators and one
      retry, falling back to your base resume.
   6. **Queue**: an application doc with `status=pending_review` and a random
      `review_token`. A REVIEW message goes out with the PDF, and the tailored
      PDF is also stored in GridFS.
   7. Loop to the next job, applying any approvals that arrived meanwhile.
4. **Idle** between cycles (`search_interval_seconds`). The browser is
   **closed**, and the loop wakes every minute, or immediately on a
   `wake_seq` change, to apply approvals.
5. `/autoapply stop` sets `desired = stopped`. The runner stops the loop
   within seconds and releases `caffeinate` and the loop lease.

Failures never end the loop:

- A failed cycle backs off 30s → 5 min and retries.
- One bad job is logged (`JOB_ERROR`) and skipped.
- A dead browser is relaunched (`_healthy_page`).

## Application lifecycle

```
pending_review ──Approve──▶ approved ──claim──▶ applying ──▶ applied        (confirmed)
      │                         ▲                    ├──▶ unconfirmed    (Submit clicked, no confirmation: never retried)
      └──Skip──▶ skipped        │                    ├──▶ needs_answers ──all answered──┘ (auto re-queue)
                                │                    ├──▶ login_required ──/retry──┘
                                └──/retry────────────├──▶ error ──/retry──┘
                                                     ├──▶ manual_required
                                                     └──▶ closed
recorded at routing: manual_required · closed
```

- Decisions are atomic (`find_one_and_update` on `review_token` +
  `pending_review`), so a double tap or a stale button can't act twice.
- `claim_next_approved` takes the oldest approval atomically (`applying`).
  When the LinkedIn session is known to be expired, LinkedIn items are
  excluded, so they wait instead of failing.
- On loop start, any leftover `applying` becomes `unconfirmed`
  (`recover_interrupted`). It may have been submitted, so it's never
  re-queued.
- The daily count is `applied` + `unconfirmed` with `submitted_at` ≥ local
  midnight (`count_applied_since`).

## Submit safety (`apply/base.py`)

Every applier's last click goes through `_final_submit`:

- **dry run**: return before clicking;
- otherwise: set `_submit_clicked = True` **before** `click()`, then click.

After that the only outcomes are `_after_submit(confirmed)`:

- success (the site's confirmation text or URL);
- a form error;
- `submit_clicked` (unconfirmed).

`BaseApplier.apply()` retries **only** failures before the Submit click, never
`submit_clicked`, `dry_run`, `login_required`, `needs_answers` or `closed`.
`_wait_for_confirmation` retries through post-submit re-renders; only a
timeout means "not confirmed".

## Screening questions (`screening.py`)

The LinkedIn applier fills fields from `find_answer(label, answers, profile)`:

1. an exact normalized question;
2. otherwise the longest contained keyword;
3. otherwise an **exact** profile label (City / Country / Postal Code).

A required field that's still empty when Next is pressed (the page doesn't
advance) becomes `needs_answers=[{text, kind, options}]`.
`request_answers` then upserts `screening_questions` (id = sha1 of the key),
sends one prompt each, and records `question_keys` on the application:

- choice/select questions with ≤12 options get buttons `aa_q:<qid>:<i>`;
- everything else gets a force-reply prompt, whose `prompt_message_id` is
  stored.

`telegram_bridge` saves the answer from a tap (`handle_callback`) or a reply
(`handle_reply`, matched by `prompt_message_id`). Then
`requeue_answered_applications` moves any app whose questions are all
acceptably answered back to `approved`. If a saved answer was rejected by a
form, it's stored as `rejected` on the question, and the app won't re-queue
on that same answer.

## Control protocol (`control.py`)

`control` collection:

| Doc | Fields | Writer → reader |
|---|---|---|
| `loop_control` | `desired` (`running`/`stopped`), `run_seq`, `overrides`, `wake_seq`, `login_seq`, `login_decision` | bridge → runner |
| `runner` | `host`, `last_seen`, `loop_running`, `state` (bot_state snapshot) | runner → bridge (`/status`) |

The runner remembers the `run_seq` it started:

- `desired=running` with a **new** `run_seq` starts a run, so a pending start
  is resumed after a reboot;
- the **same** `run_seq` with the loop not running means it ended by itself,
  so `desired` is set back to `stopped` instead of restarting in a loop.

`wake_seq` and `login_seq` increments are relayed to the in-process
`bot_state`. Values from before the runner started aren't replayed.

## Sessions and files

- **The browser** is a Playwright persistent context at
  `.autoapply_local/profile/browser_profile`. It uses system Chrome when
  visible and bundled Chromium when headless. Stealth patches are on.
  Headless runs use low-memory flags and block images, media and fonts.
- **The LinkedIn session** is `li_at` in that profile.
  - `_check_linkedin_session` visits `/feed/` at the start of each cycle.
    Logged out → a Telegram notice, and LinkedIn applies wait in the queue.
  - `scripts/login.py` signs in (headed) and uploads the encrypted cookies to
    GridFS `sessions`.
  - `BrowserManager` only **fills a missing** session from that upload and
    never overwrites a live one.
- **Files**: the experience text and base resume are uploaded by the seed
  (`profile_files`), tailored resumes per application (`tailored_resumes`).
  Both are restored when missing locally (`restore_profile_files`,
  `_resume_for`).

## HTTP API (optional)

`autoapply.main:app` (FastAPI) exposes read-only `/api/applications`,
`/api/analytics/*` and `/api/feed`, behind `Authorization: Bearer
$AUTOAPPLY_API_KEY`. Without that key, it returns 503.
