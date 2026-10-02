"""autoapply/telegram_poll.py: the long-polling Telegram host. Telegram and
the bridge are faked; what's under test is the routing (same as a webhook
host), the webhook guard and the polling loop's offset/back-off handling."""
from __future__ import annotations

import asyncio

import pytest

from autoapply import telegram_poll as poll
from autoapply.config import settings

OWNER, STRANGER = 111, 222


@pytest.fixture
def calls(monkeypatch):
    """Fakes every Telegram call and bridge entry point; records what ran."""
    log: list[tuple] = []

    async def answer(cq_id, text=""):
        log.append(("answer", cq_id))

    async def send(chat_id, text, *a, **k):
        log.append(("send", chat_id, text))

    async def command(chat_id, user_id, arg):
        log.append(("command", user_id, arg))

    async def callback(user_id, data):
        log.append(("callback", user_id, data))
        return True

    async def reply(chat_id, user_id, reply_to, text):
        log.append(("reply", reply_to, text))
        return reply_to == 50          # only message 50 is one of our question prompts

    monkeypatch.setattr(poll.telegram, "answer_callback_query", answer)
    monkeypatch.setattr(poll.telegram, "send_message", send)
    monkeypatch.setattr(poll.bridge, "handle_command", command)
    monkeypatch.setattr(poll.bridge, "handle_callback", callback)
    monkeypatch.setattr(poll.bridge, "handle_reply", reply)
    monkeypatch.setattr(settings, "owner_chat_id", OWNER)
    monkeypatch.setattr(settings, "telegram_bot_token", "123:abc")
    return log


def _msg(text, user=OWNER, reply_to=None):
    m = {"chat": {"id": user}, "from": {"id": user}, "text": text}
    if reply_to:
        m["reply_to_message"] = {"message_id": reply_to}
    return {"update_id": 1, "message": m}


# --- routing ----------------------------------------------------------------

async def test_autoapply_commands_go_to_the_bridge_with_their_arguments(calls):
    await poll.dispatch(_msg("/autoapply start 5 linkedin"))
    await poll.dispatch(_msg("/autoapply@MyJobBot status"))
    await poll.dispatch(_msg("/autoapply"))
    assert calls == [("command", OWNER, "start 5 linkedin"), ("command", OWNER, "status"),
                     ("command", OWNER, "")]


async def test_button_taps_are_acknowledged_then_handled(calls):
    await poll.dispatch({"update_id": 2, "callback_query": {
        "id": "cq9", "from": {"id": OWNER}, "data": "aa_review:tok:approve"}})
    assert calls == [("answer", "cq9"), ("callback", OWNER, "aa_review:tok:approve")]


async def test_a_reply_to_a_question_is_an_answer(calls):
    await poll.dispatch(_msg("4", reply_to=50))
    assert calls == [("reply", 50, "4")]


async def test_other_owner_text_gets_a_hint_and_strangers_get_nothing(calls):
    await poll.dispatch(_msg("hello", reply_to=7))     # a reply, but not to a question
    await poll.dispatch(_msg("/start"))
    await poll.dispatch(_msg("hi", user=STRANGER))
    sends = [c for c in calls if c[0] == "send"]
    assert len(sends) == 2 and all(c[1] == OWNER and "/autoapply" in c[2] for c in sends)


async def test_non_text_updates_are_ignored(calls):
    await poll.dispatch({"update_id": 3, "message": {"chat": {"id": OWNER}, "from": {"id": OWNER},
                                                      "sticker": {}}})
    await poll.dispatch({"update_id": 4, "edited_message": {}})
    assert calls == []


# --- the webhook guard -------------------------------------------------------

def _fake_call(monkeypatch, webhook_url, record):
    async def call(method, payload=None, timeout=None):
        record.append(method)
        if method == "getWebhookInfo":
            return {"ok": True, "result": {"url": webhook_url}}
        return {"ok": True, "result": True}
    monkeypatch.setattr(poll.telegram, "call", call)


async def test_a_bot_with_a_webhook_is_never_taken_over_silently(calls, monkeypatch):
    """The owner's own bot is served by a webhook on another host; polling it
    would cut that host off."""
    record = []
    _fake_call(monkeypatch, "https://host.example/telegram", record)
    with pytest.raises(poll.WebhookSetError, match="--delete-webhook"):
        await poll.poll_forever(asyncio.Event())
    assert "deleteWebhook" not in record


async def test_delete_webhook_removes_it_then_polls(calls, monkeypatch):
    record = []
    _fake_call(monkeypatch, "https://host.example/telegram", record)
    stop = asyncio.Event()

    async def get_updates(offset, timeout):
        stop.set()
        return {"ok": True, "result": []}
    monkeypatch.setattr(poll.telegram, "get_updates", get_updates)
    await poll.poll_forever(stop, delete_webhook=True)
    assert record == ["getWebhookInfo", "deleteWebhook"]


# --- the polling loop -------------------------------------------------------

async def test_updates_are_dispatched_in_order_and_the_offset_advances(calls, monkeypatch):
    _fake_call(monkeypatch, "", [])
    stop = asyncio.Event()
    offsets = []
    batches = [
        {"ok": True, "result": [dict(_msg("/autoapply status"), update_id=10),
                                dict(_msg("/autoapply pending"), update_id=11)]},
        {"ok": True, "result": []},
    ]

    async def get_updates(offset, timeout):
        offsets.append(offset)
        if len(offsets) == len(batches):
            stop.set()
        return batches[len(offsets) - 1]
    monkeypatch.setattr(poll.telegram, "get_updates", get_updates)
    await poll.poll_forever(stop)
    assert offsets == [None, 12]
    assert [c[2] for c in calls if c[0] == "command"] == ["status", "pending"]


async def test_an_update_that_crashes_is_skipped_not_refetched_forever(calls, monkeypatch):
    _fake_call(monkeypatch, "", [])
    stop = asyncio.Event()
    offsets = []

    async def boom(chat_id, user_id, arg):
        raise RuntimeError("bridge exploded")
    monkeypatch.setattr(poll.bridge, "handle_command", boom)

    async def get_updates(offset, timeout):
        offsets.append(offset)
        if len(offsets) == 2:
            stop.set()
            return {"ok": True, "result": []}
        return {"ok": True, "result": [dict(_msg("/autoapply status"), update_id=20)]}
    monkeypatch.setattr(poll.telegram, "get_updates", get_updates)
    await poll.poll_forever(stop)
    assert offsets == [None, 21]


async def test_network_errors_and_conflicts_back_off_and_keep_polling(calls, monkeypatch):
    _fake_call(monkeypatch, "", [])
    monkeypatch.setattr(poll, "BACKOFF_SECONDS", (0,))
    monkeypatch.setattr(poll, "CONFLICT_BACKOFF_SECONDS", 0)
    stop = asyncio.Event()
    results = [ConnectionError("offline"),
               {"ok": False, "error_code": 409, "description": "Conflict: terminated by other getUpdates"},
               {"ok": True, "result": [dict(_msg("/autoapply status"), update_id=30)]}]

    async def get_updates(offset, timeout):
        r = results.pop(0)
        if not results:
            stop.set()
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(poll.telegram, "get_updates", get_updates)
    await poll.poll_forever(stop)
    assert ("command", OWNER, "status") in calls


async def test_no_bot_token_is_a_clear_error(calls, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    with pytest.raises(RuntimeError, match="AUTOAPPLY_TELEGRAM_BOT_TOKEN"):
        await poll.poll_forever(asyncio.Event())
