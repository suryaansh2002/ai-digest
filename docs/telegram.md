# Telegram reference

Everything is driven from Telegram. Only the owner's account
(`AUTOAPPLY_OWNER_CHAT_ID`) can use any of it; anyone else gets "Unknown
command", and button taps from others are ignored.

## Commands

| Command | What it does |
|---|---|
| `/autoapply status` | Loop running or stopped, **Mac runner online/offline**, application counts by status, reviews waiting, queued approvals, today's submissions against the daily limit (flagged when reached), and when the loop last ran, in your time zone. |
| `/autoapply start` | Start a run with the saved settings. Searching repeats every cycle (30 min) until you stop it. |
| `/autoapply start 5` | Queue at most 5 jobs this run, then stop searching. Approvals are still applied. 1–50. |
| `/autoapply start 5 linkedin` | Same, LinkedIn only (`indeed` also allowed; Indeed opens a Chrome window on the Mac). Run options aren't saved. |
| `/autoapply stop` | Stop within a few seconds. Pending reviews are kept and can still be answered later. |
| `/autoapply pause` / `resume` | Hold applying without stopping the loop. |
| `/autoapply pending` | Re-sends every waiting review with **working** Approve/Skip buttons (if an original message was lost). |
| `/autoapply approve 12` / `skip 12` | Decide a review by its number (`#12`). |
| `/autoapply manual` | Jobs to apply to by hand (company sites, unsupported ATSs), with links, score, location and the reason. |
| `/autoapply done 12` | You applied to `#12` from the manual list by hand. It leaves the list and counts as active, so a similar role at that company is flagged as a duplicate. It doesn't use up the daily limit (not a bot submission). |
| `/autoapply letter 12` | Writes a cover letter for `#12` from the manual list, from its stored job description, grounded and checked like every other letter (about a minute). Jobs recorded before descriptions were kept can't get one. |
| `/autoapply retry 12` | Re-queue an application that ended `login_required`, `error` or `needs_answers`. **Never** an `unconfirmed` one, which may already have been sent. |
| `/autoapply answers` | Your saved screening answers. |
| `/autoapply answer sponsorship=No` | Save a keyword answer, used for any question containing the keyword. `answer sponsorship=` removes it. Usually unnecessary: just answer the prompts. |
| `/autoapply config` | Current settings. |
| `/autoapply help` | The command list. (`/autoapply` alone is `status`; any other text gets a short hint.) |
| `/autoapply set <setting> <value>` | Change one saved setting (list below). |

### `/autoapply set`

| Setting | Example | Notes |
|---|---|---|
| `titles` | `set titles AI Engineer, ML Engineer` | Comma-separated. |
| `locations` | `set locations Singapore, Remote` | "Remote" = LinkedIn's remote filter on your real location. |
| `posted` | `set posted week` | LinkedIn only: jobs posted in the last `day` (24 hours), `week` or `month`, or `any` (no filter, the default). Also accepts `24h`, `7d`, `30d`, `off`. |
| `easy_apply_only` | `set easy_apply_only off` | LinkedIn only: `on` (default) searches Easy Apply postings only; `off` also returns company-site hand-offs, which can only go to the manual list. |
| `platforms` | `set platforms linkedin` | `linkedin` and/or `indeed`. |
| `per_day` | `set per_day 5` | 1–50. Takes effect **within a minute**, even mid-run. |
| `min_score` | `set min_score 60` | 0–100. |
| `pending_cap` | `set pending_cap 10` | Stop queueing new reviews while this many wait. |
| `headless` | `set headless off` | `on` (default): LinkedIn runs headless and only the Indeed part opens a window. `off`: a visible window for everything. |
| `schedule` | `set schedule 09:00-21:00` / `set schedule off` | Active hours in your timezone; overnight windows work. |
| `blacklist` | `set blacklist add Acme` / `set blacklist remove Acme` | Whole-word company match. |

Apart from `per_day`, a change applies from the next `start` (the reply says
which). Re-running `scripts/seed_profile.py` resets all of them to
`profile.yaml`.

## Messages you'll get

### Review needed (#id)

Job, score, how it applies ("LinkedIn Easy Apply" or "Indeed Apply"), a link
to the posting, the name of the resume PDF that will be sent (your own
resume, unchanged), and the **cover letter** written for this job. If you've
already applied to (or have waiting) a similar role at
the same company, often the same job on the other platform, a **"⚠️ Similar
to one you already have: #id …"** line names it. Near-identical ones never reach you; they're recorded
as `duplicate`.

- **✅ Approve**: queued and applied in order (within a minute while the loop
  runs). If today's limit is used up, the reply says so and when it'll go
  out.
- **⏭ Skip**: recorded, so it won't come back.
- **🛑 Stop**: stops the loop. Pending reviews are kept.

The buttons belong to **that one review**. Buttons from an old or deleted
review reply "no longer active" and change nothing. Approving a review days
later applies the stored resume and cover letter; nothing is re-generated.
If the posting closed meanwhile, it's marked `closed`.

### Answers needed (#id)

A header ("Nothing was submitted, N questions below"), then **one message per
question**:

- **Choice or dropdown questions** show the form's real options as buttons.
  Tap one.
- **Pick-several questions** (Indeed checkboxes, e.g. "Which countries are
  you authorised to work in?") show buttons too. Tap one, or **reply** with
  several, separated by commas or semicolons ("Singapore, India"). Every
  name must match an option.
- **Number or text questions**: **reply** to that message (swipe-reply or
  long-press → Reply). Numbers are validated, so "about four" is rejected and
  "4" accepted.

Each answer is saved under the exact question and reused for every later
form that asks it. City, Country and Postal Code come from your profile.
When all of an application's questions are answered it **re-queues by
itself** ("▶️ All answers in — re-queued #id"). If a saved answer was rejected
by a form, you're asked again with a note, and the old answer is kept for
other questions.

The bot deliberately doesn't reuse a near-match answer: "Current Salary" may
mean monthly where "Current Annual Salary" didn't.

### Notices

| Notice | Meaning / action |
|---|---|
| `Started: linkedin (headless), indeed (visible window), 3/day, 5 job(s) this run` | The Mac picked up your start. |
| `Run cap reached: N job(s) queued this run` | No more searching. Approvals still apply; `/autoapply stop` when done. |
| `⏸ Daily limit reached (3/day, …)` | Approved jobs wait until local midnight. `/autoapply set per_day N` to allow more today. |
| `🔑 LinkedIn session expired …` | Run `.venv/bin/python scripts/login.py linkedin` on the Mac, then `/autoapply stop` + `/autoapply start`. LinkedIn applies wait in the queue meanwhile; searching continues. |
| `N reviews are waiting …` | The pending cap is reached; answer some. |
| `Not starting: another AutoApply loop is already running` | One loop at a time across machines. Stop the other one. |
| `⚠️ Indeed is showing a "Verify you are human" check …` | Indeed flagged the network. The bot leaves Indeed alone for 6h (LinkedIn carries on). Retry later; it never solves the check itself. |

### Results

- **Applied to … (#id)**: confirmed by the site.
- **[UNCONFIRMED]**: Submit was clicked but no confirmation was seen. **Check
  it yourself**; it's never retried, and it counts toward the daily limit.
  There's a screenshot attached.
- **[ERROR]**: failed before submitting. There's a screenshot attached.
  `/autoapply retry <id>` once fixed.
- **[CAPTCHA]**: the site challenged the browser. Apply by hand. (Google's
  invisible reCAPTCHA badge on Indeed forms isn't a challenge and is
  ignored.)
