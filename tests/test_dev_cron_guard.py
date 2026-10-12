"""A dev (local) run must never start crons that deliver through the
PRODUCTION bots, and must never touch the to-do jobstore it shares with prod
(2026-09-28: a local AutoApply test server delivered duplicate digests)."""
from app.config import crons_allowed_here, settings


def test_crons_off_in_dev_by_default(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "dev")
    monkeypatch.delenv("DEV_RUN_SCHEDULERS", raising=False)
    assert crons_allowed_here() is False


def test_crons_on_in_prod(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    assert crons_allowed_here() is True


def test_dev_override_is_explicit(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "dev")
    monkeypatch.setenv("DEV_RUN_SCHEDULERS", "1")
    assert crons_allowed_here() is True


# --- the to-do bot's standalone boot (2026-10-13) --------------------------------
# `uvicorn todo_bot.main:app` used to start the reminder cron unconditionally; its
# jobstore is shared with prod, so a laptop could DM every real user.
from unittest.mock import AsyncMock, Mock

import pytest

from todo_bot.config import crons_allowed_here as todo_crons_allowed_here


@pytest.mark.parametrize("env, override, expected", [
    ("dev", None, False),
    ("prod", None, True),
    ("dev", "1", True),
    ("dev", "0", False),
])
def test_todo_guard_agrees_with_the_digest_guard(monkeypatch, env, override, expected):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setattr(settings, "app_env", env)
    if override is None:
        monkeypatch.delenv("DEV_RUN_SCHEDULERS", raising=False)
    else:
        monkeypatch.setenv("DEV_RUN_SCHEDULERS", override)
    assert todo_crons_allowed_here() is expected
    assert crons_allowed_here() is expected


@pytest.fixture
def todo_boot(monkeypatch):
    from todo_bot import main as todo_main
    monkeypatch.setattr(todo_main.db, "connect", AsyncMock())
    monkeypatch.setattr(todo_main.db, "close", AsyncMock())
    monkeypatch.setattr(todo_main.telegram, "set_my_commands", AsyncMock())
    start = Mock()
    monkeypatch.setattr(todo_main.reminders, "start_scheduler", start)
    monkeypatch.setattr(todo_main.reminders, "stop_scheduler", Mock())
    return todo_main, start


async def test_standalone_todo_boot_skips_the_cron_in_dev(todo_boot, monkeypatch):
    todo_main, start = todo_boot
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.delenv("DEV_RUN_SCHEDULERS", raising=False)
    async with todo_main.lifespan(todo_main.app):
        pass
    start.assert_not_called()


async def test_standalone_todo_boot_starts_the_cron_when_allowed(todo_boot, monkeypatch):
    todo_main, start = todo_boot
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DEV_RUN_SCHEDULERS", "1")
    async with todo_main.lifespan(todo_main.app):
        pass
    start.assert_called_once()
