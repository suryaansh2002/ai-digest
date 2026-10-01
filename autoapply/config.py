"""AutoApply settings (env) + AppConfig (Mongo-backed user config).

Ported from the forked AutoApply's config/settings.py. Two things changed on the
port, both load-bearing:

1. `AppConfig` used to be a JSON file at ~/.autoapply/config.json, with the LLM
   API key optionally moved into the OS keyring. Render's free tier has no
   persistent disk and no OS keyring, so `AppConfig` now lives as a single
   document in the `config` Mongo collection (_id="app_config"), and the LLM
   API key is Fernet-encrypted at rest with autoapply/crypto.py instead of
   relying on keyring. See CLAUDE.md's "Planned: AutoApply merge" section.
2. Secrets/tuning that used to be CLI args or config.json now follow this
   repo's existing convention (see todo_bot/config.py): an env-prefixed
   pydantic-settings class, `AUTOAPPLY_*`.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import settings as digest_settings

# Anchored to the repo root (this file lives at autoapply/config.py), NOT a bare
# ".env" — app/ and todo_bot/ both use a bare path and silently fall back to
# field defaults when run from anywhere else (CLAUDE.md's "anchors env_file to
# the repo root" note documents this biting todo_bot once already). Avoiding
# that footgun here rather than repeating it in a third module.
_REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Env-only knobs for the autoapply service itself (not the user's AppConfig,
    which is the job-search/profile data below). Co-hosted with sibling bots in one
    process, so every var is AUTOAPPLY_-prefixed to avoid collisions."""

    model_config = SettingsConfigDict(
        env_prefix="AUTOAPPLY_",
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Same Atlas cluster as the rest of this service ("MongoDB Atlas as the sole
    # datastore" — see the plan doc). Empty means "reuse the digest's MONGO_URL";
    # only set AUTOAPPLY_MONGO_URL if autoapply ever needs to point elsewhere.
    mongo_url: str = ""
    mongo_db: str = "autoapply"
    mongo_db_dev: str = "autoapply_dev"

    # Fernet key (44-char urlsafe-base64 string from `Fernet.generate_key()`) used
    # to encrypt the LLM API key in Mongo and the browser session blob in GridFS.
    # REQUIRED before any encrypted write; see autoapply/crypto.py.
    encryption_key: str = ""

    # Bearer token required on every /autoapply/api/* route (see deps.py).
    # Deliberately FAILS CLOSED when empty — unlike the digest's own API_KEY,
    # which fails open for POST /run. This can trigger real job applications
    # and expose the profile/resume data, so an unset key disables the API
    # rather than leaving it open (same reasoning as GH_API_KEY; see the
    # gh_approver section above).
    api_key: str = ""

    @property
    def effective_mongo_url(self) -> str:
        return self.mongo_url or digest_settings.mongo_url

    @property
    def effective_mongo_db(self) -> str:
        return self.mongo_db if digest_settings.is_prod else self.mongo_db_dev


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


# ---------------------------------------------------------------------------
# AppConfig — the user's job-search profile/config. Unchanged from AutoApply's
# original models except: no keyring, no local-file load/save (see db.py's
# load_config/save_config, which persist this to Mongo instead).
# ---------------------------------------------------------------------------

class UserProfile(BaseModel):
    first_name: str
    last_name: str
    email: str
    phone_country_code: str = "+1"
    phone: str
    address_line1: str = ""
    address_line2: str = ""
    city: str
    state: str
    zip_code: str = ""
    country: str = "United States"
    bio: str
    linkedin_url: str | None = None
    portfolio_url: str | None = None
    fallback_resume_path: str | None = None
    screening_answers: dict = {}

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def location(self) -> str:
        parts = [self.city, self.state]
        loc = ", ".join(p for p in parts if p)
        if self.country and self.country != "United States":
            loc = f"{loc}, {self.country}" if loc else self.country
        return loc

    @property
    def phone_full(self) -> str:
        if self.phone_country_code and not self.phone.startswith("+"):
            return f"{self.phone_country_code}{self.phone}"
        return self.phone

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_fields(cls, data):
        """Accept the original tool's old config format (full_name/location strings)."""
        if isinstance(data, dict):
            if "full_name" in data and "first_name" not in data:
                parts = data.pop("full_name", "").split(None, 1)
                data["first_name"] = parts[0] if parts else ""
                data["last_name"] = parts[1] if len(parts) > 1 else ""
            if "location" in data and "city" not in data:
                loc = data.pop("location", "")
                parts = [p.strip() for p in loc.split(",")]
                data["city"] = parts[0] if parts else ""
                data["state"] = parts[1] if len(parts) > 1 else ""
                if len(parts) > 2:
                    data["country"] = parts[2]
        return data


class SearchCriteria(BaseModel):
    job_titles: list[str]
    locations: list[str]
    remote_only: bool = False
    salary_min: int | None = None
    keywords_include: list[str] = []
    keywords_exclude: list[str] = []
    experience_levels: list[str] = ["mid", "senior"]


class ScheduleConfig(BaseModel):
    enabled: bool = False
    days_of_week: list[str] = ["mon", "tue", "wed", "thu", "fri"]
    start_time: str = "09:00"  # HH:MM in 24-hour local time
    end_time: str = "17:00"    # HH:MM in 24-hour local time


class LLMConfig(BaseModel):
    provider: str = ""  # "groq" | "anthropic" | "openai" | "google" | "deepseek"
    api_key: str = ""
    model: str = ""  # empty = use the provider's default (see ai_engine.py)


class ResumeReuseConfig(BaseModel):
    enabled: bool = True
    min_score: float = 0.0
    min_experience_bullets: int = 6
    scoring_method: str = "auto"  # "tfidf" | "onnx" | "auto"
    cover_letter_strategy: str = "generate"  # "generate" | "template"


class LatexConfig(BaseModel):
    template: str = "classic"
    font_family: str = "helvetica"
    font_size: int = 11
    margin: str = "0.75in"


class BotConfig(BaseModel):
    enabled_platforms: list[str] = ["linkedin", "indeed"]
    min_match_score: int = 75
    # Conservative default (was 50): a deploy that never ran the seed must not
    # be able to send 50 real applications a day.
    max_applications_per_day: int = 5
    delay_between_applications_seconds: int = 45
    search_interval_seconds: int = 1800
    apply_mode: str = "review"  # "full_auto" | "review" | "watch" — start in review (plan Phase 5.5)
    # Headless by default (2026-10-02, owner's call — a headless LinkedIn
    # Easy Apply dry run was verified end to end). "watch" mode always shows
    # the window, whatever this says. Indeed only works with a window: it is
    # skipped (without being contacted) while headless.
    headless: bool = True
    watch_mode: bool = False  # deprecated: use apply_mode
    cover_letter_enabled: bool = True
    cover_letter_template: str = ""
    schedule: ScheduleConfig = ScheduleConfig()
    # Local day for max_applications_per_day, and the schedule's hours (see
    # autoapply/schedule.py).
    timezone: str = "Asia/Singapore"
    # Review queue cap (2026-09-28): past this many unanswered reviews the
    # loop stops generating new ones (no more LLM spend or Telegram noise)
    # but keeps applying approved ones. Jobs skipped for this are NOT
    # recorded, so they come back once the queue has room.
    max_pending_reviews: int = 10
    # Which appliers may actually submit. Others (Greenhouse/Lever/Ashby/
    # Workday) are routed to the manual list. 2026-10-01: LinkedIn + Indeed only.
    auto_apply_platforms: list[str] = ["linkedin", "indeed"]
    # Trial runs: stop SEARCHING once this many jobs have been tailored and
    # queued in one run (approvals are still applied). None = no cap.
    max_reviews_per_run: int | None = None


class AppConfig(BaseModel):
    profile: UserProfile
    search_criteria: SearchCriteria
    bot: BotConfig = BotConfig()
    llm: LLMConfig = LLMConfig()
    resume_reuse: ResumeReuseConfig = ResumeReuseConfig()
    latex: LatexConfig = LatexConfig()
    company_blacklist: list[str] = []
    version: str = "2.0"
