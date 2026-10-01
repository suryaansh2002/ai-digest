"""Dry-run one application: fill a REAL job's form exactly as the bot loop
would, then stop before the final Submit (apply/base.py `_final_submit`).
Nothing is sent. Saves a screenshot of the filled form.

    python scripts/autoapply_dryrun.py <job url> [--platform linkedin|indeed|...] [--headless]
        [--answer "sponsorship=No" ...]

--answer adds a screening answer for THIS dry run only (never saved) — to
see the pages behind a question whose real answer isn't in the profile yet.

Uses the bot's own browser profile (so LinkedIn/Indeed sessions apply) —
stop the bot loop first (/autoapply stop). Routing goes through the loop's
`_resolve_apply_target` (LinkedIn/Indeed pages are inspected like in a real
run) and applying through `_apply_to_job(..., dry_run=True)`. Uses the base
resume and a fixed cover-letter line: no LLM call.

Caveats: some ATSs keep what you type — Workday's "Save and Continue" saves a
draft to your account for that company. A LinkedIn Easy Apply dry run leaves
the dialog open (not submitted) — close it in the window or it's discarded
when the browser closes.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autoapply import bot_loop as loop_mod  # noqa: E402
from autoapply import db as aa_db  # noqa: E402
from autoapply.browser import BrowserManager  # noqa: E402
from autoapply.filter import ScoredJob, detect_ats  # noqa: E402
from autoapply.search.base import RawJob  # noqa: E402

OUT_DIR = loop_mod.LOCAL_DATA_DIR / "dryrun"
COVER_LETTER = "Dry run — this text is never submitted."


def _dry_run(url, platform, headless, config, call_async, company="(dry run)") -> None:
    from autoapply import session_store
    # Exactly what a cloud instance does at loop start: restore missing
    # profile files and seed the uploaded session.
    call_async(session_store.restore_profile_files(loop_mod.LOCAL_DATA_DIR / "profile"))
    seed = call_async(session_store.load_session_cookies()) or []
    manager = BrowserManager(SimpleNamespace(bot=SimpleNamespace(
        apply_mode="review" if headless else "watch", headless=headless)),
        profile_dir=loop_mod.LOCAL_DATA_DIR / "profile" / "browser_profile", seed_cookies=seed)
    page = manager.get_page()
    try:
        source = platform or detect_ats(url) or "unknown"
        raw = RawJob(title="(dry run)", company=company, location="Singapore", salary=None,
                     description="", apply_url=url, platform=source,
                     external_id=f"dryrun-{int(time.time())}", posted_at=None)
        scored = ScoredJob(id="dryrun", raw=raw, score=100, pass_filter=True, skip_reason=None)

        target, target_url, reason = loop_mod._resolve_apply_target(page, scored)
        print(f"Routing: {source} -> {target} ({target_url}) {reason}")
        if target not in loop_mod.APPLIERS:
            print(f"NOT auto-appliable: {reason}")
            return
        raw.apply_url = target_url
        resume = loop_mod._base_resume(config, loop_mod.LOCAL_DATA_DIR / "profile")
        result = loop_mod._apply_to_job(scored, resume, COVER_LETTER, config, page, call_async,
                                        platform=target, dry_run=True)
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        shot = OUT_DIR / f"{target}_{int(time.time())}.png"
        try:
            page.screenshot(path=str(shot), full_page=True)
        except Exception as e:
            print(f"(screenshot failed: {e})")
        print(f"Result: dry_run={result.dry_run} success={result.success} "
              f"submit_clicked={result.submit_clicked} login_required={result.login_required} "
              f"manual_required={result.manual_required} captcha={result.captcha_detected}")
        print(f"Message: {result.error_message}")
        print(f"Screenshot: {shot}")
        if result.submit_clicked:
            print("!!! Submit was clicked — this should never happen in a dry run.")
    finally:
        manager.close()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--platform")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--company", default="(dry run)",
                        help="company name (LinkedIn uploads the resume as <First>_<Last>_Resume_<Company>.pdf)")
    parser.add_argument("--answer", action="append", default=[],
                        help='question keyword=answer, this dry run only (e.g. "sponsorship=No")')
    args = parser.parse_args()

    await aa_db.connect()
    config = await aa_db.load_config()
    if config is None:
        sys.exit("No AutoApply config in Mongo — run scripts/seed_autoapply_profile.py")
    # Same answers the loop uses (Telegram-saved + legacy profile ones).
    config.profile.screening_answers = await aa_db.get_screening_answers()
    for pair in args.answer:
        key, _, value = pair.partition("=")
        config.profile.screening_answers[key.strip()] = value.strip()
    call_async = loop_mod._call_async_factory(asyncio.get_running_loop())
    await asyncio.to_thread(_dry_run, args.url, args.platform, args.headless, config, call_async,
                            args.company)


if __name__ == "__main__":
    asyncio.run(main())
