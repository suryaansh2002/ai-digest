import logging
from typing import Annotated

from fastapi import APIRouter, Depends

from ..config import Settings, get_settings
from ..secrets_check import require_webhook_secret
from ..services.notify import run_daily_reminder
from ..services.supabase_admin import Admin

router = APIRouter(prefix="/v1/jobs", dependencies=[Depends(require_webhook_secret)])
log = logging.getLogger("pocket.push")


@router.post("/daily-reminder")
def daily_reminder(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Called once a day by pg_cron. Safe to call again: each room is reminded at most once per local day."""
    try:
        return run_daily_reminder(settings, Admin(settings))
    except Exception:  # noqa: BLE001  (a notification must never fail the caller)
        log.warning("daily reminder failed")
        return {"rooms": 0, "sent": 0}
