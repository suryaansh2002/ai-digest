import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends

from ..config import Settings, get_settings
from ..secrets_check import require_webhook_secret
from ..services.games import notify_game_event
from ..services.notify import notify_quest_posted
from ..services.supabase_admin import Admin

router = APIRouter(prefix="/v1/hooks", dependencies=[Depends(require_webhook_secret)])
log = logging.getLogger("pocket.push")


def _send_quest_notification(settings: Settings, record: dict) -> None:
    """Runs after the webhook has been answered, so a slow push service can't make the database give up."""
    try:
        notify_quest_posted(settings, Admin(settings), record["room_id"], record["user_id"], record.get("quest_date"))
    except Exception:  # noqa: BLE001  (a notification must never fail the caller)
        log.warning("quest-posted notification failed")


@router.post("/quest-posted")
def quest_posted(payload: dict, background: BackgroundTasks, settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Supabase Database Webhook on quest_posts INSERT.

    Answers at once and sends in the background (the database waits only a few seconds for an answer), and
    always answers 200 once authorised: the post already happened.
    """
    record = payload.get("record")
    if not isinstance(record, dict):
        return {"queued": False}
    if payload.get("type") != "INSERT" or not record.get("room_id") or not record.get("user_id"):
        return {"queued": False}
    background.add_task(_send_quest_notification, settings, record)
    return {"queued": True}


@router.post("/game-turn")
def game_turn(payload: dict, settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Database Webhook on game_scores INSERT and game_sessions UPDATE. Always 200 once authorised."""
    record = payload.get("record")
    old = payload.get("old_record")
    table, event = payload.get("table"), payload.get("type")
    if not isinstance(record, dict) or not isinstance(table, str) or not isinstance(event, str):
        return {"sent": 0}
    try:
        return {"sent": notify_game_event(settings, Admin(settings), table, event, record, old if isinstance(old, dict) else None)}
    except Exception:  # noqa: BLE001  (a notification must never fail the caller)
        log.warning("game notification failed")
        return {"sent": 0}
