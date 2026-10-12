"""The digest's HTTP surface (app/main.py), 2026-10-13:

- every archive read (/digests, /digests/{date}, /articles, /usage) needs the same
  static x-api-key as POST /run — they were open;
- /articles?q= is matched LITERALLY (re.escape), not as a user-supplied regex;
- /telegram/webhook acks 200 at once, dedupes on update_id and runs the handler in
  the background, mirroring todo_bot's webhook — it used to await inline with no dedup.

No Mongo: the collections and the handler are stubbed on the module.
"""
import re
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import main as M

client = TestClient(M.app)   # no `with`: the lifespan (DB, schedulers) never runs


class _Cursor:
    def __init__(self, docs=()):
        self._docs = list(docs)

    def sort(self, *a, **kw):
        return self

    def limit(self, n):
        return self

    def __aiter__(self):
        async def gen():
            for d in self._docs:
                yield d
        return gen()


class _FakeCol:
    def __init__(self, docs=()):
        self.docs = list(docs)
        self.queries: list[dict] = []

    def find(self, query=None, *a, **kw):
        self.queries.append(query or {})
        return _Cursor(self.docs)

    async def find_one(self, query, *a, **kw):
        self.queries.append(query)
        return self.docs[0] if self.docs else None


@pytest.fixture(autouse=True)
def keyed(monkeypatch):
    monkeypatch.setattr(M.settings, "api_key", "test-digest-key")


KEY = {"x-api-key": "test-digest-key"}


# --- auth ----------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/digests", "/digests/2026-10-13", "/articles", "/usage"])
def test_archive_reads_require_the_api_key(path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"x-api-key": "wrong"}).status_code == 401


def test_digests_list_with_key(monkeypatch):
    monkeypatch.setattr(M, "digests", _FakeCol([{"_id": "2026-10-13", "date": "2026-10-13"}]))
    r = client.get("/digests", headers=KEY)
    assert r.status_code == 200 and r.json()[0]["_id"] == "2026-10-13"


def test_digest_by_date_with_key(monkeypatch):
    monkeypatch.setattr(M, "digests", _FakeCol([{"_id": "2026-10-13", "markdown": "x"}]))
    assert client.get("/digests/2026-10-13", headers=KEY).status_code == 200
    monkeypatch.setattr(M, "digests", _FakeCol([]))
    assert client.get("/digests/2026-10-13", headers=KEY).status_code == 404


def test_usage_with_key(monkeypatch):
    monkeypatch.setattr(M, "usage_summary", AsyncMock(return_value={"days": 7}))
    r = client.get("/usage", headers=KEY)
    assert r.status_code == 200 and r.json() == {"days": 7}


# --- /articles regex -----------------------------------------------------------------

def test_articles_q_is_matched_literally_not_as_a_regex(monkeypatch):
    col = _FakeCol()
    monkeypatch.setattr(M, "articles", col)
    q = "gpt-5.1 (beta).*"
    r = client.get("/articles", params={"q": q}, headers=KEY)
    assert r.status_code == 200
    ors = col.queries[0]["$or"]
    assert ors[0]["title"]["$regex"] == re.escape(q)
    assert ors[1]["summary"]["$regex"] == re.escape(q)
    assert ".*" not in ors[0]["title"]["$regex"].replace(r"\.\*", "")


def test_articles_other_filters_still_apply(monkeypatch):
    col = _FakeCol()
    monkeypatch.setattr(M, "articles", col)
    client.get("/articles", params={"min_score": 8, "source": "arXiv"}, headers=KEY)
    assert col.queries[0] == {"score": {"$gte": 8}, "source": "arXiv"}


# --- webhook ---------------------------------------------------------------------------

@pytest.fixture
def webhook(monkeypatch):
    monkeypatch.setattr(M.settings, "telegram_webhook_secret", "hook-secret")
    handled = AsyncMock()
    monkeypatch.setattr(M, "handle_update", handled)
    mark = AsyncMock(return_value=True)
    monkeypatch.setattr(M, "mark_update_processed", mark)
    return handled, mark


def _post(update, secret="hook-secret"):
    return client.post("/telegram/webhook", json=update,
                       headers={"x-telegram-bot-api-secret-token": secret})


def test_webhook_acks_and_handles_a_new_update(webhook):
    handled, mark = webhook
    update = {"update_id": 41, "message": {"chat": {"id": 1}, "text": "/today"}}
    r = _post(update)
    assert r.status_code == 200 and r.json() == {"ok": True}
    mark.assert_awaited_once_with(41)
    handled.assert_awaited_once_with(update)


def test_webhook_skips_a_duplicate_update_id(webhook):
    handled, mark = webhook
    mark.return_value = False
    r = _post({"update_id": 41, "message": {"chat": {"id": 1}, "text": "/today"}})
    assert r.status_code == 200
    handled.assert_not_awaited()


def test_webhook_still_200s_when_the_handler_raises(webhook):
    handled, _ = webhook
    handled.side_effect = RuntimeError("handler bug")
    r = _post({"update_id": 42, "message": {"chat": {"id": 1}, "text": "/ask x"}})
    assert r.status_code == 200
    handled.assert_awaited_once()


def test_webhook_without_update_id_is_handled_but_not_deduped(webhook):
    handled, mark = webhook
    _post({"message": {"chat": {"id": 1}, "text": "/help"}})
    mark.assert_not_awaited()
    handled.assert_awaited_once()


def test_webhook_rejects_a_bad_secret(webhook):
    handled, mark = webhook
    r = _post({"update_id": 43}, secret="nope")
    assert r.status_code == 401
    handled.assert_not_awaited()
    mark.assert_not_awaited()
