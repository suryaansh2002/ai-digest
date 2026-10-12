"""Standalone settings (AUTOAPPLY_* with the host's un-prefixed fallbacks)
and the profile.yaml seed."""
import importlib.util
from pathlib import Path

import yaml

from autoapply.config import Settings

REPO = Path(__file__).resolve().parent.parent


def test_unprefixed_host_names_are_accepted(monkeypatch):
    for k in ("AUTOAPPLY_MONGO_URL", "AUTOAPPLY_APP_ENV", "AUTOAPPLY_TELEGRAM_BOT_TOKEN",
              "AUTOAPPLY_OWNER_CHAT_ID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MONGO_URL", "mongodb://host-cluster")
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("TODO_TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TODO_OWNER_USER_ID", "42")
    s = Settings(_env_file=None)
    assert s.effective_mongo_url == "mongodb://host-cluster"
    assert s.effective_mongo_db == "autoapply" and s.is_prod
    assert s.telegram_bot_token == "123:abc" and s.is_owner(42) and not s.is_owner(7)


def test_prefixed_names_win(monkeypatch):
    monkeypatch.setenv("MONGO_URL", "mongodb://host")
    monkeypatch.setenv("AUTOAPPLY_MONGO_URL", "mongodb://own")
    monkeypatch.setenv("AUTOAPPLY_APP_ENV", "dev")
    s = Settings(_env_file=None)
    assert s.effective_mongo_url == "mongodb://own" and s.effective_mongo_db == "autoapply_dev"


def test_no_owner_means_nobody(monkeypatch):
    monkeypatch.setenv("AUTOAPPLY_OWNER_CHAT_ID", "0")
    assert Settings(_env_file=None).is_owner(0) is False


def _seed_module():
    spec = importlib.util.spec_from_file_location("seed_profile", REPO / "scripts" / "seed_profile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_example_profile_builds_a_valid_config(tmp_path):
    seed = _seed_module()
    data = yaml.safe_load((REPO / "profile.example.yaml").read_text())
    config = seed.build_config(data, tmp_path / "base_resume.pdf", {"sponsorship": "No"})
    assert config.profile.full_name == "Jane Doe"
    assert config.profile.screening_answers == {"sponsorship": "No"}   # kept across re-seeds
    assert config.bot.enabled_platforms == ["linkedin"] and config.bot.headless is True
    assert config.bot.schedule.start_time == "08:00"
    assert config.company_blacklist == ["Example Corp"]


def test_seed_warns_when_an_on_hold_platform_is_enabled(tmp_path):
    """Live 2026-10-12: a re-seed from an older profile.yaml turned Indeed
    (on hold) back on without a word."""
    seed = _seed_module()
    data = yaml.safe_load((REPO / "profile.example.yaml").read_text())
    config = seed.build_config(data, tmp_path / "base_resume.pdf", {})
    assert seed.on_hold_warnings(config.bot) == []
    config.bot.enabled_platforms = ["linkedin", "indeed"]
    config.bot.auto_apply_platforms = ["linkedin", "indeed"]
    [warning] = seed.on_hold_warnings(config.bot)
    assert warning.startswith("WARNING: 'indeed' is in enabled_platforms and auto_apply_platforms")
    assert "login.py indeed --verify" in warning


def test_launchd_gives_the_runner_time_to_finish_a_playwright_step():
    """launchd's default 20s between SIGTERM and SIGKILL could cut a stop
    short mid-application."""
    spec = importlib.util.spec_from_file_location("install_runner", REPO / "scripts" / "install_runner.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plist = module._plist()
    assert plist["ExitTimeOut"] == 180 and plist["KeepAlive"] is True
