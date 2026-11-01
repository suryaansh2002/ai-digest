import logging
from typing import Annotated

from fastapi import APIRouter, Depends

from ..config import Settings, get_settings
from ..secrets_check import require_webhook_secret
from ..services.notify import notify_quest_posted
from ..services.supabase_admin import Admin

router = APIRouter(prefix="/v1/hooks", dependencies=[Depends(require_webhook_secret)])
log = logging.getLogger("pocket.push")


@router.post("/quest-posted")
def quest_posted(payload: dict, settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Supabase Database Webhook on quest_posts INSERT. Always answers 200 once authorised: the post already happened."""
    record = payload.get("record")
    if not isinstance(record, dict):
        return {"sent": 0}
    room_id, poster_id = record.get("room_id"), record.get("user_id")
    if payload.get("type") != "INSERT" or not room_id or not poster_id:
        return {"sent": 0}
    try:
        return {"sent": notify_quest_posted(settings, Admin(settings), room_id, poster_id, record.get("quest_date"))}
    except Exception:  # noqa: BLE001  (a notification must never fail the caller)
        log.warning("quest-posted notification failed")
        return {"sent": 0}
