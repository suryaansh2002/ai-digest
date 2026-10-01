"""One-time (re-runnable) seed of autoapply: AppConfig (profile + search
criteria + bot settings) into Mongo, AND the owner's real experience into the
local experience files the resume/cover-letter generator reads.

Safe to re-run: it overwrites the whole `app_config` document each time (see
autoapply.db.save_config) — so EVERY setting that matters must live in this
file (company_blacklist included), not in one-off live edits, or re-running
silently reverts it. Edit this file and re-run rather than hand-editing Mongo.

Usage (from repo root):
    python scripts/seed_autoapply_profile.py [path/to/resume.pdf]

Experience import (added 2026-09-26): the generator grounds every resume and
cover letter in `.autoapply_local/profile/experiences/*.txt`. That directory
was never created before this, so every generated document was built from
nothing — resumes came out as a bare name + placeholder text, and a cover
letter FABRICATED specific projects and metrics. This script now extracts the
real resume's text into experiences/resume.txt, and copies the PDF itself to
base_resume.pdf as the fallback used whenever tailoring fails validation.

LinkedIn/portfolio/GitHub URLs are hyperlink labels in the PDF, not literal
URLs in its text — left blank below; fill in manually if wanted.
"""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autoapply import db as aa_db
from autoapply.ai_engine import MIN_EXPERIENCE_CHARS
from autoapply.bot_loop import LOCAL_DATA_DIR
from autoapply.config import (
    AppConfig,
    BotConfig,
    LLMConfig,
    ScheduleConfig,
    SearchCriteria,
    UserProfile,
)
from app.config import settings as digest_settings

DEFAULT_RESUME_PDF = Path.home() / "Downloads" / "SuryaanshRathinam_Resume.pdf"
PROFILE_DIR = LOCAL_DATA_DIR / "profile"


def import_resume(pdf_path: Path) -> Path:
    """Extract the resume's text into experiences/resume.txt and copy the PDF
    to base_resume.pdf. Returns the base resume path. Fails loudly rather than
    writing an empty/near-empty experience file — the generator refuses to run
    on one anyway (ai_engine.MIN_EXPERIENCE_CHARS), and a silent empty import
    is exactly the failure this function exists to prevent."""
    from pypdf import PdfReader

    if not pdf_path.exists():
        raise SystemExit(f"Resume PDF not found: {pdf_path}")
    text = "\n".join(page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages).strip()
    if len(text) < MIN_EXPERIENCE_CHARS:
        raise SystemExit(
            f"Only {len(text)} chars of text extracted from {pdf_path} — is it a scanned "
            "image? Export a text-based PDF, or put .txt experience files in "
            f"{PROFILE_DIR / 'experiences'} by hand."
        )

    experiences = PROFILE_DIR / "experiences"
    experiences.mkdir(parents=True, exist_ok=True)
    (experiences / "resume.txt").write_text(text, encoding="utf-8")

    base_resume = PROFILE_DIR / "base_resume.pdf"
    shutil.copyfile(pdf_path, base_resume)
    print(f"Imported {len(text)} chars of experience -> {experiences / 'resume.txt'}")
    print(f"Base resume (fallback) -> {base_resume}")
    return base_resume


async def main() -> None:
    pdf_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_RESUME_PDF
    base_resume = import_resume(pdf_path)

    await aa_db.connect()
    try:
        # Screening answers are the owner's own, given over Telegram — the
        # legacy profile ones are carried over (newer ones live in their own
        # collection, which this script never touches).
        existing = await aa_db.load_config()
        screening_answers = existing.profile.screening_answers if existing else {}
        config = AppConfig(
            profile=UserProfile(
                screening_answers=screening_answers,
                first_name="Suryaansh",
                last_name="Rathinam",
                email="suryaansh2002@gmail.com",
                phone_country_code="+65",
                phone="82782863",
                city="Singapore",
                state="",
                country="Singapore",
                bio=(
                    "Senior AI Engineer with production experience across LLMs, "
                    "agentic AI, RAG, MCP integrations, model fine-tuning, and "
                    "full-stack engineering. Currently building applied AI systems "
                    "within ST Engineering's R&D division. Combines an NUS Masters "
                    "in AI with hands-on delivery of production-grade intelligent "
                    "systems at high-growth startups, backed by three peer-reviewed "
                    "publications."
                ),
                linkedin_url=None,   # fill in manually — see module docstring
                portfolio_url=None,  # fill in manually — see module docstring
                # Your real resume, sent whenever a tailored one fails
                # validation — never an unvalidated generation.
                fallback_resume_path=str(base_resume),
            ),
            # The owner's CURRENT employer — must never be applied to.
            # Matched as whole words/phrases (autoapply/filter.py's
            # _has_phrase), so this also covers subsidiaries like "ST
            # Engineering Aerospace" without blocking "East Engineering".
            company_blacklist=[
                "ST Engineering",
                "STEngineering",
                "Singapore Technologies Engineering",
            ],
            search_criteria=SearchCriteria(
                job_titles=[
                    "AI Engineer",
                    "Machine Learning Engineer",
                    "Backend Engineer",
                    "Full-Stack Engineer",
                ],
                locations=["Singapore", "Remote"],
                remote_only=False,
                salary_min=None,
            ),
            bot=BotConfig(
                # Search platforms only — Greenhouse/Lever/Ashby aren't separate
                # search sources, they're applier targets picked automatically
                # via detect_ats() whenever a search result's apply_url redirects
                # to one of them. LinkedIn needs a manual login first (log in in
                # the browser window when the loop opens it; persists after that).
                #
                # Indeed re-enabled 2026-09-26: the earlier IP block (from an
                # unpaced test run) had expired, and a real visible Chrome
                # loads sg.indeed.com with no challenge. Indeed blocks EVERY
                # headless browser, though: with the headless default below
                # the loop skips Indeed (without contacting it) and says so
                # once per run; use apply_mode="watch" to include it.
                enabled_platforms=["linkedin", "indeed"],
                # Headless by default (owner's call, 2026-10-02). Every job is
                # still review-gated in Telegram. For a visible window — to
                # watch a run, or to include Indeed — set apply_mode="watch".
                apply_mode="review",
                headless=True,
                min_match_score=50,   # location is a hard disqualifier now, so
                                      # this only ranks jobs already in
                                      # Singapore/Remote (see autoapply/filter.py).
                max_applications_per_day=3,        # conservative for a first real run
                delay_between_applications_seconds=60,
                max_pending_reviews=10,  # stop tailoring past 10 unanswered reviews
                # Only these may submit; Greenhouse/Lever/Ashby/Workday hand-offs
                # go to /autoapply manual for now (owner's call, 2026-10-01).
                auto_apply_platforms=["linkedin", "indeed"],
                timezone="Asia/Singapore",  # the day max_applications_per_day counts
                # Active hours. Configured but OFF while testing end to end at
                # night; set enabled=True to only search/apply inside the window.
                schedule=ScheduleConfig(
                    enabled=False,
                    days_of_week=["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                    start_time="08:00",
                    end_time="23:00",
                ),
            ),
            llm=LLMConfig(
                provider="groq",
                api_key=digest_settings.groq_api_key,  # reusing the digest's key
                model="",  # empty = ai_engine.py's DEFAULT_MODELS["groq"] fallback
            ),
        )

        await aa_db.save_config(config)
        # A cloud instance starts with an empty disk: put the files generation
        # depends on in Mongo too (restored at loop start when missing).
        from autoapply import session_store
        uploaded = await session_store.upload_profile_files(PROFILE_DIR)
        print(f"Uploaded for the cloud instance: {', '.join(uploaded) or 'nothing'}")
        print("Saved autoapply AppConfig to Mongo (db=%s)." % aa_db.settings.effective_mongo_db)
        print(f"  Profile: {config.profile.full_name} <{config.profile.email}>")
        print(f"  Job titles: {', '.join(config.search_criteria.job_titles)}")
        print(f"  Locations: {', '.join(config.search_criteria.locations)}")
        print(f"  Platforms: {', '.join(config.bot.enabled_platforms)}, mode={config.bot.apply_mode}, "
              f"headless={config.bot.headless and config.bot.apply_mode != 'watch'}")
        print(f"  Company blacklist: {', '.join(config.company_blacklist)}")
    finally:
        await aa_db.close()


if __name__ == "__main__":
    asyncio.run(main())
