"""The reader-feedback loop (2026-10-13): 👍/👎 buttons under each digest item, stored
in `feedback`, and fed back into the scoring rubric as few-shot guidance.

Invariants: the rubric is BYTE-IDENTICAL when there is no feedback (so preview runs
and the selection tests are unchanged); only the owner and comped friends may vote;
a re-vote overwrites rather than stacks.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app.db as db
from app.bot import telegram as T
from app.digest import pipeline as P

DATE = "2026-10-13"


# --- keyboard + parsing ------------------------------------------------------------------

def test_deepread_kb_adds_thumb_rows_in_fives():
    kb = T.deepread_kb(DATE, 7)
    rows = kb["inline_keyboard"]
    assert all(len(r) <= 5 for r in rows)
    data = [b["callback_data"] for r in rows for b in r]
    assert len(data) == 21                                  # 7 x (read, up, down)
    assert f"read:{DATE}:7" in data
    assert f"fb:{DATE}:1:1" in data and f"fb:{DATE}:7:0" in data
    assert all(len(d.encode()) <= 64 for d in data)         # Telegram's callback_data cap


def test_deepread_kb_none_without_date_or_items():
    assert T.deepread_kb(None, 3) is None
    assert T.deepread_kb(DATE, 0) is None


@pytest.mark.parametrize("data, expected", [
    (f"fb:{DATE}:3:1", (DATE, 3, "up")),
    (f"fb:{DATE}:10:0", (DATE, 10, "down")),
    (f"fb:{DATE}:3:2", None),
    (f"fb:{DATE}:abc:1", None),
    (f"fb:{DATE}:0:1", None),
    ("fb::3:1", None),
    (f"read:{DATE}:3", None),
    ("fb:x", None),
])
def test_parse_feedback(data, expected):
    assert T._parse_feedback(data) == expected


# --- the callback ---------------------------------------------------------------------

ART = {"_id": "a1", "title": "Big release", "source": "OpenAI", "category": "Release",
       "llm_score": 88}


@pytest.fixture
def tap(monkeypatch):
    monkeypatch.setattr(T.settings, "telegram_chat_id", "100")
    monkeypatch.setattr(T, "_extra_recipient_ids", AsyncMock(return_value={200}))
    monkeypatch.setattr(T, "log_message", AsyncMock())
    monkeypatch.setattr(T, "_digest_article", AsyncMock(return_value=ART))
    store = SimpleNamespace(update_one=AsyncMock())
    monkeypatch.setattr(db, "feedback", store)
    toast = AsyncMock()
    monkeypatch.setattr(T, "answer_callback_query", toast)
    return store, toast


def _cq(chat_id, data, cq_id="cq1"):
    return {"id": cq_id, "data": data, "message": {"chat": {"id": chat_id}}}


async def test_owner_vote_is_stored_and_toasted(tap):
    store, toast = tap
    assert await T._handle_callback(_cq(100, f"fb:{DATE}:3:0")) == {"ok": True}
    (flt, update), kw = store.update_one.await_args.args, store.update_one.await_args.kwargs
    assert flt == {"user_id": 100, "article_id": "a1"}
    assert kw == {"upsert": True}
    doc = update["$set"]
    assert doc["verdict"] == "down"
    assert doc["source"] == "OpenAI" and doc["category"] == "Release" and doc["llm_score"] == 88
    assert doc["title"] == "Big release" and "ts" in doc
    toast.assert_awaited_once()
    assert toast.await_args.args[0] == "cq1" and "👎" in toast.await_args.args[1]


async def test_comped_friend_may_vote(tap):
    store, toast = tap
    await T._handle_callback(_cq(200, f"fb:{DATE}:1:1"))
    assert store.update_one.await_args.args[0]["user_id"] == 200
    assert "👍" in toast.await_args.args[1]


async def test_stranger_vote_is_dropped_but_acked(tap):
    store, toast = tap
    await T._handle_callback(_cq(999, f"fb:{DATE}:1:1"))
    store.update_one.assert_not_awaited()
    toast.assert_awaited_once_with("cq1")


async def test_vote_on_a_vanished_item_is_acked_not_stored(tap):
    store, toast = tap
    T._digest_article.return_value = None
    await T._handle_callback(_cq(100, f"fb:{DATE}:9:1"))
    store.update_one.assert_not_awaited()
    assert "no longer" in toast.await_args.args[1]


async def test_deepread_tap_still_acks_and_reads(tap, monkeypatch):
    _, toast = tap
    read = AsyncMock()
    monkeypatch.setattr(T, "_handle_deepread", read)
    await T._handle_callback(_cq(100, f"read:{DATE}:2"))
    toast.assert_awaited_once_with("cq1")
    read.assert_awaited_once_with(100, f"read:{DATE}:2")


# --- rubric injection ------------------------------------------------------------------

LIKED = [{"title": "Agents SDK ships", "source": "OpenAI"}, {"title": "Speculative decoding paper", "source": "arXiv"}]
DISLIKED = [{"title": "10 prompts to 10x your life", "source": "Medium"}]


def test_feedback_block_is_empty_without_feedback():
    assert P._feedback_block([], []) == ""


def test_feedback_block_lists_titles_with_sources():
    block = P._feedback_block(LIKED, DISLIKED)
    assert "READER FEEDBACK" in block
    assert block.index("LIKED:") < block.index("- Agents SDK ships (OpenAI)") < block.index("DISLIKED:")
    assert "- 10 prompts to 10x your life (Medium)" in block
    assert block.endswith("\n\n")


@pytest.fixture
def capture_chat(monkeypatch):
    prompts = []

    async def fake_chat(messages, **kw):
        prompts.append(messages[0]["content"])
        return json.dumps({"scores": [{"i": 0, "score": 50}]})
    monkeypatch.setattr(P, "_chat", fake_chat)
    return prompts


BATCH = [{"source": "OpenAI", "title": "Something", "summary": "an excerpt"}]


async def test_score_prompt_is_unchanged_without_guidance(capture_chat):
    assert await P._score_batch(BATCH) == {0: 50}
    await P._score_batch(BATCH, guidance="")
    assert capture_chat[0] == capture_chat[1]
    assert capture_chat[0].startswith(P._SCORE_RUBRIC + "INTERESTS:")
    assert "READER FEEDBACK" not in capture_chat[0]


async def test_score_prompt_carries_the_feedback_block_between_rubric_and_interests(capture_chat):
    block = P._feedback_block(LIKED, DISLIKED)
    await P._score_batch(BATCH, guidance=block)
    prompt = capture_chat[0]
    assert prompt.startswith(P._SCORE_RUBRIC + block + "INTERESTS:")


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, *a, **kw):
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __aiter__(self):
        async def gen():
            for d in self._docs:
                yield d
        return gen()


async def test_feedback_guidance_reads_recent_votes(monkeypatch):
    rows = {"up": LIKED, "down": DISLIKED}

    def find(query, projection=None):
        return _Cursor(list(rows[query["verdict"]]))
    monkeypatch.setattr(db, "feedback", SimpleNamespace(find=find))
    assert await P._feedback_guidance() == P._feedback_block(LIKED, DISLIKED)


async def test_feedback_guidance_is_empty_when_the_store_is_empty(monkeypatch):
    monkeypatch.setattr(db, "feedback", SimpleNamespace(find=lambda *a, **k: _Cursor([])))
    assert await P._feedback_guidance() == ""


async def test_feedback_guidance_is_empty_when_the_store_fails(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("mongo down")
    monkeypatch.setattr(db, "feedback", SimpleNamespace(find=boom))
    assert await P._feedback_guidance() == ""


async def test_rank_reads_guidance_once_and_passes_it_to_every_batch(monkeypatch):
    monkeypatch.setattr(P, "_feedback_guidance", AsyncMock(return_value="GUIDE\n\n"))
    seen = []

    async def fake_score(batch, guidance=""):
        seen.append(guidance)
        return {i: 60 for i in range(len(batch))}
    monkeypatch.setattr(P, "_score_batch", fake_score)
    monkeypatch.setattr(P, "_detect_duplicates", AsyncMock(return_value=[]))
    items = [{"source": "S", "title": f"t{i}", "summary": ""} for i in range(P.RANK_BATCH + 1)]
    await P.rank(items)
    assert seen == ["GUIDE\n\n", "GUIDE\n\n"]
    P._feedback_guidance.assert_awaited_once()
    assert all(it["llm_score"] == 60 for it in items)
