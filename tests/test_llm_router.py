from datetime import date

import httpx
import openai
import pytest
from langchain_core.messages import AIMessage, HumanMessage

from lab.llm_router import LLMRouter, LLMUnavailable, ProviderConfig

IMAGE_MSG = [HumanMessage(content=[{"type": "text", "text": "chart?"},
                                   {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}])]
TEXT_MSG = [HumanMessage(content="hello")]


def _err(cls, status, body="boom"):
    req = httpx.Request("POST", "https://x")
    return cls(body, response=httpx.Response(status, request=req), body=None)


class FakeClient:
    """Plays back a script of results: an exception instance or a reply string."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def invoke(self, messages, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0) if self.script else "ok"
        if isinstance(item, Exception):
            raise item
        return AIMessage(content=item, usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def make_router(*providers, max_retries=2, allow_paid=False):
    router = LLMRouter(max_retries=max_retries, allow_paid=allow_paid)
    router.set_providers(providers)
    clock = Clock()
    router._clock, router._sleep = clock, clock.sleep
    router._today = lambda: date(2026, 10, 26)
    return router, clock


def pc(name, **kw):
    return ProviderConfig(name=name, base_url="https://x", api_key_env="X", model=f"{name}-model", **kw)


def test_primary_serves_and_records_usage():
    a = FakeClient(["hi"])
    router, _ = make_router((pc("a"), a))
    assert router.invoke(TEXT_MSG).content == "hi"
    rec = router.records[-1]
    assert (rec.provider, rec.status, rec.in_tok, rec.out_tok, rec.images) == ("a", "ok", 10, 5, 0)


def test_retries_429_with_backoff_then_succeeds():
    a = FakeClient([_err(openai.RateLimitError, 429), "hi"])
    router, clock = make_router((pc("a"), a))
    assert router.invoke(TEXT_MSG).content == "hi"
    assert [r.status for r in router.records] == ["429", "ok"]
    assert clock.slept == [2]


def test_fails_over_after_retries_and_benches_provider():
    a = FakeClient([_err(openai.RateLimitError, 429)] * 3)
    b = FakeClient(["from b"])
    router, clock = make_router((pc("a"), a), (pc("b"), b))
    assert router.invoke(TEXT_MSG).content == "from b"
    assert len(a.calls) == 3 and clock.slept == [2, 4]
    router.invoke(TEXT_MSG)                      # a is benched, goes straight to b
    assert len(a.calls) == 3 and len(b.calls) == 2


def test_daily_quota_429_exhausts_provider_for_the_day():
    a = FakeClient([_err(openai.RateLimitError, 429, "Rate limit exceeded: free-models-per-day")])
    b = FakeClient(["b"])
    router, clock = make_router((pc("a"), a), (pc("b"), b))
    router.invoke(TEXT_MSG)
    assert len(a.calls) == 1 and clock.slept == []
    assert router.headroom()["a"]["remaining_today"] == 0


def test_non_retryable_error_fails_over_immediately():
    a = FakeClient([_err(openai.NotFoundError, 404)])
    b = FakeClient(["b"])
    router, clock = make_router((pc("a"), a), (pc("b"), b))
    assert router.invoke(TEXT_MSG).content == "b"
    assert len(a.calls) == 1 and clock.slept == []


def test_all_failing_raises_llm_unavailable():
    router, _ = make_router((pc("a"), FakeClient([_err(openai.NotFoundError, 404)])))
    with pytest.raises(LLMUnavailable):
        router.invoke(TEXT_MSG)


def test_vision_calls_skip_non_vision_providers():
    a, b = FakeClient(["a"]), FakeClient(["b"])
    router, _ = make_router((pc("a", supports_vision=False), a), (pc("b"), b))
    assert router.invoke(IMAGE_MSG).content == "b"
    assert router.records[-1].images == 1
    assert router.invoke(TEXT_MSG).content == "a"


def test_rpd_limit_moves_to_next_provider_and_capacity():
    a, b = FakeClient([]), FakeClient([])
    router, _ = make_router((pc("a", rpd_limit=2), a), (pc("b", rpd_limit=7), b))
    for _ in range(3):
        router.invoke(TEXT_MSG)
    assert len(a.calls) == 2 and len(b.calls) == 1
    assert router.has_capacity(6) is True       # b has 6 left
    router.invoke(TEXT_MSG)
    assert router.has_capacity(6) is False


def test_rpm_limit_waits_for_slot():
    a = FakeClient([])
    router, clock = make_router((pc("a", rpm_limit=2), a))
    for _ in range(3):
        router.invoke(TEXT_MSG)
    assert len(clock.slept) == 1 and 59 < clock.slept[0] <= 60.1


def test_paid_providers_skipped_unless_allowed():
    paid = pc("paid", usd_per_mtok_in=1.0, usd_per_mtok_out=1.0)
    router, _ = make_router((paid, FakeClient([])))
    with pytest.raises(LLMUnavailable):
        router.invoke(TEXT_MSG)
    assert router.has_capacity() is False
    router2, _ = make_router((paid, FakeClient([])), allow_paid=True)
    router2.invoke(TEXT_MSG)
    assert router2.records[-1].usd == pytest.approx(15 / 1e6)


def test_bind_tools_forwards_openai_tool_schema():
    from langchain_core.tools import tool

    @tool
    def compute_rsi(period: int = 14) -> dict:
        """Compute RSI."""
        return {}

    a = FakeClient(["x"])
    router, _ = make_router((pc("a"), a))
    router.bind_tools([compute_rsi]).invoke(TEXT_MSG)
    assert a.calls[-1]["tools"][0]["function"]["name"] == "compute_rsi"


def test_timeout_fails_over_without_same_provider_retry():
    a = FakeClient([openai.APITimeoutError(request=httpx.Request("POST", "https://x"))])
    b = FakeClient(["b"])
    router, clock = make_router((pc("a"), a), (pc("b"), b))
    assert router.invoke(TEXT_MSG).content == "b"
    assert len(a.calls) == 1 and clock.slept == []


def test_flatten_tool_history_for_flagged_provider():
    from langchain_core.messages import ToolMessage

    from lab.llm_router import flatten_tool_history

    history = [
        HumanMessage(content="go"),
        AIMessage(content="", tool_calls=[{"name": "compute_rsi", "args": {"period": 14, "kline_data": {"Close": [1]}}, "id": "c1"}]),
        ToolMessage(tool_call_id="c1", content='{"rsi": [55.0]}'),
    ]
    flat = flatten_tool_history(history)
    assert [type(m).__name__ for m in flat] == ["HumanMessage", "AIMessage", "HumanMessage"]
    assert "compute_rsi" in flat[1].content and "kline_data" not in flat[1].content and not flat[1].tool_calls
    assert '"rsi"' in flat[2].content

    seen = []

    class Capture(FakeClient):
        def invoke(self, messages, **kw):
            seen.append(messages)
            return super().invoke(messages, **kw)

    router, _ = make_router((pc("g", flatten_tool_history=True), Capture(["ok"])))
    router.invoke(history)
    assert not any(isinstance(m, ToolMessage) for m in seen[0])


def test_hard_deadline_beats_keepalive_stalls():
    import time as _time

    import openai
    import pytest

    from lab.llm_router import invoke_with_deadline

    class Slow:
        def invoke(self, messages, **kw):
            _time.sleep(5)
            return "late"

    class Fast:
        def invoke(self, messages, **kw):
            return "ok"

    class Broken:
        def invoke(self, messages, **kw):
            raise ValueError("bad request")

    t0 = _time.monotonic()
    with pytest.raises(openai.APITimeoutError):
        invoke_with_deadline(Slow(), [], 0.2)
    assert _time.monotonic() - t0 < 1
    assert invoke_with_deadline(Fast(), [], 1) == "ok"
    with pytest.raises(ValueError):
        invoke_with_deadline(Broken(), [], 1)


def test_spend_caps_count_other_processes_and_fall_back_to_free():
    paid = pc("paid", usd_per_mtok_in=1.0, usd_per_mtok_out=1.0)
    free_client = FakeClient(["free"])
    router, _ = make_router((paid, FakeClient(["paid"])), (pc("free"), free_client), allow_paid=True)
    router.daily_cap_usd, router.monthly_cap_usd = 5.0, 100.0
    router.set_spend_baseline(today_usd=4.0, month_usd=50.0)
    assert router.invoke(TEXT_MSG).content == "paid" and not router.cap_hit
    router.set_spend_baseline(today_usd=5.0, month_usd=50.0)           # today's cap reached elsewhere
    assert router.invoke(TEXT_MSG).content == "free" and router.cap_hit
    assert router.records[-1].provider == "free"
    router2, _ = make_router((paid, FakeClient([])), allow_paid=True)
    router2.monthly_cap_usd = 100.0
    router2.set_spend_baseline(today_usd=0.0, month_usd=100.0)         # month cap
    with pytest.raises(LLMUnavailable):
        router2.invoke(TEXT_MSG)
    assert router2.cap_hit


def test_journal_llm_spend():
    import mongomock
    from lab.journal import Journal
    j = Journal(mongomock.MongoClient(tz_aware=True)["t"])
    j.db.llm_calls.insert_many([{"day": "2026-10-01", "usd": 1.5}, {"day": "2026-10-22", "usd": 0.25}, {"day": "2026-09-30", "usd": 9}])
    assert j.llm_spend("2026-10-22") == pytest.approx(0.25) and j.llm_spend("2026-10-01") == pytest.approx(1.75)
    assert j.llm_spend("2026-11-01") == 0.0
