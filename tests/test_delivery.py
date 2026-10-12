"""deliver_daily / the deliver-then-mark-sent gate (2026-10-13).

Only the OWNER's send counts: a digest that reached the comped friends but not the
owner is a failed delivery (items stay eligible). Before this, `delivered == 0` was
the only failure, so one friend's success marked the owner's lost digest as sent.
Also the owner-only to-do footer, which must never block or break delivery.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import telegram as T
from app.digest import pipeline as P

OWNER, F1, F2 = 100, 200, 300


@pytest.fixture
def recipients(monkeypatch):
    monkeypatch.setattr(T.settings, "telegram_chat_id", str(OWNER))
    monkeypatch.setattr(T, "_extra_recipient_ids", AsyncMock(return_value={F1, F2}))
    monkeypatch.setattr(T, "_owner_todo_footer", AsyncMock(return_value=None))


def _sender(monkeypatch, fail_for=()):
    texts: dict[int, str] = {}

    async def fake_send_long(text, chat_id=None, reply_markup=None):
        texts[chat_id] = text
        return chat_id not in fail_for

    monkeypatch.setattr(T, "send_long", fake_send_long)
    return texts


async def test_owner_failure_is_a_failed_delivery_even_when_friends_got_it(recipients, monkeypatch):
    _sender(monkeypatch, fail_for={OWNER})
    rep = await T.deliver_daily("digest", date="2026-10-13", n_items=2)
    assert rep.owner is False
    assert rep.delivered == 2
    assert P._delivery_ok(rep) is False


async def test_owner_success_is_ok_even_when_a_friend_failed(recipients, monkeypatch):
    _sender(monkeypatch, fail_for={F2})
    rep = await T.deliver_daily("digest", date="2026-10-13", n_items=2)
    assert rep.owner is True and rep.delivered == 2
    assert P._delivery_ok(rep) is True


async def test_unset_owner_chat_delivers_nothing(recipients, monkeypatch):
    monkeypatch.setattr(T.settings, "telegram_chat_id", None)
    texts = _sender(monkeypatch)
    rep = await T.deliver_daily("digest", date="2026-10-13", n_items=1)
    assert rep == T.DeliveryReport(owner=False, delivered=0)
    assert texts == {}


# --- owner footer -----------------------------------------------------------------------

def test_format_todo_footer_pluralises():
    assert T._format_todo_footer(1, 1) == "Today: 1 task due or overdue · 1 habit open"
    assert T._format_todo_footer(0, 3) == "Today: 0 tasks due or overdue · 3 habits open"


async def test_footer_goes_to_the_owner_only(recipients, monkeypatch):
    footer = "Today: 1 task due or overdue · 2 habits open"
    monkeypatch.setattr(T, "_owner_todo_footer", AsyncMock(return_value=footer))
    texts = _sender(monkeypatch)
    await T.deliver_daily("digest", date="2026-10-13", n_items=1)
    assert texts[OWNER] == f"digest\n\n{footer}"
    assert texts[F1] == "digest" and texts[F2] == "digest"


@pytest.fixture
def todo_data(monkeypatch):
    from todo_bot import db as tdb, habits as th, tasks as tt
    from todo_bot.config import settings as ts
    monkeypatch.setattr(ts, "owner_user_id", 7)
    users = SimpleNamespace(find_one=AsyncMock(return_value={"_id": 7, "tz": "UTC"}))
    monkeypatch.setattr(tdb, "users_col", lambda: users)
    today = tt.today_for_tz("UTC").isoformat()
    monkeypatch.setattr(tt, "get_open_tasks", AsyncMock(return_value=[
        {"due": today},          # due today
        {"due": "2000-01-01"},   # overdue
        {"due": "2999-01-01"},   # future
        {},                      # no due date
    ]))
    monkeypatch.setattr(th, "list_habits", AsyncMock(return_value=[{"hid": "a"}, {"hid": "b"}, {"hid": "c"}]))
    monkeypatch.setattr(th, "done_set", AsyncMock(return_value={"a"}))
    return users


async def test_todo_summary_counts_due_or_overdue_tasks_and_open_habits(todo_data):
    assert await T._todo_summary() == "Today: 2 tasks due or overdue · 2 habits open"


async def test_footer_skipped_when_the_owner_has_no_todo_account(todo_data):
    todo_data.find_one.return_value = None
    assert await T._owner_todo_footer() is None


async def test_footer_skipped_without_an_owner_id(todo_data, monkeypatch):
    from todo_bot.config import settings as ts
    monkeypatch.setattr(ts, "owner_user_id", 0)
    assert await T._owner_todo_footer() is None


async def test_footer_skipped_when_the_todo_db_is_not_connected(todo_data, monkeypatch):
    from todo_bot import db as tdb

    def boom():
        raise RuntimeError("Database not initialized")
    monkeypatch.setattr(tdb, "users_col", boom)
    assert await T._owner_todo_footer() is None


async def test_footer_never_creates_a_todo_user(todo_data):
    """Reads use find_one, not get_or_create_user — the digest must not create accounts."""
    await T._todo_summary()
    todo_data.find_one.assert_awaited_once_with({"_id": 7})
