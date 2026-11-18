"""Claude Code <-> Telegram bridge: hook API, webhook routing, session isolation.

Mongo is an in-memory mongomock-motor database and Telegram is a recording fake, so there is no
network, no real token and no real chat id anywhere in this file (all values are dummies).
"""
import httpx
import pytest
from mongomock_motor import AsyncMongoMockClient

from claude_bridge import db, handlers, store, telegram
from claude_bridge.config import settings
from claude_bridge.main import app

SECRET = "test-bridge-secret"
WH_SECRET = "test-webhook-secret"
OWNER = 1001
H = {"X-Bridge-Secret": SECRET}
WH = {"X-Telegram-Bot-Api-Secret-Token": WH_SECRET}

SID_A = "a3f9c2e1-0000-4000-8000-000000000001"
SID_B = "b7d20000-0000-4000-8000-000000000002"


class FakeTelegram:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.next_id = 500
        self.fail = False

    async def call(self, method, payload):
        self.calls.append((method, payload))
        if self.fail:
            return None
        if method == "sendMessage":
            self.next_id += 1
            return {"message_id": self.next_id}
        return True

    def sent(self):  # sendMessage payloads, in order
        return [p for m, p in self.calls if m == "sendMessage"]

    def last_text(self):
        return self.sent()[-1]["text"]


@pytest.fixture
async def env(monkeypatch):
    mongo = AsyncMongoMockClient()
    monkeypatch.setattr(db, "database", lambda: mongo["bridge_test"])
    fake = FakeTelegram()
    monkeypatch.setattr(telegram, "call", fake.call)
    monkeypatch.setattr(settings, "shared_secret", SECRET)
    monkeypatch.setattr(settings, "webhook_secret", WH_SECRET)
    monkeypatch.setattr(settings, "chat_id", str(OWNER))
    monkeypatch.setattr(settings, "bot_token", "dummy-token")
    monkeypatch.setattr(settings, "waiting_window_seconds", 30)
    await db.init_indexes()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        client.fake = fake
        yield client


async def notify(c, sid=SID_A, project="api-server", branch="feat/auth", kind="stop", message="Done?"):
    return await c.post("/notify", headers=H, json={
        "session_id": sid, "project": project, "branch": branch, "kind": kind, "message": message})


async def poll(c, sid=SID_A):
    return await c.get(f"/reply/{sid}", headers=H)


def msg(text, reply_to=None, chat=OWNER, sender=None, **extra):
    m = {"message_id": 900, "chat": {"id": chat}, "from": {"id": sender if sender is not None else chat}}
    if text is not None:
        m["text"] = text
    if reply_to is not None:
        m["reply_to_message"] = {"message_id": reply_to}
    m.update(extra)
    return {"update_id": 1, "message": m}


async def hook(c, update, headers=WH):
    return await c.post("/telegram/webhook", headers=headers, json=update)


# ---------------------------------------------------------------- auth + health

async def test_health_needs_no_auth(env):
    r = await env.get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


@pytest.mark.parametrize("headers", [{}, {"X-Bridge-Secret": "wrong"}])
async def test_hook_routes_reject_bad_secret(env, headers):
    r = await env.post("/notify", headers=headers, json={"session_id": SID_A, "message": "x"})
    assert r.status_code == 401 and r.content == b""
    assert (await env.get(f"/reply/{SID_A}", headers=headers)).status_code == 401
    assert env.fake.calls == []


async def test_hook_routes_fail_closed_without_configured_secret(env, monkeypatch):
    monkeypatch.setattr(settings, "shared_secret", "")
    assert (await env.get(f"/reply/{SID_A}", headers={"X-Bridge-Secret": ""})).status_code == 401
    assert (await env.get(f"/reply/{SID_A}")).status_code == 401


async def test_notify_rejects_oversize_body(env):
    r = await env.post("/notify", headers=H, json={"session_id": SID_A, "message": "x" * 70_000})
    assert r.status_code == 413
    assert env.fake.calls == []


async def test_notify_telegram_failure_is_502(env):
    env.fake.fail = True
    r = await notify(env)
    assert r.status_code == 502 and r.json() == {"ok": False}


# ---------------------------------------------------------------- notify

async def test_notify_creates_session_sends_and_maps(env):
    r = await notify(env)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] and body["short_tag"] == "a3f9" and body["telegram_message_id"] == 501

    sess = await store.get_session(SID_A)
    assert sess["short_tag"] == "a3f9" and sess["project"] == "api-server" and sess["branch"] == "feat/auth"
    assert await store.session_for_message(501) == SID_A

    sent = env.fake.sent()[0]
    assert sent["chat_id"] == str(OWNER) and sent["parse_mode"] == "HTML"
    assert sent["text"] == "📁 <b>api-server</b> · <code>feat/auth</code> · #a3f9\nDone?"


async def test_notify_escapes_html_and_handles_null_branch(env):
    await notify(env, project="a<b>&c", branch=None, message="if x < 3 && y > 2 <script>")
    text = env.fake.last_text()
    assert text.startswith("📁 <b>a&lt;b&gt;&amp;c</b> · #a3f9\n")
    assert "if x &lt; 3 &amp;&amp; y &gt; 2 &lt;script&gt;" in text
    assert "<code>" not in text


async def test_notify_permission_prompt_format(env):
    await notify(env, kind="notification", message="ignored")
    text = env.fake.last_text()
    assert text.startswith("⏸ <b>api-server</b> · #a3f9\n")
    assert "can't be approved from Telegram" in text
    assert "ignored" not in text


async def test_notify_truncates_long_message_without_splitting_entities(env):
    await notify(env, message="<&>" * 3000)
    text = env.fake.last_text()
    assert len(text) <= 4000 and text.endswith("… (truncated)")
    body = text.split("\n", 1)[1][: -len("… (truncated)")]
    # only whole entities: removing them all leaves no stray '&' or ';' fragments
    for ent in ("&lt;", "&amp;", "&gt;"):
        body = body.replace(ent, "")
    assert body == ""


async def test_notify_updates_project_and_branch_but_keeps_tag(env):
    await notify(env, project="old", branch="x")
    r = await notify(env, project="new", branch="y")
    sess = await store.get_session(SID_A)
    assert (sess["project"], sess["branch"], sess["short_tag"]) == ("new", "y", "a3f9")
    assert r.json()["short_tag"] == "a3f9"


async def test_short_tag_extends_on_collision(env):
    await notify(env, sid="a3f9c2e1-1111-4000-8000-000000000001")
    r = await notify(env, sid="a3f9c2e1-2222-4000-8000-000000000002")
    tag = r.json()["short_tag"]
    assert tag != "a3f9" and len(tag) == 6 and tag.startswith("a3f9")


async def test_non_hex_session_id_still_gets_a_hex_tag(env):
    r = await notify(env, sid="test-1111-aaaa")
    tag = r.json()["short_tag"]
    assert len(tag) == 4 and all(c in "0123456789abcdef" for c in tag)


# ---------------------------------------------------------------- reply

async def test_reply_204_when_empty_and_marks_polled(env):
    assert (await store.get_session(SID_A)) is None
    r = await poll(env)
    assert r.status_code == 204 and r.content == b""
    sess = await store.get_session(SID_A)  # row created by the poll
    assert sess is not None and sess["last_polled_at"] is not None
    first = sess["last_polled_at"]
    await poll(env)
    assert (await store.get_session(SID_A))["last_polled_at"] >= first


async def test_reply_returns_oldest_first_once_then_204(env):
    await poll(env)
    await store.add_reply(SID_A, "message", "first")
    await store.add_reply(SID_A, "local", "")
    r1 = await poll(env)
    assert r1.status_code == 200 and r1.json() == {"kind": "message", "text": "first"}
    r2 = await poll(env)
    assert r2.json() == {"kind": "local", "text": ""}
    assert (await poll(env)).status_code == 204


async def test_replies_never_leak_between_sessions(env):
    await poll(env, SID_A)
    await poll(env, SID_B)
    await store.add_reply(SID_A, "message", "for A only")
    assert (await poll(env, SID_B)).status_code == 204
    assert (await poll(env, SID_A)).json()["text"] == "for A only"


async def test_session_stops_waiting_after_reply_is_delivered(env):
    await poll(env)
    await store.add_reply(SID_A, "message", "go")
    await poll(env)
    assert await store.get_waiting_session(SID_A) is None


# ---------------------------------------------------------------- webhook auth + sender checks

@pytest.mark.parametrize("headers", [{}, {"X-Telegram-Bot-Api-Secret-Token": "nope"}])
async def test_webhook_wrong_secret_is_401(env, headers):
    r = await hook(env, msg("hi"), headers=headers)
    assert r.status_code == 401 and r.content == b""
    assert env.fake.calls == []


async def test_webhook_fails_closed_without_configured_secret(env, monkeypatch):
    monkeypatch.setattr(settings, "webhook_secret", "")
    assert (await hook(env, msg("hi"), headers={"X-Telegram-Bot-Api-Secret-Token": ""})).status_code == 401


async def test_webhook_ignores_other_chats_silently(env):
    await poll(env)
    r = await hook(env, msg("sneaky", chat=9999))
    assert r.status_code == 200
    assert env.fake.calls == []
    assert (await poll(env)).status_code == 204


async def test_webhook_ignores_owner_chat_with_other_sender(env):
    await poll(env)
    await hook(env, msg("sneaky", chat=OWNER, sender=9999))
    assert env.fake.calls == []


async def test_webhook_ignores_everything_when_chat_id_unset(env, monkeypatch):
    monkeypatch.setattr(settings, "chat_id", "")
    await hook(env, msg("hi"))
    assert env.fake.calls == []


async def test_webhook_200_even_if_handler_crashes(env, monkeypatch):
    async def boom(_):
        raise RuntimeError("boom")
    monkeypatch.setattr(handlers, "handle_update", boom)
    assert (await hook(env, msg("hi"))).status_code == 200


async def test_non_text_message_gets_text_only_notice(env):
    await hook(env, msg(None, photo=[{"file_id": "x"}]))
    assert env.fake.last_text() == "Only text replies are supported for now."


async def test_edited_messages_are_ignored(env):
    await hook(env, {"edited_message": msg("x")["message"]})
    assert env.fake.calls == []


# ---------------------------------------------------------------- routing

async def test_reply_to_bot_message_routes_to_that_session(env):
    mid = (await notify(env, SID_A)).json()["telegram_message_id"]
    await notify(env, SID_B, project="web")
    await poll(env, SID_A)
    await poll(env, SID_B)
    await hook(env, msg("yes, add rate limiting", reply_to=mid))
    assert env.fake.last_text() == "↪️ Sent to #a3f9"
    assert (await poll(env, SID_B)).status_code == 204
    assert (await poll(env, SID_A)).json() == {"kind": "message", "text": "yes, add rate limiting"}


async def test_single_waiting_session_gets_plain_message(env):
    await notify(env)
    await poll(env)
    await hook(env, msg("  continue  "))
    assert env.fake.last_text() == "↪️ Sent to #a3f9"
    assert (await poll(env)).json() == {"kind": "message", "text": "continue"}


async def test_multiple_waiting_sessions_get_buttons_and_nothing_stored(env):
    await poll(env, SID_A)
    await notify(env, SID_B, project="web")
    await poll(env, SID_B)
    await hook(env, msg("which one?"))
    sent = env.fake.sent()[-1]
    assert sent["text"] == "Which session?"
    buttons = [row[0] for row in sent["reply_markup"]["inline_keyboard"]]
    assert len(buttons) == 2
    assert {b["text"] for b in buttons} == {"#a3f9 unknown", "#b7d2 web"}
    for b in buttons:
        kind, pid, tag = b["callback_data"].split(":")
        assert kind == "r" and len(b["callback_data"].encode()) < 64
    assert (await poll(env, SID_A)).status_code == 204  # nothing delivered yet


async def test_nobody_waiting(env):
    await hook(env, msg("hello?"))
    assert env.fake.last_text() == "No sessions are waiting for a reply right now."


async def test_reply_to_session_that_is_not_waiting_is_rejected_and_not_stored(env):
    mid = (await notify(env)).json()["telegram_message_id"]  # never polled => not waiting
    await hook(env, msg("hello", reply_to=mid))
    assert env.fake.last_text() == "#a3f9 isn't waiting for a reply right now."
    await poll(env)
    assert (await poll(env)).status_code == 204


async def test_session_that_stopped_polling_is_not_waiting(env):
    mid = (await notify(env)).json()["telegram_message_id"]
    await poll(env)
    # last poll 31s ago, window is 30s
    await db.sessions().update_one({"_id": SID_A}, {"$set": {
        "last_polled_at": store.utcnow() - store.timedelta(seconds=31)}})
    await hook(env, msg("hello", reply_to=mid))
    assert env.fake.last_text() == "#a3f9 isn't waiting for a reply right now."


async def test_reply_to_unknown_message(env):
    await notify(env)
    await poll(env)
    await hook(env, msg("hello", reply_to=424242))
    assert env.fake.last_text() == ("I can't tell which session that's for. "
                                    "Reply to one of my session messages.")
    assert (await poll(env)).status_code == 204


@pytest.mark.parametrize("word", ["local", "  LOCAL ", "Local"])
async def test_local_keyword(env, word):
    await notify(env)
    await poll(env)
    await hook(env, msg(word))
    assert (await poll(env)).json() == {"kind": "local", "text": ""}


async def test_status_lists_waiting_sessions(env):
    await hook(env, msg("/status"))
    assert env.fake.last_text() == "No sessions are waiting."
    await notify(env, SID_A)
    await notify(env, SID_B, project="we<b>", branch=None)
    await poll(env, SID_A)
    await poll(env, SID_B)
    await hook(env, msg("/status@some_bot"))
    lines = env.fake.last_text().split("\n")
    assert set(lines) == {"#a3f9 api-server (feat/auth)", "#b7d2 we&lt;b&gt;"}


async def test_status_does_not_count_unpolled_sessions(env):
    await notify(env)  # notified but hook not polling
    await hook(env, msg("/status"))
    assert env.fake.last_text() == "No sessions are waiting."


# ---------------------------------------------------------------- callbacks

async def two_waiting_and_a_pending(env, text="go ahead"):
    await notify(env, SID_A)
    await notify(env, SID_B, project="web")
    await poll(env, SID_A)
    await poll(env, SID_B)
    await hook(env, msg(text))
    buttons = [row[0] for row in env.fake.sent()[-1]["reply_markup"]["inline_keyboard"]]
    return {b["text"].split()[0]: b["callback_data"] for b in buttons}


def cb(data, chat=OWNER, sender=None):
    return {"update_id": 2, "callback_query": {
        "id": "cbq1", "from": {"id": sender if sender is not None else chat}, "data": data,
        "message": {"message_id": 777, "chat": {"id": chat}}}}


async def test_callback_routes_to_chosen_session_only(env):
    data = await two_waiting_and_a_pending(env)
    await hook(env, cb(data["#b7d2"]))
    methods = {m: p for m, p in env.fake.calls}
    assert methods["answerCallbackQuery"]["text"] == "Sent to #b7d2"
    assert methods["editMessageText"]["text"] == "↪️ Sent to #b7d2"
    assert methods["editMessageText"]["message_id"] == 777
    assert (await poll(env, SID_A)).status_code == 204
    assert (await poll(env, SID_B)).json() == {"kind": "message", "text": "go ahead"}


async def test_callback_local_keyword(env):
    data = await two_waiting_and_a_pending(env, text="local")
    await hook(env, cb(data["#a3f9"]))
    assert (await poll(env, SID_A)).json() == {"kind": "local", "text": ""}


async def test_callback_double_tap_delivers_once(env):
    data = await two_waiting_and_a_pending(env)
    await hook(env, cb(data["#a3f9"]))
    await hook(env, cb(data["#a3f9"]))
    assert (await poll(env, SID_A)).json()["text"] == "go ahead"
    assert (await poll(env, SID_A)).status_code == 204
    answers = [p["text"] for m, p in env.fake.calls if m == "answerCallbackQuery"]
    assert answers == ["Sent to #a3f9", "That session isn't waiting anymore."]


async def test_callback_when_session_no_longer_waiting(env):
    data = await two_waiting_and_a_pending(env)
    await db.sessions().update_one({"_id": SID_B}, {"$set": {"last_polled_at": None}})
    await hook(env, cb(data["#b7d2"]))
    methods = [m for m, _ in env.fake.calls]
    assert env.fake.calls[-1][1]["text"] == "That session isn't waiting anymore."
    assert "editMessageText" not in methods
    # the typed text wasn't consumed: still routable to the other session
    await hook(env, cb(data["#a3f9"]))
    assert (await poll(env, SID_A)).json()["text"] == "go ahead"


async def test_callback_with_expired_or_garbage_data(env):
    await two_waiting_and_a_pending(env)
    for data in ("r:nopending:a3f9", "r:x", "zzz", "r:a:b:c"):
        await hook(env, cb(data))
        assert env.fake.calls[-1][1]["text"] == "That session isn't waiting anymore."
    assert (await poll(env, SID_A)).status_code == 204


async def test_callback_from_stranger_is_ignored(env):
    data = await two_waiting_and_a_pending(env)
    n = len(env.fake.calls)
    await hook(env, cb(data["#a3f9"], chat=9999))
    assert len(env.fake.calls) == n
    assert (await poll(env, SID_A)).status_code == 204
