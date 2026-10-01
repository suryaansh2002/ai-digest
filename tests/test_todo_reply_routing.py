"""todo_bot/main.py routes a REPLY to an AutoApply screening-question prompt
to the bridge (2026-10-01); every other message — including other replies —
must still reach the to-do bot exactly as before."""
from unittest.mock import AsyncMock

import pytest

from autoapply import telegram_bridge as autoapply_bridge
from todo_bot import main


def _update(text, reply_to=None):
    msg = {"message_id": 7, "chat": {"id": 1}, "from": {"id": 1, "first_name": "S"}, "text": text}
    if reply_to:
        msg["reply_to_message"] = {"message_id": reply_to}
    return {"message": msg}


@pytest.fixture
def routed(monkeypatch):
    monkeypatch.setattr(main, "ensure_user", AsyncMock(return_value=({}, False)))
    todo = AsyncMock()
    monkeypatch.setattr(main, "_process_instruction", todo)
    return todo


async def test_reply_to_a_question_prompt_is_an_answer_not_a_task(routed, monkeypatch):
    bridge = AsyncMock(return_value=True)
    monkeypatch.setattr(autoapply_bridge, "handle_reply", bridge)
    await main._route_update(_update("4", reply_to=1003))
    bridge.assert_awaited_once_with(1, 1, 1003, "4")
    routed.assert_not_awaited()


async def test_other_replies_still_become_todo_instructions(routed, monkeypatch):
    monkeypatch.setattr(autoapply_bridge, "handle_reply", AsyncMock(return_value=False))
    await main._route_update(_update("buy milk", reply_to=55))
    routed.assert_awaited_once()


async def test_plain_messages_never_touch_the_bridge(routed, monkeypatch):
    bridge = AsyncMock()
    monkeypatch.setattr(autoapply_bridge, "handle_reply", bridge)
    await main._route_update(_update("buy milk"))
    bridge.assert_not_awaited()
    routed.assert_awaited_once()
