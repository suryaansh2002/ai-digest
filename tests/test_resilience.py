"""Unit tests for the Groq retry/backoff path (_completion_with_retry). Hermetic:
a fake client, no network, and asyncio.sleep is stubbed so there is no real delay."""
import asyncio

from app.digest import pipeline as P


class _FakeErr(Exception):
    def __init__(self, status):
        self.status_code = status


class _FakeCompletions:
    def __init__(self, fail_times: int, status: int):
        self.calls = 0
        self.fail_times = fail_times
        self.status = status

    async def create(self, **kwargs):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise _FakeErr(self.status)
        return "OK"


class _FakeClient:
    def __init__(self, completions):
        self.chat = type("C", (), {"completions": completions})()


def _no_sleep(monkeypatch):
    real = asyncio.sleep
    monkeypatch.setattr(P.asyncio, "sleep", lambda _s: real(0))


async def test_retries_transient_then_succeeds(monkeypatch):
    _no_sleep(monkeypatch)
    comp = _FakeCompletions(fail_times=2, status=429)   # 429 is retryable
    res = await P._completion_with_retry(_FakeClient(comp), {}, task="t")
    assert res == "OK"
    assert comp.calls == 3                              # 2 failures + 1 success


async def test_gives_up_after_max_retries(monkeypatch):
    _no_sleep(monkeypatch)
    comp = _FakeCompletions(fail_times=99, status=503)  # always fails (retryable)
    try:
        await P._completion_with_retry(_FakeClient(comp), {}, task="t")
        assert False, "expected the error to propagate after exhausting retries"
    except _FakeErr:
        pass
    assert comp.calls == P.GROQ_MAX_RETRIES + 1         # initial try + N retries


async def test_non_transient_raises_immediately(monkeypatch):
    _no_sleep(monkeypatch)
    comp = _FakeCompletions(fail_times=1, status=400)   # 400 is NOT retryable
    try:
        await P._completion_with_retry(_FakeClient(comp), {}, task="t")
        assert False, "expected immediate raise on a non-transient error"
    except _FakeErr:
        pass
    assert comp.calls == 1                              # no retry
