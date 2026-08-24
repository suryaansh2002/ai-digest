import logging
import os
from datetime import date, datetime, timezone as _tz
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)

# Repo root (config.py lives at app/config.py, so parent.parent is the root) and the committed
# config dir. Other modules MUST resolve config/source files via CONFIG_DIR, not their own
# `__file__` (which moves when a module is relocated — that bit us in the 2026-06 reorg).
REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "config.yaml"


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
    # Admin API + dashboard (operator tooling). Falls back to api_key if unset.
    admin_key: str | None = None
    # Phase 2 web/auth: HMAC secret for magic-link + telegram-bind tokens, in-house SMTP for
    # transactional email (no third-party email API), and the public base URL baked into links.
    # Env/.env only.
    auth_secret: str | None = None
    # In-house email via SMTP (e.g. a mailbox + app password). No custom domain yet — until one
    # is added, send from whatever the SMTP account allows and set web_base_url to the Vercel URL.
    smtp_host: str | None = None
    smtp_port: int = 587                      # 587 STARTTLS (default) or 465 implicit SSL
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    email_from: str | None = None             # e.g. "Thout <you@gmail.com>"
    web_base_url: str | None = None           # the Next.js site (Vercel URL for now)
    telegram_bot_username: str | None = None  # for the /start deep-link (no leading @)

    # --- environment selector: ENV ONLY (deliberately NOT in config.yaml, which
    #     would override env and defeat the switch). Defaults to "dev" so any local
    #     run is isolated from prod; the Render deploy MUST set APP_ENV=prod. ---
    app_env: str = "dev"
    # Database used when app_env != "prod". Same Atlas cluster, separate namespace
    # (verified writable), so local development can never mutate the live DB.
    mongo_db_dev: str = "ai_digest_dev"
    # Billing gate (Telegram-first). OFF for now: completing onboarding is enough to be
    # entitled (no payment). Flip ON (dashboard runtime toggle) so entitlement also requires
    # paid.active OR comp. See docs/PAYMENTS.md.
    billing_enabled: bool = False
    # --- manual PayNow billing (env/.env only; keep personal details out of git) ---
    paynow_id: str | None = None          # PayNow proxy payers send to, e.g. +6582782863
    paynow_payee_name: str | None = None  # name shown in the pay instructions
    paynow_qr: str | None = "assets/paynow-10.jpeg"  # repo-relative path to a QR image (or None)
    pay_link: str | None = None           # optional clickable pay link (PayLah!/HitPay), shown as a button
    support_handle: str | None = None     # Telegram @handle shown for payment help, e.g. @suryaansh28
    # --- India / UPI (the user picks region before any QR is shown) ---
    upi_id: str | None = "suryaansh28@okhdfcbank"   # UPI VPA payers send to (India)
    upi_qr: str | None = "assets/ind-upi-qr.png"    # repo-relative path to the UPI QR image (or None)
    upi_price: float | None = 750         # INR amount shown in the UPI prompt (≈ SGD 10)
    upi_currency: str = "INR"
    # Comma-separated chat_ids that always bypass billing (internal users / friends).
    comp_chat_ids: str | None = None

    # --- tuning: config.yaml (defaults here are the fallback if the file omits a key) ---
    groq_model: str = "llama-3.3-70b-versatile"
    groq_model_reasoning: str | None = None
    mongo_db: str = "ai_digest"
    # Master cron switch for the whole process. OFF = nothing is scheduled: no daily
    # digests, no weekly report, no renewals sweep, and no DSA / to-do reminder sends.
    # Startup also purges the persisted APScheduler jobstores so a stale job can't fire
    # later. Flip to true here (config/config.yaml) + redeploy to bring the crons back.
    scheduler_enabled: bool = False
    cron_hour: int = 23
    cron_minute: int = 0
    business_cron_hour: int = 23
    business_cron_minute: int = 30
    # Weekly personalized report cadence (UTC). Default Mon 00:30 UTC = 08:30 SGT Monday.
    weekly_cron_day_of_week: str = "mon"
    weekly_cron_hour: int = 0
    weekly_cron_minute: int = 30
    # Subscription terms (manual PayNow billing).
    sub_price: float = 10
    sub_currency: str = "SGD"
    sub_period_days: int = 30
    renewal_lead_days: int = 3   # DM a renewal nudge this many days before expiry
    renewal_cron_hour: int = 1   # daily renewal/expiry sweep (UTC) — 01:00 UTC = 09:00 SGT
    renewal_cron_minute: int = 0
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

    @property
    def comp_chat_id_set(self) -> set[int]:
        """Parsed `comp_chat_ids` (CSV) → set of int chat_ids that always bypass billing."""
        out: set[int] = set()
        for part in (self.comp_chat_ids or "").replace(";", ",").split(","):
            part = part.strip()
            if part:
                try:
                    out.add(int(part))
                except ValueError:
                    pass
        return out

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def effective_mongo_db(self) -> str:
        """The database to actually use: the prod DB only when APP_ENV=prod,
        otherwise the isolated dev DB. Everything (collections + the APScheduler
        jobstore) keys off this, so a dev run cannot read or write prod state."""
        return self.mongo_db if self.is_prod else self.mongo_db_dev


_cfg = _load_config()
settings = Settings(**{k: v for k, v in _cfg.items() if k in Settings.model_fields})

if settings.app_env not in ("dev", "prod"):
    raise ValueError(
        f"APP_ENV must be 'dev' or 'prod', got {settings.app_env!r}. "
        "Refusing to start to avoid an ambiguous database target."
    )

# Deployment guard: in a hosted environment, APP_ENV must be set EXPLICITLY. Otherwise it
# defaults to "dev" and the service silently serves the dev DB — real users stop getting
# anything with no error (this exact outage happened once: APP_ENV was missing on Render, so
# prod ran against ai_digest_dev for days). Crash loudly instead of failing silent. Detected via
# Render's injected env vars; local runs (no RENDER*) keep defaulting to dev as intended.
_on_render = bool(os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID")
                  or os.environ.get("RENDER_SERVICE_NAME"))
if _on_render and not os.environ.get("APP_ENV"):
    raise RuntimeError(
        "APP_ENV is not set, but this looks like a Render deployment. Refusing to start on the "
        "dev database and silently stop serving real users. Set APP_ENV=prod in the Render "
        "environment (or APP_ENV=dev to intentionally run against ai_digest_dev)."
    )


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
