"""The Mac runner (autoapply.control.run_runner) — driven by the control doc
that Render's Telegram bridge writes (2026-10-02)."""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import asyncio

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import bot_loop, control
from autoapply import db as aa_db
from autoapply.state import bot_state


@pytest.fixture(autouse=True)
async def env(monkeypatch):
    client = AsyncMongoMockClient()
    aa_db._client, aa_db._db = client, client["control_test"]
    monkeypatch.setattr(control, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(control._KeepAwake, "on", lambda self: None)
    loop = {"running": False, "starts": [], "stops": 0}

    async def start(overrides=None):
        loop["running"] = True
        loop["starts"].append(overrides)
        return True

    async def stop():
        loop["running"] = False
        loop["stops"] += 1
        return True

    monkeypatch.setattr(bot_loop, "start_loop", start)
    monkeypatch.setattr(bot_loop, "stop_loop", stop)
    monkeypatch.setattr(bot_loop, "is_running", lambda: loop["running"])
    yield loop
    aa_db._client = aa_db._db = None


async def _run_for(seconds: float):
    stop = asyncio.Event()
    task = asyncio.create_task(control.run_runner(stop))
    await asyncio.sleep(seconds)
    stop.set()
    await task


async def _runner_ticks(condition, timeout=1.0):
    stop = asyncio.Event()
    task = asyncio.create_task(control.run_runner(stop))
    for _ in range(int(timeout / 0.01)):
        await asyncio.sleep(0.01)
        if await condition():
            break
    stop.set()
    await task


async def test_start_and_stop_requests_drive_the_loop(env):
    await control.request_start({"max_reviews_per_run": 5})
    stop = asyncio.Event()
    task = asyncio.create_task(control.run_runner(stop))
    await asyncio.sleep(0.1)
    assert env["starts"] == [{"max_reviews_per_run": 5}] and env["running"]
    status = await control.runner_status()
    assert status["online"] and status["loop_running"]
    await control.request_stop()
    await asyncio.sleep(0.1)
    assert not env["running"]
    stop.set()
    await task
    assert (await control.runner_status())["online"] is False   # runner shut down


async def test_a_running_request_is_resumed_after_a_reboot(env):
    await control.request_start(None)          # requested while the Mac was off
    await _run_for(0.1)
    assert len(env["starts"]) == 1


async def test_a_run_that_ended_by_itself_is_not_restarted(env):
    await control.request_start(None)
    stop = asyncio.Event()
    task = asyncio.create_task(control.run_runner(stop))
    await asyncio.sleep(0.1)
    env["running"] = False                     # e.g. the loop lock was held elsewhere
    await asyncio.sleep(0.1)
    stop.set()
    await task
    assert len(env["starts"]) == 1
    assert (await control.get_control())["desired"] == "stopped"


async def test_wake_and_login_decisions_are_relayed(env, monkeypatch):
    woke, decided = [], []
    monkeypatch.setattr(bot_state, "notify_work", lambda: woke.append(1))
    monkeypatch.setattr(bot_state, "set_login_decision", lambda d: decided.append(d))
    stop = asyncio.Event()
    task = asyncio.create_task(control.run_runner(stop))
    await asyncio.sleep(0.05)
    await control.wake()
    await control.login_decision("done")
    await asyncio.sleep(0.1)
    stop.set()
    await task
    assert woke and decided == ["done"]


async def test_old_wakeups_are_not_replayed_when_the_runner_starts(env, monkeypatch):
    woke = []
    monkeypatch.setattr(bot_state, "notify_work", lambda: woke.append(1))
    await control.wake()                       # before the runner existed
    await _run_for(0.1)
    assert woke == []


async def test_a_second_runner_stands_by(env):
    """Two runners (launchd + a hand-started one) must not both act."""
    await aa_db.acquire_lock(control.RUNNER_LOCK_ID, "other-mac:1", control.RUNNER_LOCK_TTL)
    await control.request_start(None)
    await _run_for(0.1)
    assert env["starts"] == []                                 # standing by
    assert (await control.get_control())["desired"] == "running"


# ---------------------------------------------------------------------------
# Mongo outages (2026-10-12): "No primary available for writes" in the launchd
# log while the runner was up and /status said offline. Benign and
# self-healing, as long as nothing crashes or crash-loops meanwhile.
# ---------------------------------------------------------------------------

async def test_connect_retries_with_backoff_instead_of_crashing(env, monkeypatch):
    """launchd restarts a crashed runner every 30s; a Mongo/DNS outage at
    startup used to produce exactly that crash loop."""
    from unittest.mock import AsyncMock
    attempts = []

    async def flaky_connect():
        attempts.append(1)
        if len(attempts) < 3:
            raise RuntimeError("No primary available for writes")

    monkeypatch.setattr(aa_db, "connect", flaky_connect)
    monkeypatch.setattr(aa_db, "close", AsyncMock())   # keep the test fixture's mock client
    monkeypatch.setattr(control, "CONNECT_BACKOFF_SECONDS", (0.01,))
    assert await control.connect_with_retry(asyncio.Event()) is True
    assert len(attempts) == 3


async def test_connect_retry_gives_up_only_when_stopped(env, monkeypatch):
    from unittest.mock import AsyncMock

    async def never():
        raise RuntimeError("No primary available for writes")

    monkeypatch.setattr(aa_db, "connect", never)
    monkeypatch.setattr(aa_db, "close", AsyncMock())
    monkeypatch.setattr(control, "CONNECT_BACKOFF_SECONDS", (0.01,))
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(0.05, stop.set)
    assert await control.connect_with_retry(stop) is False


async def test_runner_survives_a_mongo_blip_before_its_first_poll(env, monkeypatch):
    """get_control() ran before the retrying loop: one failed call ended the
    runner, and launchd restarted it 30s later."""
    real = control.get_control
    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("No primary available for writes")
        return await real()

    monkeypatch.setattr(control, "get_control", flaky)
    await control.request_start(None)
    await _run_for(0.2)
    assert env["starts"] == [None]


async def test_poll_failures_log_one_traceback_per_outage(env, monkeypatch, caplog):
    import logging

    async def down():
        raise RuntimeError("No primary available for writes")

    monkeypatch.setattr(control, "get_control", down)
    with caplog.at_level(logging.WARNING, logger="autoapply.control"):
        await _run_for(0.1)
    failed = [r for r in caplog.records if r.getMessage().startswith("Runner poll failed")]
    assert len(failed) >= 3
    assert failed[0].exc_info and not any(r.exc_info for r in failed[1:])
