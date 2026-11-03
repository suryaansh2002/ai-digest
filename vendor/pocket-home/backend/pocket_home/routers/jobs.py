import logging
from typing import Annotated

from fastapi import APIRouter, Depends

from ..config import Settings, get_settings
from ..secrets_check import require_webhook_secret
from ..services.fun import run_fun_nudges, run_hungry_pets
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


@router.post("/fun-nudge")
def fun_nudge(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Called hourly by pg_cron. Each run, a room has a chance of getting one random fun message."""
    try:
        return run_fun_nudges(settings, Admin(settings))
    except Exception:  # noqa: BLE001  (a notification must never fail the caller)
        log.warning("fun nudge failed")
        return {"rooms": 0, "sent": 0}


@router.post("/hungry-pets")
def hungry_pets(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Called by pg_cron. Safe to call repeatedly: a pet is announced once per hunger episode."""
    try:
        return run_hungry_pets(settings, Admin(settings))
    except Exception:  # noqa: BLE001
        log.warning("hungry pets check failed")
        return {"rooms": 0, "sent": 0}
