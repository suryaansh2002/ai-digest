# Development

## Tests

```bash
.venv/bin/python -m pytest -q
```

- About 290 tests, ~10s. No network and no real database: Mongo is
  `mongomock-motor`, and browsers and Telegram are mocked.
- `tests/conftest.py` sets a hermetic environment *before* any import,
  because `autoapply.config.settings` is a cached singleton.
- mongomock has no GridFS, so tests stub `session_store` calls.

Conventions:

- When a test exercises the loop thread, call it with
  `asyncio.to_thread(...)` and `loop_mod._call_async_factory(asyncio.get_running_loop())`.
- A fake `call_async` that returns a truthy mock makes `_wait_while_paused`
  think it's paused **forever**. Use a fake that closes the coroutine and
  returns `False`.
- Bugs found live get a regression test that names the live symptom (see
  `tests/test_review_queue.py`).

## Verifying against real sites

Unit tests can't tell you a site's markup changed. Two tools can:

```bash
# Fill a REAL application form, stop before Submit, screenshot it:
.venv/bin/python scripts/dry_run.py https://www.linkedin.com/jobs/view/<id>/ \
    --platform linkedin --company "Acme" --headless [--answer "sponsorship=No"]

# Indeed: the smartapply link, in a visible window (never --headless):
.venv/bin/python scripts/dry_run.py "https://smartapply.indeed.com/beta/indeedapply/applybyapplyablejobid?…" \
    --platform indeed --company "Acme"

# Search + score with your settings, no applying:
.venv/bin/python scripts/search_preview.py
```

- Stop the loop first (`/autoapply stop`): the browser profile can only be
  open once.
- `--answer` applies to that one dry run and is never saved.
- Dry runs have real side effects. LinkedIn keeps the uploaded resume, and
  Workday's "Save and Continue" saves a draft in your account.

**Keep live probing to a minimum.** Bot defences escalate:

- Indeed hard-blocked the IP after an unpaced run, and one headless load of
  its application form (2026-10-02) was followed by a "Verify you are human"
  check for headed Chrome too. **Never load Indeed headless**, even for one
  probe.
- SmartRecruiters' DataDome served a slider CAPTCHA to real Chrome after
  three test loads.
- LinkedIn revoked the session after it was used from a container.

## Code map

| Area | File | Notes |
|---|---|---|
| Loop | `bot_loop.py` | `run_bot` → `_run_cycle` → `_handle_found_job` → `_queue_application`; `_process_queue` → `_apply_queued` → `_apply_to_job` → applier. Browser modes: `_headless_for`, `_page_in_mode`, `_unappliable_targets`. |
| Duplicates | `dedup.py` | `best_match`, `title_similarity`; thresholds `DUPLICATE_AT` / `SIMILAR_AT`. |
| Routing | `bot_loop._resolve_apply_target`, `apply/linkedin.resolve_apply_target`, `filter.detect_ats` | Hostname-based ATS detection. Wrapper links (LinkedIn `/safety/go`, Indeed `/auth?continue=`) are unwrapped first. |
| Appliers | `apply/*.py` on `apply/base.py` | Final click via `_final_submit`; outcome via `_after_submit`. `apply/indeed.py`: smartapply steps (contact, location, CV, questions, review), `QUESTIONS_JS`, `match_options`. |
| Search | `search/linkedin.py` (guest API), `search/indeed.py` (headed, card-click) | `search(criteria, page, is_seen)` yields only unseen jobs. `IndeedSearcher.challenged` triggers the 6h back-off. |
| Cover letter | `ai_engine.py` | `generate_cover_letter` (from the job description, grounded in the experience files); validator `validate_cover_letter`. The resume is never generated: `bot_loop._base_resume` is the owner's PDF. |
| Questions | `screening.py` | `find_answer`, `request_answers`, `normalize`. |
| Telegram | `telegram_bridge.py` (inbound), `telegram_poll.py` (polling host: `dispatch`, `poll_forever`), `telegram.py` (outbound + `call`, `get_updates`) | |
| Remote control | `control.py`, `scripts/runner.py` (`--telegram`), `scripts/install_runner.py`, `deploy/linux/` | |
| Data | `db.py`, `session_store.py`, `models.py` | |

## Adding or enabling an applier

1. Subclass `BaseApplier` in `apply/<name>.py`. Implement `_do_apply(job,
   resume_pdf_path, cover_letter_text, profile)`.
2. **Final click** through `stopped = self._final_submit(button); if stopped:
   return stopped`.
3. Then `return self._after_submit("<Name>", self._wait_for_confirmation(MARKERS, url_markers))`.
   **Never** return `success=True` without the site's confirmation.
4. **Unknown required questions**: return `ApplyResult(needs_answers=[{"text",
   "kind", "options"}])`. Don't guess.
5. **Login walls**: return `login_required=True` (headless runs then tell the
   owner).
6. **A missing resume**: refuse to submit. Don't continue with whatever the
   site has pre-selected.
7. Register it in `bot_loop.APPLIERS` and `APPLY_VIA_LABELS`, plus the host
   in `filter.ATS_FINGERPRINTS`.
8. Add it to `auto_apply_platforms` only after a **dry run on a real
   posting**.

## Releasing

With the built-in polling host, there's nothing else to deploy: `git pull`,
then `scripts/install_runner.py` on the Mac.

### Releasing to ai-digest

The owner's webhook host (`ai-digest`, deployed on Render) vendors this repo
with `git subtree` at `vendor/autoapply-bot`, and installs it in its image
with `pip install --no-deps ./vendor/autoapply-bot`. To ship a change:

```bash
# here
git push origin main
# in ai-digest
git subtree pull --prefix=vendor/autoapply-bot https://github.com/<you>/autoapply-bot.git main --squash
python -m pytest -q && git push      # Render redeploys the Telegram side
# on the Mac (the runner runs from THIS repo's checkout)
git pull && .venv/bin/python scripts/install_runner.py
```

If only runner-side code changed (search, appliers, cover letters), the Mac
update is enough. The Telegram side only needs redeploying for
`telegram_bridge.py`, `telegram.py`, `control.py`, `db.py` or `config.py`
changes.
