"""Tests for autoapply/telegram_bridge.py — the /autoapply command and
review/login-gate callback buttons, now routed through the to-do bot instead
of the digest bot (corrected 2026-09-26 — see docs/decisions.md's "Planned:
AutoApply merge" section). The critical thing under test throughout: this
bot is OPEN to anyone who finds it, so every autoapply entry point MUST be
gated to TODO_OWNER_USER_ID specifically, unlike the rest of the bot.
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

import asyncio
from unittest.mock import AsyncMock

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import bot_loop as aa_loop
from autoapply import db as aa_db
from autoapply.state import bot_state
from autoapply import telegram_bridge as autoapply_bridge
from autoapply.config import settings as todo_settings

OWNER_ID = 111
NON_OWNER_ID = 222


@pytest.fixture(autouse=True)
async def setup(monkeypatch):
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["todo_autoapply_bridge_test"]
    monkeypatch.setattr(todo_settings, "owner_chat_id", OWNER_ID)
    yield
    if aa_loop.is_running():
        await aa_loop.stop_loop()
    aa_loop._task = None
    bot_state.stop()
    aa_db._client = None
    aa_db._db = None


@pytest.fixture
def sent(monkeypatch):
    """Captures every autoapply.telegram.send_message call the bridge makes."""
    calls = []

    async def fake_send_message(chat_id, text, reply_markup=None, parse_mode=None):
        calls.append({"chat_id": chat_id, "text": text})
        return {"ok": True}

    monkeypatch.setattr(autoapply_bridge.telegram, "send_message", fake_send_message)
    return calls


# ---------------------------------------------------------------------------
# Owner gating — the security-critical property of this whole module
# ---------------------------------------------------------------------------

async def test_non_owner_gets_unknown_command(sent):
    await autoapply_bridge.handle_command(999, NON_OWNER_ID, "status")
    assert len(sent) == 1
    assert sent[0]["text"] == "Unknown command. Try /help."


async def test_owner_gets_real_status(sent):
    await autoapply_bridge.handle_command(999, OWNER_ID, "status")
    assert len(sent) == 1
    assert "AutoApply" in sent[0]["text"]
    assert "Unknown command" not in sent[0]["text"]


async def test_unset_owner_id_locks_out_everyone(sent, monkeypatch):
    monkeypatch.setattr(todo_settings, "owner_chat_id", 0)
    await autoapply_bridge.handle_command(999, OWNER_ID, "pause")
    assert sent[0]["text"] == "Unknown command. Try /help."
    assert await aa_db.is_paused() is False  # never reached the real handler


async def test_non_autoapply_callback_returns_false():
    assert await autoapply_bridge.handle_callback(OWNER_ID, "confirm:yes") is False


# ---------------------------------------------------------------------------
# Command behavior (owner path) — pause/resume/start/stop/status
# ---------------------------------------------------------------------------

async def test_pause_resume(sent):
    await autoapply_bridge.handle_command(999, OWNER_ID, "pause")
    assert await aa_db.is_paused() is True
    assert "paused" in sent[-1]["text"].lower()

    await autoapply_bridge.handle_command(999, OWNER_ID, "resume")
    assert await aa_db.is_paused() is False
    assert "resumed" in sent[-1]["text"].lower()


async def test_start_then_stop_go_through_the_control_doc(sent):
    """Render never runs the loop (2026-10-02): start/stop are written to the
    control doc for the Mac runner (autoapply.control)."""
    from autoapply import control
    await autoapply_bridge.handle_command(999, OWNER_ID, "start")
    ctl = await control.get_control()
    assert ctl["desired"] == "running" and ctl["run_seq"] == 1
    assert "OFFLINE" in sent[-1]["text"]           # no runner heartbeat yet

    await control._col("control").update_one(       # the Mac runner reports in, running
        {"_id": control.RUNNER_ID},
        {"$set": {"host": "mac:1", "last_seen": control._now(), "loop_running": True}}, upsert=True)
    await autoapply_bridge.handle_command(999, OWNER_ID, "start")
    assert "already running" in sent[-1]["text"].lower()

    await autoapply_bridge.handle_command(999, OWNER_ID, "stop")
    assert (await control.get_control())["desired"] == "stopped"
    assert "stopping" in sent[-1]["text"].lower()


async def test_status_reflects_the_mac_runner_and_data(sent):
    from autoapply import control
    await aa_db.save_application(
        external_id="e1", platform="greenhouse", job_title="Engineer",
        company="Acme", location=None, salary=None, apply_url="https://x",
        match_score=80, resume_path=None, cover_letter_path=None,
        cover_letter_text=None, status="applied", error_message=None,
    )
    await control._col("control").update_one(
        {"_id": control.RUNNER_ID},
        {"$set": {"host": "mac:1", "last_seen": control._now(), "loop_running": True,
                  "state": {"applied_today": 1, "awaiting_login": True,
                            "login_context": {"domain": "example.com"}}}}, upsert=True)
    await autoapply_bridge.handle_command(999, OWNER_ID, "status")
    text = sent[-1]["text"]
    assert "1 total" in text and "example.com" in text
    assert "loop running" in text and "online" in text


async def test_status_counts_applied_today_from_the_db_not_the_runner(sent):
    """Loop stopped (runner state says 0) — but 1 was submitted today."""
    app_id = await aa_db.save_application(
        external_id="e2", platform="linkedin", job_title="AI Engineer", company="Acme",
        location=None, salary=None, apply_url="https://x", match_score=75, resume_path=None,
        cover_letter_path=None, cover_letter_text=None, status="applying", error_message=None)
    await aa_db.finish_application(app_id, "applied", None)
    await autoapply_bridge.handle_command(999, OWNER_ID, "status")
    assert "applied today: 1/" in sent[-1]["text"]


async def test_status_shows_the_last_run_in_local_time_and_the_limit(sent, monkeypatch):
    """Live 2026-10-02: "Last heartbeat: 2026-10-02 10:26:02 UTC" read like a
    dead runner (it's the loop's last tick), and "applied today: 5/3" gave no
    hint that approved ones wait for tomorrow."""
    await aa_db.write_heartbeat(status="stopped", applications_today=0)
    from types import SimpleNamespace
    cfg = SimpleNamespace(bot=SimpleNamespace(timezone="Asia/Singapore", max_applications_per_day=3))
    monkeypatch.setattr(aa_db, "load_config", AsyncMock(return_value=cfg))
    monkeypatch.setattr(aa_db, "count_applied_since", AsyncMock(return_value=5))
    await autoapply_bridge.handle_command(999, OWNER_ID, "status")
    text = sent[-1]["text"]
    assert "Last heartbeat" not in text and "Last run: " in text and "(stopped)" in text
    assert "applied today: 5/3 (limit reached" in text


def test_local_time_names_the_zone():
    from datetime import datetime
    assert autoapply_bridge._local_time(datetime(2026, 10, 2, 10, 26), "Asia/Singapore") == "2 Oct 18:26 Singapore time"
    assert autoapply_bridge._local_time("2026-10-02T10:26:00", "Europe/London") == "2 Oct 11:26 BST"


async def test_unknown_action_shows_usage(sent):
    await autoapply_bridge.handle_command(999, OWNER_ID, "frobnicate")
    assert "Usage:" in sent[-1]["text"]


async def test_db_failure_reported_gracefully(sent, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("mongo down")

    monkeypatch.setattr(aa_db, "is_paused", boom)
    await autoapply_bridge.handle_command(999, OWNER_ID, "status")
    assert "isn't reachable" in sent[-1]["text"].lower()
