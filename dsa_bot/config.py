"""Environment-backed configuration.

All secrets come from the environment (loaded from a local, gitignored ``.env`` in
development; from Fly secrets in production). Nothing here is ever logged.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

# Load .env once, if present. In production (Fly) there is no .env and the real
# values are already in the process environment, so this is a harmless no-op.
load_dotenv()

# The single global timezone for the whole service: every "day", streak,
# assignment date and cron fire time is computed in this zone (instructions §v1).
SGT = ZoneInfo("Asia/Singapore")


def _require(name: str, value: str | None) -> str:
    if not value:
        raise RuntimeError(
            f"Required environment variable {name} is not set. "
            f"Copy .env.example to .env and fill it in (or set Fly secrets)."
        )
    return value


class Settings:
    """Typed view over the environment. Instantiated lazily via ``get_settings``."""

    def __init__(self) -> None:
        self.telegram_bot_token: str = os.getenv("DSA_TELEGRAM_BOT_TOKEN", "")
        self.telegram_webhook_secret: str = os.getenv("DSA_TELEGRAM_WEBHOOK_SECRET", "")
        self.mongo_url: str = os.getenv("DSA_MONGO_URL", "")
        self.mongo_db: str = os.getenv("DSA_MONGO_DB", "dsa_bot")
        self.api_key: str = os.getenv("DSA_API_KEY", "")
        self.admin_password: str = os.getenv("DSA_ADMIN_PASSWORD", "")  # gates the /admin dashboard
        self.tz_name: str = os.getenv("DSA_TZ", "Asia/Singapore")
        self.groq_api_key: str = os.getenv("DSA_GROQ_API_KEY", "")  # optional, v1 unused

        # Cron times (SGT). Overridable for tests/tuning; defaults per instructions.
        self.morning_hour: int = int(os.getenv("DSA_MORNING_HOUR", "9"))
        self.morning_minute: int = int(os.getenv("DSA_MORNING_MINUTE", "30"))
        self.evening_hour: int = int(os.getenv("DSA_EVENING_HOUR", "22"))
        self.evening_minute: int = int(os.getenv("DSA_EVENING_MINUTE", "0"))

        # Daily draw size (tuning knob; spec default is 2 random + 1 POTD).
        self.daily_random_count: int = int(os.getenv("DSA_DAILY_RANDOM_COUNT", "2"))

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tz_name)

    @property
    def telegram_api_base(self) -> str:
        return f"https://api.telegram.org/bot{self.telegram_bot_token}"

    def require_telegram(self) -> str:
        return _require("TELEGRAM_BOT_TOKEN", self.telegram_bot_token)

    def require_mongo(self) -> str:
        return _require("MONGO_URL", self.mongo_url)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


# --- SGT day helpers (all date logic lives in Asia/Singapore) ---

def now_sgt() -> datetime:
    """Current wall-clock time in Singapore."""
    return datetime.now(SGT)


def sgt_date(dt: datetime | None = None) -> date:
    """The SGT calendar date for ``dt`` (or now)."""
    if dt is None:
        return now_sgt().date()
    return dt.astimezone(SGT).date()


def today_str(dt: datetime | None = None) -> str:
    """Today's SGT date as ``YYYY-MM-DD`` (the ``daily_assignments.date`` key)."""
    return sgt_date(dt).isoformat()
