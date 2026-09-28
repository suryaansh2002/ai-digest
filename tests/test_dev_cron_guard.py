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
