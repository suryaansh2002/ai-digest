import logging
from datetime import date, datetime, timezone as _tz
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)

CONFIG_FILE = Path(__file__).resolve().parent.parent / "config.yaml"


def _load_config() -> dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r") as f:
            return yaml.safe_load(f) or {}
    return {}


class Settings(BaseSettings):
    """Secrets are read from the environment / .env. All non-secret tuning is
    read from config.yaml (passed in at construction, which takes priority over
    env so behavioural config lives in one committed file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- secrets: environment / .env only ---
    groq_api_key: str
    mongo_url: str = "mongodb://localhost:27017"
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    telegram_webhook_secret: str | None = None
    api_key: str | None = None

    # --- tuning: config.yaml (defaults here are the fallback if the file omits a key) ---
    groq_model: str = "llama-3.3-70b-versatile"
    groq_model_reasoning: str | None = None
    mongo_db: str = "ai_digest"
    cron_hour: int = 23
    cron_minute: int = 0
    business_cron_hour: int = 23
    business_cron_minute: int = 30
    lookback_hours: int = 30
    lookback_overrides: list[dict] = []
    top_n: int = 10
    min_score: int = 8
    strong_score: int = 8
    min_strong: int = 5
    max_per_source: int = 30
    timezone: str = "Asia/Singapore"
    source_weights: list[dict] = [
        {
            "match": [
                "Anthropic", "OpenAI", "DeepMind", "Google Research",
                "Microsoft Research", "Meta AI", "Mistral", "xAI",
                "DeepSeek", "Hugging Face",
            ],
            "weight": 12,
        },
        {"match": ["arXiv"], "weight": 6},
        {"match": ["Medium"], "weight": 3},
    ]
    recency_boost_max: float = 5
    max_per_source_digest: int = 3
    source_quality_penalties: list[dict] = [{"match": ["Medium"], "penalty": 20}]


_cfg = _load_config()
settings = Settings(**{k: v for k, v in _cfg.items() if k in Settings.model_fields})


def local_now() -> datetime:
    """Current time in the configured display timezone (falls back to UTC)."""
    try:
        tz = ZoneInfo(settings.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        log.warning("unknown timezone %r; using UTC", settings.timezone)
        tz = _tz.utc
    return datetime.now(tz)


def local_today() -> date:
    """Today's date in the configured display timezone."""
    return local_now().date()
