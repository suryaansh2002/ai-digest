"""Application configuration, read from environment / .env via pydantic-settings."""
from __future__ import annotations

import os
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_times(raw: str) -> list[tuple[int, int]]:
    """Parse "HH:MM,HH:MM" into (hour, minute) pairs; bad entries are skipped."""
    out: list[tuple[int, int]] = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            h, m = part.split(":")
            hour, minute = int(h), int(m)
        except ValueError:
            continue
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            out.append((hour, minute))
    return out


class Settings(BaseSettings):
    # Co-hosted with sibling bots in one process: every var is read with a TODO_ prefix
    # (e.g. TODO_TELEGRAM_BOT_TOKEN) so it can't collide with the other apps' env vars.
    model_config = SettingsConfigDict(
        env_prefix="TODO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Required
    groq_api_key: str = ""
    mongo_url: str = ""
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""

    # The bot is OPEN: anyone who finds it can use it. The former
    # TODO_ALLOWED_USER_IDS allowlist was removed on 2026-09-14 when multi-user
    # support landed. This id is NOT an access gate — it only marks who may run
    # the owner-only /users view. 0 disables that command entirely.
    owner_user_id: int = 0

    # Optional / tuning
    mongo_db: str = "voice_todo"
    groq_transcribe_model: str = "whisper-large-v3-turbo"
    # Groq DECOMMISSIONED llama-3.3-70b-versatile (verified against GET /v1/models on
    # 2026-09-14: not in the account's model list), which silently 404'd every
    # intent-parse call. gpt-oss-20b is the digest's default and supports the JSON
    # mode _run_llm_loop requires. 120b (the digest's reasoning model) is used here
    # rather than 20b for better intent understanding on messy voice transcripts.
    # NOTE: this default is overridden by TODO_GROQ_LLM_MODEL, which IS set in the
    # Render dashboard — fix it there too.
    groq_llm_model: str = "openai/gpt-oss-120b"
    # Every new user is assumed to be in Singapore. This is not cosmetic: today_for_tz()
    # resolves relative dates ("by Friday") against it, and it matches reminder_tz below,
    # so the single global reminder cron fires at the right local time for everyone.
    # Individuals can still override with /tz.
    default_tz: str = "Asia/Singapore"
    api_key: str = ""
    llm_temperature: float = 0.1

    # Groq pricing for cost tracking (USD). Defaults are Groq's public list prices
    # as of mid-2026; override via env if they change so estimates stay accurate.
    groq_whisper_usd_per_hour: float = 0.04
    groq_llm_usd_per_1m_input: float = 0.59
    groq_llm_usd_per_1m_output: float = 0.79

    # Daily reminder cron (APScheduler). Times are HH:MM in reminder_tz, comma-separated.
    enable_reminders: bool = True
    reminder_tz: str = "Asia/Singapore"
    reminder_times: str = "08:00,21:00"

    # Habit cards are scheduled SEPARATELY from the task reminders above. The task
    # nags are a list of what you have not done; the habit card is one actionable
    # thing you tick. Conflating them would resurrect the nagging that got the
    # reminders switched off in the first place.
    enable_habit_cards: bool = True
    habit_card_times: str = "08:00,21:00"

    @property
    def reminder_time_list(self) -> list[tuple[int, int]]:
        """Parsed (hour, minute) pairs from reminder_times; bad entries skipped."""
        return _parse_times(self.reminder_times)

    @property
    def habit_card_time_list(self) -> list[tuple[int, int]]:
        return _parse_times(self.habit_card_times)

    def is_owner(self, user_id: int) -> bool:
        """Owner-only surfaces (/users). Never an access gate — the bot is open."""
        return bool(self.owner_user_id) and user_id == self.owner_user_id

    @field_validator("default_tz")
    @classmethod
    def _validate_tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError, KeyError):
            return "UTC"
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def crons_allowed_here() -> bool:
    """Same rule as ``app.config.crons_allowed_here`` (the dev-cron guard added
    2026-09-28): crons run only when APP_ENV=prod, or with DEV_RUN_SCHEDULERS=1.

    Replicated rather than imported so a standalone ``uvicorn todo_bot.main:app``
    boot does not have to construct the digest's Settings (which requires its
    secrets). Keep the two in lock-step — tests/test_dev_cron_guard.py checks they
    agree. This bot's jobstore is SHARED with prod (TODO_MONGO_DB is not
    APP_ENV-isolated), so a dev boot must neither start nor purge it.
    """
    if os.environ.get("APP_ENV", "dev").strip().lower() == "prod":
        return True
    return os.environ.get("DEV_RUN_SCHEDULERS", "").strip().lower() in ("1", "true", "yes")
