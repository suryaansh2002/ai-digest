# Decisions and lessons

Why AutoApply is built the way it is. Each entry is something that was
measured or observed against real sites, not guessed. Code comments refer to
these sections.

## The loop runs on your Mac, not in the cloud

**Measured (2026-10-02)** with the real image under a 512 MB cap:

| Setup | Idle | During a LinkedIn Easy Apply | Result |
|---|---|---|---|
| Plain headless Chromium | 72 MB (whole service) | 392 MB+ sampled | OOM-killed, "Page crashed" mid-form |
| Images/media/fonts blocked, fewer processes | 72 MB | 506 MB peak | OOM-killed again, then hung 13+ min on the dead browser |

An out-of-memory kill on a shared instance takes every co-hosted service down
with it. Datacenter IPs and new device fingerprints also make LinkedIn
suspicious, and Indeed only works with a visible browser. So the browser runs
on the owner's Mac, and the Telegram side, which needs no browser, runs on a
cheap host. They meet in MongoDB (see
[architecture.md](architecture.md#control-protocol-controlpy)).

## LinkedIn session revocation

The LinkedIn `li_at` session was used **once** from a Linux Docker container:
a different browser and OS fingerprint, the same IP. LinkedIn revoked it
within the hour; the cookie was deleted the moment it was next used. **A
session must only be used by the browser profile it was created in.** So:

- the loop runs where the session was created;
- `BrowserManager` seeding only fills a *missing* session and never
  overwrites a live one;
- an expired session sends a Telegram notice instead of trying to log in.

## Search: LinkedIn's guest API, not the logged-in UI

LinkedIn's logged-in job search has moved to an "AI job search" UI with
hashed class names, and it rendered a sign-up wall to headless browsers even
with a valid session. The guest endpoints
(`jobs-guest/jobs/api/seeMoreJobPostings/search`,
`jobs-guest/jobs/api/jobPosting/{id}`) are server-rendered and semantic, and
behave the same headless. Only the apply step uses the logged-in session.

**Coverage.** The first version paged one title/location pair until 100
results, counting jobs it had already seen. Two live runs only ever searched
"AI Engineer" in Singapore, and each seen job still cost a description
request. Now:

- each pair gets ≤3 pages and ≤10 *new* jobs, and the first pair rotates;
- seen jobs are skipped before any request;
- filtered jobs are remembered for the run;
- results are sorted newest first.

## Route before the LLM call

Every LinkedIn result's link is a linkedin.com page, so everything used to go
to the Easy Apply applier. That included postings that hand off to a company
site, where Approve could only fail. Each job is now opened (read-only) to
find out how it really applies. Only routes that can be auto-submitted get
an LLM call and a review; the rest go to `/autoapply manual` with the real
link. About 60% of LinkedIn results are company-site hand-offs.

## Grounded generation

An early run generated from an **empty** experience folder:

- resumes (then still generated) came out as a name plus placeholder text;
- one cover letter invented a project and an "18%" metric.

The fixes:

- generation refuses to run without the imported resume text;
- output is validated: no placeholders, every number present in the source,
  and "X years" claims only if the resume states them (a JD's "3+ years" was
  copied in once);
- one retry carries the rejection reasons;
- after that, a failing cover letter is dropped (or the configured template
  is used); nothing unvalidated is ever sent.

## Base resume as-is; only the cover letter is written per job

**Owner's decision (2026-10-06).** The resume is the owner's real document
and is sent unchanged with every application. The LLM writes only the cover
letter, from the job description, grounded in the resume's text.

Why the per-job resume went:

- Employers should see the same, owner-written resume everywhere; a
  rewritten one varied from job to job and had to be reviewed each time.
- Every tailored draft was another chance to fabricate. The validator caught
  the fabrications, but also rejected true content: on the first live run
  (2026-10-06) the owner's phone number, written as two groups, was flagged
  as "numbers not present in the experience files: 7421, 9465", costing a
  retry on a correct draft.
- The cover letter is where per-job customisation belongs: it can speak to
  the posting's requirements without changing the facts on record.

What changed: `ai_engine.generate_documents`, `RESUME_PROMPT`,
`validate_resume`, `resume_renderer.py` (and the `reportlab` dependency) and
the `resume_versions` collection are gone. `ai_engine.generate_cover_letter`
is the only LLM call per job. `bot_loop._base_resume` is the PDF seeded by
`scripts/seed_profile.py`; `profile.fallback_resume_path` keeps its old name
so stored settings need no migration. The review message names the resume
file instead of attaching the same PDF to every review.

### The cover-letter fact check (2026-10-07)

The first live letter after this change passed every mechanical check and
still invented a paragraph: "monitoring hooks for model drift", "versioning
model artifacts", "bias detection", "mentored junior engineers",
"partnered with data scientists, product managers". There were no numbers,
so `validate_cover_letter` couldn't see any of it. Now that the cover letter
is the only text the bot writes, a second LLM pass (`unsupported_claims`,
`FACT_CHECK_PROMPT`) lists every claim about the applicant the resume
doesn't support:

- Anything flagged rejects the draft, and the retry names the claims.
- An unreadable answer counts as a rejection (fails closed).
- The prompt also forbids unsupported working-style and practice claims.
- It runs only after the mechanical checks pass.

Measured live (gpt-oss-120b on Groq, 4 runs each), with the checker told to
count skills lists and listed projects as support:

- **The fabricated letter**: every invented claim was flagged on every run.
- **A grounded letter**: clean on 3 of 4 runs. The 4th flagged
  "LangChain with OpenAI for the Gmail RAG" correctly, since that project
  used Ollama.

Live, the model kept reaching for the same embellishments ("I lead" for
"working on"), and both drafts were often rejected, leaving no letter. So
flagged claims are now **cut out first** (`without_claims`, which only
removes sentences). The trimmed letter is kept only if it passes every check
again, including a fresh fact check and the 300-character minimum; otherwise
the draft is regenerated with the claims named. Measured on two real job
descriptions, 3 runs each: 4 of 6 letters accepted. An independent audit of
the accepted ones flagged one borderline summary.

**Limits, measured.** The checks reliably stop invented responsibilities,
practices and padding. Subtle mis-attribution can still get through: a tool
from one project credited to another, or a skill from the skills list placed
in a specific role. The checker also over-flags at times ("fine-tuning
Whisper", which the resume has). Over-flagging costs a retry or the letter,
never an unchecked one. **The owner reads every letter in the review before
approving**, and that remains the final check.

## Review queue, not a blocking review

The loop originally blocked on each review in memory. One unanswered prompt
stalled it for two days, and earlier the same silent wait was misdiagnosed
for hours as a hang. Reviews are now Mongo documents:

- the loop never waits;
- every step is logged;
- buttons carry a per-review token, after a stale Approve once applied to
  whatever happened to be pending.

## Never submit twice; success means confirmation

- **No retries after Submit.** The original retried any failed attempt, and
  "clicked Submit, saw no confirmation" counted as a failure, so a real
  application could be sent up to three times. Nothing after the click is
  retried. The flag is set *before* the click, since a click can dispatch and
  then raise.
- **Success needs confirmation.** Several appliers returned success on the
  click alone. Success now needs the site's own confirmation.
- **Surviving the re-render.** LinkedIn re-renders right after Submit, which
  destroyed the context the confirmation check waited in. Two real
  submissions were reported "unconfirmed". The check now retries through the
  re-render, and falls back to the job page's "Application submitted" line.
- **Workday's last button.** On the review page, Workday's "next" button
  reads **Submit**. It now goes through the submit hook like every other
  final click.

## LinkedIn Easy Apply against the 2026 dialog

Dry runs (fill everything, stop before Submit) found, before any real
submission:

- **Wrong phone number.** Fields are identified only by visible labels
  ("Mobile phone number*"), with generated ids. The old selectors matched
  nothing, so LinkedIn's pre-filled number from the account, not the
  owner's, would have been sent.
- **Wrong resume.** The resume step pre-selects the newest of the account's
  stored resumes. The bot's PDF is now uploaded via the file chooser
  under a per-company name and **verified selected**, or the application
  stops.
- **Radio options.** They're `div[role=radio]` elements whose accessible name
  is the *question*, so options are matched by visible text.
- **"Follow company".** It's a `div[role=checkbox]` around an input with an
  empty label. It's unticked.
- **Cover-letter crash.** On the review page "Cover letter" labels a
  read-only section, so only an actual textbox is filled.

## Screening answers: asked once, never guessed

Answers are factual and personal (work authorisation, years of a skill,
salary). They're asked in Telegram as buttons (the form's own options) or
replies, saved per normalized question, and reused. Near-matches are **not**
reused: "Current Salary" (monthly?) ≠ "Current Annual Salary". Profile fields
answer only exact labels: a keyword match on "city" would answer "willing to
relocate to another city?" with "Singapore".

## Indeed

**Status (2026-10-08): on hold.** Search and apply are built, and the apply
form is dry-run verified up to the final Submit, but Indeed currently refuses
the bot's browser (see "The bot's browser itself gets flagged" below).
`enabled_platforms` defaults to `[linkedin]`. To re-test: `scripts/login.py
indeed --verify`; if the window closes by itself, the check passed, and
`/autoapply set platforms linkedin, indeed` turns Indeed back on.

- **Headed only, for search and apply.** Every headless browser gets
  "Blocked - Indeed.com", on search and on the application form (both
  verified, the form on 2026-10-02). Real Chrome with a window loads normally.
- **Indeed-only window (owner's choice, 2026-10-02).** The bot stays headless
  by default, but each run's Indeed part (search, cover letters, applying approved
  Indeed jobs) switches the same browser profile to a visible Chrome window,
  then back. Chrome can't open one profile twice, so a switch closes one mode
  and launches the other, taking about 5-7s. Sessions survive it (verified
  live). Approved Indeed jobs are applied in that window: after the cycle's
  searches, or straight away while idle.
- **Challenge pages mean back off.** On 2026-10-02 a single headless
  "Blocked" hit was followed, 15 minutes later, by Cloudflare's "Additional
  Verification Required" ("Verify you are human") for headed Chrome too. The
  bot never solves those. After a challenge it sends one Telegram notice and
  leaves Indeed alone for 6 hours, searches and Indeed applications alike.
  LinkedIn carries on. The back-off lives in the runner process, so
  restarting the runner clears it.
- **The bot's browser itself gets flagged (2026-10-08).** Six days after the
  flag above, the bot's Chrome profile still got "Verify you are human" while
  a normal Chrome on the same network loaded Indeed fine. With the owner
  ticking the box by hand in the bot's window (`login.py indeed --verify`),
  the check kept coming back: Cloudflare's checkbox recognises a browser
  driven by automation, whoever clicks. The upstream project had no Indeed
  defence beyond the same two launch flags we already use
  (`--disable-blink-features=AutomationControlled`, no `--enable-automation`).
  Going further would mean disguising the browser or using a CAPTCHA-solving
  service, which is bypassing a bot defence and is out of scope. So Indeed
  runs only when the bot's browser gets through; until then, LinkedIn only.
- **No direct job pages.** Direct `/viewjob` visits get a Cloudflare page,
  but clicking result cards doesn't. The searcher reads the detail pane on
  the results page.
- **Honeypot cards.** Hidden cards are never clicked.
- **Signed-out pages.** A signed-out "Apply now" lands on "Sign In | Indeed
  Accounts" at the same URL. That's detected, so the sign-in form is never
  filled as if it were the application.
- **The application form (smartapply).** Verified live by dry run
  (2026-10-02) up to the review page, Submit not clicked. Steps seen: contact
  info and location (prefilled, optional), the CV card, screener questions,
  and review. The owner's PDF is uploaded and must become the selected CV
  card, or the application stops. Questions are answered only from saved
  answers; missing required ones are asked in Telegram before Continue.
- **Late URL changes.** The form is a single-page app, and the URL changes a
  few seconds after Continue. Reading it after 2–3s took a working CV step for
  a stuck one, so the applier waits up to 15s for the step to change.
- **Invisible reCAPTCHA.** Every smartapply page carries Google's invisible
  reCAPTCHA badge. It isn't a challenge, so CAPTCHA detection counts only a
  visible challenge (a real one still stops the application).

## Cross-platform duplicates

The same role is often posted on LinkedIn and on Indeed, sometimes under
slightly different titles. Before any LLM call, a new job is compared with active
applications at the same company (company names normalized, title words
compared by Jaccard overlap):

- 0.8 or higher: recorded as `duplicate` and skipped, so there's no LLM spend
  and no review.
- 0.4 or higher: reviewed as usual, with a warning naming the earlier
  application.

Union-based overlap keeps "AI Engineer Intern" from being auto-skipped as
"AI Engineer".

## Other platforms considered (2026-10-08)

- **MyCareersFuture** (Singapore's government job portal). It has a clean
  public search API (`api.mycareersfuture.gov.sg/v2/jobs`: 394 "AI Engineer"
  matches, no bot checks), and applications happen on the portal itself.
  But applying needs a Singpass login **"for Singapore Citizens and Permanent
  Residents only"**, so it's useless to an owner on a work pass. Not built.
- **JobStreet** (`sg.jobstreet.com`) and **NodeFlair** both answered a plain
  request with Cloudflare's "Just a moment…" challenge (HTTP 403). That's the
  same protection that refuses the bot's browser on Indeed. Not pursued.
- **Greenhouse / Lever / Ashby / Workday**: the appliers exist, but only 2 of
  36 company-site hand-offs from LinkedIn used them (Singapore employers mostly
  run their own career sites). Low yield for now.

So LinkedIn is the platform to get more out of.

## SmartRecruiters: deliberately manual

The apply form sits behind DataDome. It served a CAPTCHA headless, and after
three test loads a slider CAPTCHA to real Chrome ("automated activity on
your network"). Solving or bypassing it isn't something this project does,
so those jobs go to the manual list.

## Daily limit and schedule

- The day is the owner's local day.
- `applied` + `unconfirmed` are counted from the database, so neither
  midnight nor a restart hands out a fresh quota early.
- The limit is read live, so `/autoapply set per_day` works mid-run.
- An approval while the limit is used up says so; it once said "applied
  shortly" while it sat queued.

## Resilience

A Mongo blip, a Telegram timeout or a crashed browser used to end the loop
silently. Now:

- a failed cycle backs off (30s → 5 min) and retries;
- one bad job is skipped rather than abandoning the platform's search;
- a dead browser is relaunched;
- the browser is closed while idle (memory).

**The Mongo flap (2026-10-12).** The launchd log filled with "No primary
available for writes" tracebacks while the runner was up and `/status` said
offline: the Mac's DNS/network dropped for a while, Atlas itself was fine.
The outage found four gaps, each fixed and tested:

- `recover_interrupted` and the first browser launch ran before the retrying
  loop, so a blip in the first seconds ended the run and the runner marked
  it stopped. They're inside the retry now.
- `connect()` in the runner had no retry: launchd restarted it every 30s.
  It waits with back-off (30s → 5 min) now.
- The write recording an outcome ran unguarded right after a real Submit:
  if it failed, the doc stayed `applying`, the day's count and the Telegram
  notice were lost. The count is now incremented in memory first, the write
  is retried (3 attempts, idempotent), the notice goes out regardless, and
  `recover_interrupted` runs every cycle to mark what's left.
- The daily count was in memory only between midnights, and a failed count
  assumed 0. It's re-read from Mongo before every application, and a failed
  read counts as "limit reached".

Related, found the same day: the next application was *claimed* before the
gap between applications was slept, so a restart during the gap turned a
never-attempted application into a non-retryable `unconfirmed`. The gap is
slept first now. And an LLM transport failure (a Groq 429) was caught like a
rejected letter, queuing the job for review with an empty cover letter;
only a validator rejection falls back to the template now, anything else
leaves the job for the next cycle.

## Unused in this repo

Ported with the original data layer and kept because the vendored copy in
`ai-digest` mounts `autoapply.main:app` (FastAPI) at `/autoapply`; nothing
in this repo's loop or Telegram side calls them:

- `autoapply/main.py` and `autoapply/routes/` (applications, analytics;
  see [architecture.md](architecture.md#http-api-optional)).
- In `autoapply/db.py`: `update_status`, `delete_screening_answer`,
  `export_csv`, `get_feed_events*`, the `uploaded_documents`,
  `knowledge_base` / `kb_usage_log`, `roles`, `resume_presets` and
  `custom_templates` functions, `get_daily_analytics`,
  `get_enhanced_analytics`, `is_first_run`; `init_indexes` is only reached
  through `connect()`.
- `models.ResumeVersion` (the `resume_versions` collection is gone).

Leave them until the ai-digest side drops the mount; then delete them here
in one pass.

## Kept from the original

The per-platform applier structure, the search and scoring foundations, the
AI document engine and the data models started as ports of the original MIT
project (see [NOTICE.md](../NOTICE.md)).
