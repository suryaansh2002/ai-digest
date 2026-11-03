import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auth import CurrentUser
from ..config import Settings, get_settings
from ..services.notify import notify_nudge
from ..services.supabase_admin import Admin

router = APIRouter(prefix="/v1/nudge")
log = logging.getLogger("pocket.push")


class NudgeBody(BaseModel):
    # Keep in step with notify.NUDGES.
    kind: Literal[
        "thinking", "miss", "hug", "kiss", "love", "cheer", "water", "photo", "morning", "night"
    ]


@router.post("")
def nudge(body: NudgeBody, user: CurrentUser, settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Sends the caller's partner a preset nudge. The recipient is resolved from the caller's room, never the request."""
    try:
        return {"sent": notify_nudge(settings, Admin(settings), user.user_id, body.kind)}
    except Exception:  # noqa: BLE001
        log.warning("nudge failed")
        raise HTTPException(status_code=502, detail="Could not send the nudge")
