"""Application configuration, read from environment / .env via pydantic-settings."""
from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Security — comma-separated Telegram user ids allowed to use the bot.
    allowed_user_ids: str = ""

    # Optional / tuning
    mongo_db: str = "voice_todo"
    groq_transcribe_model: str = "whisper-large-v3-turbo"
    groq_llm_model: str = "llama-3.3-70b-versatile"
    default_tz: str = "UTC"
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

    @property
    def reminder_time_list(self) -> list[tuple[int, int]]:
        """Parsed (hour, minute) pairs from reminder_times; bad entries skipped."""
        out: list[tuple[int, int]] = []
        for part in self.reminder_times.split(","):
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

    @property
    def allowed_ids(self) -> set[int]:
        """Parsed allowlist of Telegram numeric user ids."""
        ids: set[int] = set()
        for part in self.allowed_user_ids.split(","):
            part = part.strip()
            if part:
                try:
                    ids.add(int(part))
                except ValueError:
                    pass
        return ids

    def is_allowed(self, user_id: int) -> bool:
        """An empty allowlist denies everyone (fail closed)."""
        return user_id in self.allowed_ids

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
