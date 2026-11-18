"""Configuration for the Claude Code <-> Telegram bridge, read from environment / .env.

The bridge has its OWN Telegram bot (never reuse TELEGRAM_BOT_TOKEN or the to-do/trading
bots'), so every var is spelled out with an explicit alias rather than a shared prefix:
the names are the ones in claude-telegram-bridge-spec.md, except the webhook secret, which
is ``TELEGRAM_BRIDGE_WEBHOOK_SECRET`` because ``TELEGRAM_WEBHOOK_SECRET`` already belongs to
the digest bot's webhook in this same process.

``env_file`` is anchored to the repo root (see gh_approver/config.py for why).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # The bridge's dedicated bot. Never logged.
    bot_token: str = Field(default="", validation_alias=AliasChoices("TELEGRAM_BRIDGE_BOT_TOKEN"))
    # The ONLY chat allowed to influence a session. Empty => every update is dropped.
    chat_id: str = Field(default="", validation_alias=AliasChoices("TELEGRAM_BRIDGE_CHAT_ID"))
    # Mac hook -> here (X-Bridge-Secret). Empty => /claude/notify and /claude/reply fail CLOSED.
    shared_secret: str = Field(default="", validation_alias=AliasChoices("BRIDGE_SHARED_SECRET"))
    # Telegram -> here (X-Telegram-Bot-Api-Secret-Token). Empty => the webhook fails CLOSED.
    webhook_secret: str = Field(default="",
                                validation_alias=AliasChoices("TELEGRAM_BRIDGE_WEBHOOK_SECRET"))
    # A session is "waiting" if its hook polled within this many seconds.
    waiting_window_seconds: int = Field(
        default=30, validation_alias=AliasChoices("BRIDGE_WAITING_WINDOW_SECONDS"))

    # Same convention as the digest/WhatsApp scheduler: prod -> "claude_bridge", else
    # "claude_bridge_dev", so a local run can never read or write production sessions.
    app_env: str = Field(default="dev", validation_alias=AliasChoices("APP_ENV"))
    mongo_url: str = Field(default="mongodb://localhost:27017",
                           validation_alias=AliasChoices("BRIDGE_MONGO_URL", "MONGO_URL"))
    mongo_db_override: str = Field(default="", validation_alias=AliasChoices("BRIDGE_MONGO_DB"))

    max_body_bytes: int = 64 * 1024  # notify bodies above this are rejected (413)

    @property
    def mongo_db(self) -> str:
        if self.mongo_db_override:
            return self.mongo_db_override
        return "claude_bridge" if self.app_env.strip().lower() == "prod" else "claude_bridge_dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
