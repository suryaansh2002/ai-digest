"""AutoApply settings (env) + AppConfig (Mongo-backed user config).

Derived from the original AutoApply's config/settings.py, with two
load-bearing changes:

1. `AppConfig` is a single Mongo document (`config` collection,
   _id="app_config") instead of ~/.autoapply/config.json, and the LLM API key
   is Fernet-encrypted at rest (autoapply/crypto.py) instead of the OS keyring
   — the Telegram side runs on a host with neither a persistent disk nor a
   keyring.
2. Process settings are env vars, `AUTOAPPLY_*`-prefixed. Every one also
   accepts the un-prefixed name the host deployment already uses (MONGO_URL,
   APP_ENV, TODO_TELEGRAM_BOT_TOKEN, TODO_OWNER_USER_ID, GROQ_API_KEY), so the
   package works standalone AND embedded in the ai-digest service unchanged.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Two .env locations, later wins: the current working directory (a host app
# that embeds this package, e.g. ai-digest, run from its own root) and this
# package's repo root (the standalone checkout the Mac runner uses). Real
# environment variables override both.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILES = (".env", str(_REPO_ROOT / ".env"))


class Settings(BaseSettings):
    """Env-only knobs for the autoapply service itself (not the user's AppConfig,
    which is the job-search/profile data below). Co-hosted with sibling bots in one
    process, so every var is AUTOAPPLY_-prefixed to avoid collisions."""

    model_config = SettingsConfigDict(
        env_prefix="AUTOAPPLY_",
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # MongoDB connection (AUTOAPPLY_MONGO_URL, or the host's MONGO_URL).
    mongo_url: str = Field("", validation_alias=AliasChoices("AUTOAPPLY_MONGO_URL", "MONGO_URL"))
    # "prod" selects `mongo_db`, anything else `mongo_db_dev`.
    app_env: str = Field("dev", validation_alias=AliasChoices("AUTOAPPLY_APP_ENV", "APP_ENV"))
    mongo_db: str = "autoapply"
    mongo_db_dev: str = "autoapply_dev"

    # Telegram: the bot that carries /autoapply and receives the bot's
    # messages, and the ONLY account allowed to use it.
    telegram_bot_token: str = Field(
        "", validation_alias=AliasChoices("AUTOAPPLY_TELEGRAM_BOT_TOKEN", "TODO_TELEGRAM_BOT_TOKEN"))
    owner_chat_id: int = Field(
        0, validation_alias=AliasChoices("AUTOAPPLY_OWNER_CHAT_ID", "TODO_OWNER_USER_ID"))

    # Only the seed script uses this (it stores the LLM key, encrypted, in Mongo).
    groq_api_key: str = Field("", validation_alias=AliasChoices("AUTOAPPLY_GROQ_API_KEY", "GROQ_API_KEY"))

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
        return self.mongo_url

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def effective_mongo_db(self) -> str:
        return self.mongo_db if self.is_prod else self.mongo_db_dev

    def is_owner(self, user_id) -> bool:
        """Fails closed: with no owner configured, nobody is the owner."""
        return bool(self.owner_chat_id) and user_id == self.owner_chat_id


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
    # The resume PDF sent as-is with every application (set by
    # scripts/seed_profile.py). The name predates the decision to never
    # tailor the resume; kept so stored settings need no migration.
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


# LinkedIn's "Date posted" filter (f_TPR=r<seconds>): only jobs posted within
# this window. "any" = no filter.
POSTED_WITHIN_SECONDS = {"day": 86_400, "week": 604_800, "month": 2_592_000}
POSTED_WITHIN_CHOICES = ("day", "week", "month", "any")


class SearchCriteria(BaseModel):
    job_titles: list[str]
    locations: list[str]
    remote_only: bool = False
    salary_min: int | None = None
    keywords_include: list[str] = []
    keywords_exclude: list[str] = []
    experience_levels: list[str] = ["mid", "senior"]
    # LinkedIn only: day | week | month | any (POSTED_WITHIN_SECONDS).
    posted_within: str = "any"
    # LinkedIn only: ask for Easy Apply postings (f_AL=true). About 60% of
    # unfiltered results hand off to company sites and can only land on the
    # manual list, each costing a job-page visit to find that out.
    easy_apply_only: bool = True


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
    # Indeed is on hold (2026-10-08): it refuses the bot's browser with a
    # "Verify you are human" check, even when a person ticks it. See
    # docs/decisions.md. Add "indeed" back once `login.py indeed --verify` clears.
    enabled_platforms: list[str] = ["linkedin"]
    min_match_score: int = 75
    # Conservative default (was 50): a deploy that never ran the seed must not
    # be able to send 50 real applications a day.
    max_applications_per_day: int = 5
    delay_between_applications_seconds: int = 45
    search_interval_seconds: int = 1800
    apply_mode: str = "review"  # "full_auto" | "review" | "watch" — start in review (plan Phase 5.5)
    # Headless by default (2026-10-02, owner's call — a headless LinkedIn
    # Easy Apply dry run was verified end to end). "watch" mode always shows
    # the window, whatever this says. Indeed only works with a window, so its
    # part of each run always gets one (bot_loop._headless_for).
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
    # Trial runs: stop SEARCHING once this many jobs have been queued for
    # review in one run (approvals are still applied). None = no cap.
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
