# Operations runbook

## Where things run

| Piece | Where | Check it |
|---|---|---|
| Runner + job loop | Your Mac, launchd agent `com.autoapply.runner` | `/autoapply status` ("Mac runner: 🟢 online") · `.venv/bin/python scripts/install_runner.py --status` |
| Telegram commands | The runner itself (`--telegram`, polling), or a webhook host (e.g. the to-do bot on Render) | Any `/autoapply` command answers · `scripts/install_runner.py --status` shows "telegram = polled here / served elsewhere" |
| Data | MongoDB | `/autoapply config` (also proves the encryption key) |

## The runner

```bash
.venv/bin/python scripts/install_runner.py            # (re)install + start — use after updating the code
.venv/bin/python scripts/install_runner.py --status
.venv/bin/python scripts/install_runner.py --uninstall
tail -f .autoapply_local/runner.log                   # what the loop is doing
```

- **It must be running for anything to happen.** A `start` sent while it's
  offline is picked up when it comes back.
- A reboot or a crash restarts it, and an active run is **resumed**.
- **Keep the Mac awake:** `caffeinate` prevents idle sleep during a run, but
  closing the lid still sleeps it.
- **Only one runner acts.** A second one (e.g. started by hand) logs
  "standing by". Only one loop runs, even across machines.
- **A Chrome window appears during Indeed's part of a run.** That's
  expected: Indeed blocks headless browsers. Leave it alone; it closes by
  itself. `/autoapply set platforms linkedin` means no window at all.
- **Updating the code:** `git pull`, then
  `.venv/bin/pip install -e ".[dev]"` if dependencies changed, then
  `scripts/install_runner.py` to restart.

## Routine tasks

| Task | How |
|---|---|
| Start / stop a run | `/autoapply start 5 linkedin` · `/autoapply stop` |
| Allow more applications today | `/autoapply set per_day 8` (live within a minute) |
| Change targets | `/autoapply set titles …` / `locations …`, or edit `profile.yaml` + `scripts/seed_profile.py` |
| Re-import an updated resume | Update `resume_pdf` in `profile.yaml`, re-run `scripts/seed_profile.py` |
| See / fix screening answers | `/autoapply answers` · `/autoapply answer <keyword>=<answer>` |
| Apply to the leftovers by hand | `/autoapply manual` · `/autoapply letter <id>` for a cover letter · `/autoapply done <id>` once applied |
| Test a form without submitting | `.venv/bin/python scripts/dry_run.py <job url> --headless` (stop the loop first). Indeed: pass the smartapply link with `--platform indeed` and **no** `--headless`. |
| Preview what a search finds | `.venv/bin/python scripts/search_preview.py` (no applying) |

## When something's wrong

| Symptom | Cause → fix |
|---|---|
| Status says **runner 🔴 offline** | The Mac is asleep, or the runner is stopped. Wake the Mac, then `scripts/install_runner.py --status`; if it isn't running, `scripts/install_runner.py`. Check `~/Library/Logs/autoapply-runner.log` for startup crashes. |
| Runner is up, but status says **offline** and the launchd log has `No primary available for writes` / `ServerSelectionTimeoutError` tracebacks | The Mac briefly lost Mongo (a local DNS or network flap; Atlas itself was fine). Benign and self-healing: the runner keeps polling (one traceback per outage, then one line per poll), a running loop backs off and retries, an outcome write right after a Submit is retried and the count is kept in memory, and a startup during the outage waits with back-off instead of crash-looping. Nothing to do unless it lasts: then check the Mac's network and `runner.log` for "recovered after N failure(s)". |
| `start` replied, but nothing happens | The runner is offline (see above), or `desired` was reset because the loop exited: check `runner.log` for "Not starting" (lock held) or "Bot loop didn't start". |
| **"⚠️ Indeed is showing a 'Verify you are human' check"** | Indeed's Cloudflare flagged the bot's browser (sometimes the network). The bot leaves Indeed alone for 6h (LinkedIn continues). Try clearing it yourself: `.venv/bin/python scripts/login.py indeed --verify` opens Indeed in the bot's profile; tick the box, and the window closes once results load. If it keeps coming back, Indeed is refusing automated browsers: run LinkedIn only (`/autoapply set platforms linkedin`) and retry `--verify` in a week or two. A runner restart clears the 6h timer. |
| Indeed: `login_required` / "Indeed sign-in required" | `.venv/bin/python scripts/login.py indeed`, then `/autoapply retry <id>`. |
| **"🔑 LinkedIn session expired"** | `.venv/bin/python scripts/login.py linkedin` on the Mac (email sign-in), then `/autoapply stop` + `/autoapply start`. Approved LinkedIn jobs wait. Never copy the browser profile elsewhere: LinkedIn revokes sessions that move. |
| Approved, but nothing applies | Usually the **daily limit** (you'll have had a "⏸ Daily limit reached" notice). `/autoapply set per_day N`. Otherwise: paused (`/autoapply resume`), outside the schedule, the LinkedIn session expired, or Indeed is backing off after a challenge. |
| **[UNCONFIRMED]** | Submit was clicked without a confirmation. For LinkedIn, the next cycle re-checks the job page by itself (read-only, up to 7 days) and sends "Confirmed after all" if it went through. Check LinkedIn → My Jobs → Applied (or the job page's "Application submitted"), or Indeed → My jobs → Applied. Never retry it blindly. |
| A job shows as `duplicate` | The same role at the same company was already applied to or is waiting (often LinkedIn + Indeed). Expected. |
| "Answers needed" keeps coming back | The form rejected the saved answer, so it's re-asked with a note. Answer that exact prompt; if it repeats, apply by hand. |
| A review never arrived | `/autoapply pending` re-sends all waiting reviews with buttons; `/autoapply approve <id>` also works. |
| The bot doesn't answer at all (polling setup) | Check `runner.log`. "This bot has a webhook set" means another service serves the bot: use a separate bot, or `scripts/telegram_poll.py --delete-webhook` if nothing needs the webhook. "409 Conflict" means two pollers on one bot: stop the other one. Also check that the runner was installed with `--telegram` (`install_runner.py --status`). |
| `/autoapply …` → "Unknown command" | The host has no owner id (`TODO_OWNER_USER_ID` / `AUTOAPPLY_OWNER_CHAT_ID`), or you're not the owner. |
| `/autoapply …` → "isn't reachable" | The host can't read Mongo: wrong `AUTOAPPLY_MONGO_DB`, a wrong `AUTOAPPLY_ENCRYPTION_KEY`, or the database is down. |
| "Not starting: another AutoApply loop is already running" | Another machine or runner holds the loop lease. Stop it; a crashed holder's lease expires after 10 min. |
| Searches find nothing new | Everything recent has been seen. Widen `titles` / `locations`, or lower `min_score`. |
| Many jobs in `/autoapply manual` | Expected: most postings go to company sites. |

## Data and privacy

- **Personal data:**
  - `profile.yaml`, `.env` and `.autoapply_local/` are git-ignored; never
    commit them.
  - Mongo holds your profile, applications, answers, and the encrypted LLM
    key and session cookies.
  - **Losing `AUTOAPPLY_ENCRYPTION_KEY` makes the encrypted data
    unrecoverable.** Re-seed and sign in again.
- **What leaves your machine:** job descriptions plus your resume text go to
  the LLM provider for the cover letter. Messages go through Telegram. Applications
  go to LinkedIn, Indeed and employers.
- **Side effects of using the bot:**
  - LinkedIn and Indeed keep each uploaded resume in your account, named
    `<First>_<Last>_Resume_<Company>.pdf`, dry runs included (Indeed saves
    uploads to your profile's CVs).
  - The bot unticks "follow company", so you shouldn't end up following
    companies.

## Stopping everything

```bash
/autoapply stop                                        # in Telegram
.venv/bin/python scripts/install_runner.py --uninstall # on the Mac
```
