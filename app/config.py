from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    # Used for /summarisemath and /ask; falls back to groq_model if unset.
    groq_model_reasoning: str | None = None

    mongo_url: str = "mongodb://localhost:27017"
    mongo_db: str = "ai_digest"

    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    telegram_webhook_secret: str | None = None

    cron_hour: int = 23
    cron_minute: int = 0

    lookback_hours: int = 30
    top_n: int = 12
    min_score: int = 6
    max_per_source: int = 30

    api_key: str | None = None


settings = Settings()
