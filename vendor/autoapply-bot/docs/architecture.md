# Architecture

## Components

```
                ┌──────────────────────── MongoDB (one database) ────────────────────────┐
                │ config · applications · screening_answers · screening_questions ·      │
                │ control (loop_control, runner) · locks · feed_events                   │
                │ GridFS: tailored_resumes · profile_files · sessions · apply_screenshots │
                └───────▲──────────────────────────────────────────────────▲─────────────┘
                        │ commands, decisions, answers                     │ poll 3s, heartbeat
   Telegram ◀──▶  Telegram side: autoapply.telegram_bridge            Mac: scripts/runner.py
                  via telegram_poll (in the runner,                    autoapply.control.run_runner
                  --telegram) or a webhook host                         └─ autoapply.bot_loop (thread)
                  (never runs a browser)
                                                                          ├ search/ (LinkedIn, Indeed)
                                                                          ├ filter.py, screening.py
                                                                          ├ ai_engine.py (cover letter)
                                                                          └ apply/ (Playwright)
                        ▲ notifications go straight from the Mac to Telegram (autoapply.telegram)
```

- **`telegram_bridge`**: commands, button taps, typed answers. It only reads
  and writes Mongo, plus `autoapply.control` requests. Updates reach it in
  one of two ways:
  - **`telegram_poll`** (`runner.py --telegram`, or `scripts/telegram_poll.py`
    on its own): long-polls `getUpdates` and routes each update
    (`dispatch`). It refuses to start on a bot that has a webhook. The offset
    advances before handling, so a crashing update isn't refetched. Network
    errors and 409 conflicts back off.
  - **a webhook host**: any app that receives the bot's webhook and calls
    the same three functions, or just `telegram_poll.dispatch`.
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
   2. **Search**, platform by platform, each in its own browser mode
      (`_headless_for`; see [Browser modes](#browser-modes)). For each title ×
      location (rotating start, ≤3 pages, ≤10 new each), the searcher yields
      only **unseen** jobs: `is_seen` checks Mongo and the run's skip set
      before any job page is fetched. LinkedIn is asked for Easy Apply
      postings only (`easy_apply_only`), and since results are newest first,
      a page that is entirely already seen ends that query's paging.
   3. **Score** (`filter.score_job`). A failure is skipped for the rest of
      the run.
   4. **Duplicate check** (`dedup.best_match`): the new job against active
      applications at the same company (normalized names, Jaccard title
      overlap). ≥ 0.8 is recorded as `duplicate` and skipped; ≥ 0.4 is
      reviewed with a warning naming the earlier one.
   5. **Route** (`_resolve_apply_target`, inspection only):
      - LinkedIn Easy Apply goes to `linkedin`;
      - Indeed's own "Apply now" (smartapply) goes to `indeed`;
      - "Apply on company website" is unwrapped and classified by host
        (`detect_ats`);
      - closed postings are recorded as `closed`;
      - anything not in `auto_apply_platforms` is recorded as
        `manual_required`, with no LLM spend.
   6. **Cover letter** (`ai_engine.generate_cover_letter`), written from the
      job description and grounded in your resume's text. Checks: the
      mechanical validators (placeholders, numbers, "N years"), then an LLM
      fact check (`unsupported_claims`) that lists claims about you the
      resume doesn't support, failing closed. One retry with the reasons; a
      rejected letter is dropped (or replaced by your template). If the LLM
      provider itself fails (429, 5xx, network), the job is neither queued
      nor recorded (`RETRY_LATER`) and comes back next cycle. The resume is
      your own PDF, unchanged (`_base_resume`).
   7. **Queue**: an application doc with `status=pending_review` and a random
      `review_token`. A REVIEW message goes out with the cover letter, and
      the resume PDF is also stored in GridFS.
   8. Loop to the next job, applying any approvals that arrived meanwhile.
   9. **Leftover Indeed approvals** (approved while the browser was
      headless) are applied in the Indeed window (`_apply_waiting_indeed`).
4. **Idle** between cycles (`search_interval_seconds`). The browser is
   **closed**, and the loop wakes every minute, or immediately on a
   `wake_seq` change, to apply approvals. It opens a window for an Indeed
   approval, a headless browser for anything else, and nothing when nothing
   is approved.
5. `/autoapply stop` sets `desired = stopped`. The runner stops the loop
   within seconds and releases `caffeinate` and the loop lease.

Failures never end the loop:

- A failed cycle backs off 30s → 5 min and retries. The startup steps
  (recovering interrupted applications, the first browser launch) are inside
  that retry too.
- One bad job is logged (`JOB_ERROR`) and skipped.
- A dead browser is relaunched (`_healthy_page`).
- Recording an outcome after a Submit (`_finish_with_retry`) is retried three
  times; the day's count is incremented in memory first and the Telegram
  notice goes out regardless.
- The loop lease is renewed between applications as well as between jobs.
- The runner itself: `connect_with_retry` waits for Mongo with back-off at
  startup, and a failed poll logs one traceback per outage.

## Application lifecycle

```
pending_review ──Approve──▶ approved ──claim──▶ applying ──▶ applied        (confirmed)
      │                         ▲                    ├──▶ unconfirmed    (Submit clicked, no confirmation: never retried)
      └──Skip──▶ skipped        │                    ├──▶ needs_answers ──all answered──┘ (auto re-queue)
                                │                    ├──▶ login_required ──/retry──┘
                                └──/retry────────────├──▶ error ──/retry──┘
                                                     ├──▶ manual_required ──/done──▶ applied_manually
                                                     └──▶ closed
recorded at routing: manual_required (with the description, for /letter) · closed · duplicate
```

- Decisions are atomic (`find_one_and_update` on `review_token` +
  `pending_review`), so a double tap or a stale button can't act twice.
- `claim_next_approved` takes the oldest approval atomically (`applying`),
  minus the targets that must wait (`_unappliable_targets`):
  - LinkedIn, while its session is known to be expired;
  - Indeed in a headless browser (it's applied in the Indeed window instead),
    and while Indeed is backing off after a challenge page.
- The gap between two applications is slept **before** the next one is
  claimed, so a stop or a kill during the gap leaves it `approved`.
- At the start of every cycle, any leftover `applying` becomes `unconfirmed`
  (`recover_interrupted`): a kill mid-apply, or an outcome write that failed
  after a Submit. It may have been submitted, so it's never re-queued, and it
  counts toward the day.
- The daily count is `applied` + `unconfirmed` with `submitted_at` ≥ local
  midnight (`count_applied_since`), re-read before every application; a
  failed count means the limit is reached (fail closed).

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

The LinkedIn and Indeed appliers fill fields from `find_answer(label,
answers, profile)`:

1. an exact normalized question;
2. otherwise the longest contained keyword;
3. otherwise an **exact** profile label (City / Country / Postal Code).

A required question without an answer becomes `needs_answers=[{text, kind,
options}]`, and the application stops without submitting. LinkedIn detects
it when Next doesn't advance. Indeed's questions are read before Continue
(`fieldset[name^="q_"]`). `kind` is `text`, `number`, `choice`, `select` or
`multi` (Indeed checkboxes). A saved answer is matched to the options by an
exact label or a unique prefix, and an ambiguous one is asked, not guessed.
`request_answers` then upserts `screening_questions` (id = sha1 of the key),
sends one prompt each, and records `question_keys` on the application:

- choice/select/multi questions with ≤12 options get buttons
  `aa_q:<qid>:<i>`. For `multi`, a reply can list several, comma-separated;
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

## Browser modes

One persistent profile, two modes (`BrowserManager.use_mode`):

- **Headless** (bundled Chromium, low-memory flags, images/media/fonts
  blocked): LinkedIn search and apply when `headless` is on (the default).
- **Visible window** (system Chrome): always for Indeed, which blocks every
  headless browser on search and on its application form. Also for
  everything when `headless` is off or in `watch` mode.

Chrome can't open one profile twice, so a switch closes the running browser
and launches the other mode on the next `get_page()`. Measured live: 5–7s,
with the sessions intact. `_run_cycle` switches per searcher;
`_process_queue(…, headless=)` applies only what the current mode can.

**Indeed challenge back-off**: when an Indeed results page is a Cloudflare
challenge ("Verify you are human"), `IndeedSearcher.challenged` is set. The
loop then sends one notice and leaves Indeed alone for
`INDEED_CHALLENGE_BACKOFF_SECONDS` (6h), both searches and applications.
The deadline lives in the runner process (`bot_state.indeed_backoff_until`).

## Sessions and files

- **The browser** is a Playwright persistent context at
  `.autoapply_local/profile/browser_profile` (see [Browser modes](#browser-modes)).
  Stealth patches are on.
- **The LinkedIn session** is `li_at` in that profile.
  - `_check_linkedin_session` visits `/feed/` at the start of each cycle.
    Logged out → a Telegram notice, and LinkedIn applies wait in the queue.
  - `scripts/login.py` signs in (headed) and uploads the encrypted cookies to
    GridFS `sessions`.
  - `BrowserManager` only **fills a missing** session from that upload and
    never overwrites a live one.
- **The Indeed session** is in the same profile (`scripts/login.py indeed`).
  A signed-out Indeed form ("Sign In | Indeed Accounts") is detected and
  reported as `login_required`; the sign-in form is never filled.
- **Files**: the experience text and resume are uploaded by the seed
  (`profile_files`), and the PDF each review was made with per application
  (`tailored_resumes`, a name kept from when resumes were rewritten).
  Both are restored when missing locally (`restore_profile_files`,
  `_resume_for`).

## HTTP API (optional)

`autoapply.main:app` (FastAPI) exposes read-only `/api/applications`,
`/api/analytics/*` and `/api/feed`, behind `Authorization: Bearer
$AUTOAPPLY_API_KEY`. Without that key, it returns 503.
