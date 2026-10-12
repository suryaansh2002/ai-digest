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


# --- voice replies + edited messages (2026-10-13) ---------------------------------

def _voice_update(reply_to=None):
    msg = {"message_id": 8, "chat": {"id": 1}, "from": {"id": 1, "first_name": "S"},
           "voice": {"file_id": "f1", "duration": 3}}
    if reply_to:
        msg["reply_to_message"] = {"message_id": reply_to}
    return {"message": msg}


@pytest.fixture
def voice(monkeypatch):
    """Stub the audio round-trip so a voice note transcribes to "4"."""
    monkeypatch.setattr(main.telegram, "download_file", AsyncMock(return_value=b"ogg"))
    monkeypatch.setattr(main, "transcribe", AsyncMock(return_value="4"))
    monkeypatch.setattr(main.usage, "record_transcription", AsyncMock())
    sent = AsyncMock()
    monkeypatch.setattr(main.telegram, "send_message", sent)
    return sent


async def test_voice_reply_to_a_question_prompt_is_an_answer_not_a_task(routed, voice, monkeypatch):
    bridge = AsyncMock(return_value=True)
    monkeypatch.setattr(autoapply_bridge, "handle_reply", bridge)
    await main._route_update(_voice_update(reply_to=1003))
    bridge.assert_awaited_once_with(1, 1, 1003, "4")
    routed.assert_not_awaited()
    # The transcript is still echoed so the owner sees what was heard.
    assert any("4" in str(c.args[1]) for c in voice.await_args_list)


async def test_voice_reply_the_bridge_declines_is_a_todo_instruction(routed, voice, monkeypatch):
    monkeypatch.setattr(autoapply_bridge, "handle_reply", AsyncMock(return_value=False))
    await main._route_update(_voice_update(reply_to=55))
    routed.assert_awaited_once()
    assert routed.await_args.args[2] == "4"


async def test_plain_voice_notes_never_touch_the_bridge(routed, voice, monkeypatch):
    bridge = AsyncMock()
    monkeypatch.setattr(autoapply_bridge, "handle_reply", bridge)
    await main._route_update(_voice_update())
    bridge.assert_not_awaited()
    routed.assert_awaited_once()


async def test_edited_messages_are_ignored(routed, monkeypatch):
    """A typo fix to an already-handled message used to be re-added as a new task."""
    bridge = AsyncMock()
    monkeypatch.setattr(autoapply_bridge, "handle_reply", bridge)
    edited = _update("buy milk (fixed)")
    await main._route_update({"edited_message": edited["message"]})
    routed.assert_not_awaited()
    bridge.assert_not_awaited()
