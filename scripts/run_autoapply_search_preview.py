"""Local search-only preview of the autoapply bot — no login, no applying.

Runs one search pass over the configured platforms (seeded by
scripts/seed_autoapply_profile.py), scores each job against your search
criteria, and prints the results as it finds them. Nothing is submitted and
no ATS applier code runs at all — this only exercises: Mongo config load,
the Playwright browser (headed, since apply_mode="watch"), the search
scrapers, and the scoring/filter logic. Each job found is logged as a
feed_event and the run writes a watchdog heartbeat, both readable via
/autoapply status in Telegram or GET /autoapply/api/feed once the bot is
merged into the running service (Phase 4b) — for now this script IS the run.

This is intentionally NOT the persistent bot loop (that's Phase 5, with
pause/resume enforcement, retries, and the actual appliers) — it exits after
one pass over each configured platform/title/location combination, or after
MAX_RESULTS jobs, whichever comes first. Ctrl+C stops it cleanly at any point.

Concurrency model (kept deliberately simple, reused as-is by Phase 5's real
bot loop): ONE asyncio event loop for the whole process (Mongo/motor binds to
its loop at connect time and breaks if you later run a different one — a
naive "alternate asyncio.run() calls with sync Playwright code" design hits
`RuntimeError: Event loop is closed` on the second Mongo call). Playwright's
sync API runs in a separate worker thread (`asyncio.to_thread`); that thread
talks back to Mongo via `asyncio.run_coroutine_threadsafe(...).result()`
against the main loop, never its own.

Usage (from repo root, after scripts/seed_autoapply_profile.py):
    python scripts/run_autoapply_search_preview.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autoapply import db as aa_db
from autoapply.browser import BrowserManager
from autoapply.filter import score_job
from autoapply.search.indeed import IndeedSearcher
from autoapply.search.linkedin import LinkedInSearcher

SEARCHERS = {
    "indeed": IndeedSearcher,
    "linkedin": LinkedInSearcher,
}

MAX_RESULTS = 25  # total jobs to look at before stopping this preview pass


def _search_worker(config, loop: asyncio.AbstractEventLoop) -> tuple[int, int]:
    """Runs on a worker thread (via asyncio.to_thread) — Playwright's sync API
    cannot run on a thread with its OWN running asyncio loop, so all Mongo
    calls from here are dispatched back onto the main thread's loop."""

    def call_async(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop).result()

    platforms = [p for p in config.bot.enabled_platforms if p in SEARCHERS]
    found_count = 0
    passed_count = 0

    browser = BrowserManager(config)
    try:
        page = browser.get_page()

        for platform in platforms:
            if found_count >= MAX_RESULTS:
                break
            searcher = SEARCHERS[platform]()
            for raw_job in searcher.search(config.search_criteria, page=page):
                if found_count >= MAX_RESULTS:
                    break
                found_count += 1

                already_applied = call_async(aa_db.exists(raw_job.external_id, raw_job.platform))
                scored = score_job(raw_job, config, already_applied=already_applied)

                verdict = "PASS" if scored.pass_filter else "filtered"
                print(f"[{scored.score:3d}] {verdict:8s} {raw_job.title} — "
                      f"{raw_job.company} ({raw_job.location})"
                      + (f"  [{scored.skip_reason}]" if scored.skip_reason else ""))

                call_async(aa_db.save_feed_event(
                    event_type="FOUND" if scored.pass_filter else "FILTERED",
                    job_title=raw_job.title,
                    company=raw_job.company,
                    platform=raw_job.platform,
                    message=scored.skip_reason or f"score {scored.score}",
                ))
                if scored.pass_filter:
                    passed_count += 1

                call_async(aa_db.write_heartbeat(
                    status="searching", applications_today=0,
                    jobs_found=found_count, jobs_passed=passed_count,
                ))
    finally:
        browser.close()

    return found_count, passed_count


async def main() -> None:
    await aa_db.connect()
    try:
        config = await aa_db.load_config()
        if config is None:
            print(
                "No AppConfig found in Mongo — run "
                "scripts/seed_autoapply_profile.py first."
            )
            return

        if await aa_db.is_paused():
            print("AutoApply is paused (/autoapply resume in Telegram) — not running.")
            return

        platforms = [p for p in config.bot.enabled_platforms if p in SEARCHERS]
        if not platforms:
            print(f"No supported platform enabled in config.bot.enabled_platforms "
                  f"({config.bot.enabled_platforms}) — supported: {list(SEARCHERS)}.")
            return

        print(f"Searching {platforms} for {config.search_criteria.job_titles} "
              f"in {config.search_criteria.locations} (mode={config.bot.apply_mode})...")
        print("A browser window should open now — leave it visible to watch.\n")

        await aa_db.write_heartbeat(status="searching", applications_today=0)

        loop = asyncio.get_running_loop()
        found_count, passed_count = await asyncio.to_thread(_search_worker, config, loop)

        print(f"\nDone. Looked at {found_count} job(s), {passed_count} passed "
              f"your filter (min_match_score={config.bot.min_match_score}).")
        print("Nothing was applied to — this script only searches and scores.")
        await aa_db.write_heartbeat(status="idle", applications_today=0,
                                     jobs_found=found_count, jobs_passed=passed_count)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        await aa_db.close()


if __name__ == "__main__":
    asyncio.run(main())
