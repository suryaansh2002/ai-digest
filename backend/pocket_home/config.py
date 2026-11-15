from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # POCKET_ prefix: this service is co-hosted inside another FastAPI process whose env has its own names.
    model_config = SettingsConfigDict(env_file=".env", env_prefix="POCKET_", extra="ignore")

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""  # secret key; server-only, never returned or logged
    cors_origins: str = "http://localhost:5173"
    webhook_secret: str = ""
    app_version: str = "dev"
    vapid_public_key: str = ""
    vapid_private_key: str = ""  # server-only
    vapid_subject: str = "mailto:pocket-home@example.com"
    # The hour of the day (0 to 23, in each house's own time zone) when the daily photo reminder goes out.
    reminder_hour: int = Field(default=23, ge=0, le=23)
    # How long after telling your partner you are home before another arrival notification can go (issue #98).
    arrival_cooldown_minutes: int = Field(default=60, ge=1, le=1440)
    # How long after telling your partner you went to bed before another goodnight notification can go (issue #23).
    goodnight_cooldown_minutes: int = Field(default=360, ge=1, le=1440)

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
