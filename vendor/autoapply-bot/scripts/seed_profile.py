"""Seed (or re-seed) AutoApply from profile.yaml: your profile, search
targets, company blacklist and bot settings into Mongo, plus your real
resume (sent as-is with every application) and its text, which grounds every
cover letter.

    python scripts/seed_profile.py                 # uses ./profile.yaml
    python scripts/seed_profile.py path/to/profile.yaml

Copy profile.example.yaml to profile.yaml (git-ignored — it holds your
personal details) and edit it first.

Re-running overwrites the whole settings document, so profile.yaml is the
source of truth: changes made with `/autoapply set` are reverted by a re-seed.
Screening answers you gave in Telegram are kept (they live in their own
collection; old-style answers in the profile are carried over).

What it writes:
- `.autoapply_local/profile/experiences/resume.txt` — your resume's text,
  which grounds the cover letter. The generator refuses to run without it
  (ai_engine.MIN_EXPERIENCE_CHARS): an early version generated from an
  empty folder and produced an invented cover-letter metric.
- `.autoapply_local/profile/base_resume.pdf` — your real resume, sent as-is
  with every application.
- Both files are also uploaded to Mongo, so a machine with an empty disk can
  restore them.
"""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from autoapply import db as aa_db  # noqa: E402
from autoapply import session_store  # noqa: E402
from autoapply.ai_engine import MIN_EXPERIENCE_CHARS  # noqa: E402
from autoapply.bot_loop import LOCAL_DATA_DIR  # noqa: E402
from autoapply.config import (  # noqa: E402
    AppConfig,
    BotConfig,
    LLMConfig,
    ScheduleConfig,
    SearchCriteria,
    UserProfile,
    settings,
)

PROFILE_DIR = LOCAL_DATA_DIR / "profile"

# Platforms the docs put on hold (README "Platforms", docs/decisions.md
# "Indeed"). Seeding them is allowed, but it should never happen unnoticed:
# a re-seed from an old profile.yaml silently turned Indeed back on once.
ON_HOLD_PLATFORMS = {
    "indeed": ("Indeed is on hold: its 'Verify you are human' check refuses the bot's browser. "
               "Re-test with scripts/login.py indeed --verify before enabling it."),
}


def on_hold_warnings(bot: BotConfig) -> list[str]:
    """One warning per on-hold platform found in enabled_platforms or
    auto_apply_platforms."""
    warnings = []
    for platform, why in ON_HOLD_PLATFORMS.items():
        where = [name for name, value in (("enabled_platforms", bot.enabled_platforms),
                                          ("auto_apply_platforms", bot.auto_apply_platforms))
                 if platform in value]
        if where:
            warnings.append(f"WARNING: '{platform}' is in {' and '.join(where)}. {why}")
    return warnings


def import_resume(pdf_path: Path) -> Path:
    """Resume text -> experiences/resume.txt, PDF -> base_resume.pdf. Fails
    loudly instead of writing a (near-)empty experience file."""
    from pypdf import PdfReader

    if not pdf_path.exists():
        raise SystemExit(f"Resume PDF not found: {pdf_path} (profile.yaml: resume_pdf)")
    text = "\n".join(page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages).strip()
    if len(text) < MIN_EXPERIENCE_CHARS:
        raise SystemExit(
            f"Only {len(text)} chars of text extracted from {pdf_path} — is it a scanned image? "
            f"Export a text-based PDF, or put .txt files in {PROFILE_DIR / 'experiences'} by hand.")
    experiences = PROFILE_DIR / "experiences"
    experiences.mkdir(parents=True, exist_ok=True)
    (experiences / "resume.txt").write_text(text, encoding="utf-8")
    base_resume = PROFILE_DIR / "base_resume.pdf"
    shutil.copyfile(pdf_path, base_resume)
    print(f"Imported {len(text)} chars of experience -> {experiences / 'resume.txt'}")
    print(f"Base resume (fallback) -> {base_resume}")
    return base_resume


def build_config(data: dict, base_resume: Path, screening_answers: dict) -> AppConfig:
    p, search, bot = data.get("profile") or {}, data.get("search") or {}, data.get("bot") or {}
    schedule = bot.pop("schedule", None) or {}
    llm = data.get("llm") or {}
    return AppConfig(
        profile=UserProfile(
            screening_answers=screening_answers,
            fallback_resume_path=str(base_resume),
            **p,
        ),
        company_blacklist=data.get("company_blacklist") or [],
        search_criteria=SearchCriteria(**search),
        bot=BotConfig(schedule=ScheduleConfig(**schedule), **bot),
        llm=LLMConfig(
            provider=llm.get("provider", "groq"),
            api_key=llm.get("api_key") or settings.groq_api_key,
            model=llm.get("model", ""),
        ),
    )


async def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "profile.yaml"
    if not path.exists():
        raise SystemExit(f"{path} not found — copy profile.example.yaml to profile.yaml and edit it.")
    data = yaml.safe_load(path.read_text()) or {}
    base_resume = import_resume(Path(data.get("resume_pdf", "")).expanduser())

    await aa_db.connect()
    try:
        existing = await aa_db.load_config()
        config = build_config(data, base_resume,
                              existing.profile.screening_answers if existing else {})
        if not config.llm.api_key:
            raise SystemExit("No LLM API key: set GROQ_API_KEY (or llm.api_key in profile.yaml).")
        await aa_db.save_config(config)
        uploaded = await session_store.upload_profile_files(PROFILE_DIR)
        b = config.bot
        print(f"Saved settings to Mongo (db={settings.effective_mongo_db}).")
        print(f"  Profile: {config.profile.full_name} <{config.profile.email}>")
        print(f"  Titles: {', '.join(config.search_criteria.job_titles)}")
        print(f"  Locations: {', '.join(config.search_criteria.locations)}")
        print(f"  Platforms: {', '.join(b.enabled_platforms)} (submit via {', '.join(b.auto_apply_platforms)}), "
              f"mode={b.apply_mode}, headless={b.headless and b.apply_mode != 'watch'}, {b.max_applications_per_day}/day")
        print(f"  Blacklist: {', '.join(config.company_blacklist) or '—'}")
        print(f"  Uploaded to Mongo: {', '.join(uploaded) or 'nothing'}")
        for warning in on_hold_warnings(b):
            print(f"\n{warning}")
    finally:
        await aa_db.close()


if __name__ == "__main__":
    asyncio.run(main())
