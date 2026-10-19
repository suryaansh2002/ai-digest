"""Configuration for the WhatsApp message scheduler, read from environment / .env.

Own vars use a ``WA_`` prefix. The shared ones (``MONGO_URL``, ``APP_ENV``, the digest bot's
``TELEGRAM_*`` used for alerts) are read under their existing names via validation aliases,
so nothing new has to be set in Render for them.

``env_file`` is anchored to the repo root, like gh_approver/: a bare ``".env"`` silently falls
back to field defaults when a script runs from another directory (bit the to-do bot 2026-09-14).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WA_",
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Protects the /wa endpoints, sent as `x-api-key`. Fails CLOSED when empty: these
    # endpoints send WhatsApp messages from the owner's personal number.
    api_key: str = ""

    # Opt-in for the sender loop (render.yaml sets it). Also needs crons_allowed_here(), so a
    # local server never sends even with this set — unless DEV_RUN_SCHEDULERS=1.
    enabled: bool = False

    # Same convention as the digest: prod -> "whatsapp", anything else -> "whatsapp_dev".
    # The paired session lives in this database, so a dev pairing can never be picked up by
    # production or vice versa.
    app_env: str = Field(default="dev", validation_alias=AliasChoices("APP_ENV"))
    mongo_url: str = Field(default="mongodb://localhost:27017",
                           validation_alias=AliasChoices("WA_MONGO_URL", "MONGO_URL"))
    mongo_db_override: str = Field(default="", validation_alias=AliasChoices("WA_MONGO_DB"))

    # Alerts + send confirmations go to the owner's chat through the digest bot.
    telegram_bot_token: str = Field(default="", validation_alias=AliasChoices("TELEGRAM_BOT_TOKEN"))
    telegram_chat_id: str = Field(default="", validation_alias=AliasChoices("TELEGRAM_CHAT_ID"))

    # Used only to echo times back in a readable zone; stored times are always UTC.
    display_timezone: str = "Asia/Singapore"

    poll_seconds: int = 30
    # A connect is forced when the last one is older than this, so the linked device stays
    # alive between rare sends and a dead session is noticed before a real message is due.
    keepalive_hours: int = 72
    # A pending message this overdue is failed + reported instead of sent late.
    max_late_minutes: int = 60
    # The sender child is killed if it runs longer than this.
    child_timeout_seconds: int = 300

    @property
    def mongo_db(self) -> str:
        if self.mongo_db_override:
            return self.mongo_db_override
        return "whatsapp" if self.app_env.strip().lower() == "prod" else "whatsapp_dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
