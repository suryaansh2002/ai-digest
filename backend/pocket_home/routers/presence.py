import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auth import CurrentUser
from ..config import Settings, get_settings
from ..services.arrival import notify_arrival
from ..services.goodnight import notify_goodnight
from ..services.supabase_admin import Admin

router = APIRouter(prefix="/v1/presence")
log = logging.getLogger("pocket.push")


class ArrivedBody(BaseModel):
    # Which of the house's areas the caller is in. A real UUID only; the name shown is read from the database.
    area_id: UUID | None = None


@router.post("/arrived")
def arrived(body: ArrivedBody, user: CurrentUser, settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """The caller has just opened the house and their partner is not there. The partner gets a notification,
    at most once per cooldown; the recipient and wording are resolved here, never taken from the request."""
    try:
        return notify_arrival(settings, Admin(settings), user.user_id, str(body.area_id) if body.area_id else None)
    except Exception:  # noqa: BLE001
        log.warning("arrival notification failed")
        raise HTTPException(status_code=502, detail="Could not send the arrival notification")


@router.post("/asleep")
def asleep(user: CurrentUser, settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """The caller has just gone to sleep in a bed. The partner gets "<name> went to bed", at most once per
    cooldown; the recipient and wording are resolved here, and the request carries nothing to choose them."""
    try:
        return notify_goodnight(settings, Admin(settings), user.user_id)
    except Exception:  # noqa: BLE001
        log.warning("goodnight notification failed")
        raise HTTPException(status_code=502, detail="Could not send the goodnight notification")
