"""Tests for autoapply/browser.py's BrowserManager — specifically the
headed-vs-headless executable choice, added 2026-09-26 after a real, live
bug: system Chrome (used unconditionally before this fix) didn't recognize a
valid, fresh LinkedIn session in headless mode, while Playwright's own
bundled Chromium did. Playwright itself is mocked throughout — these tests
check BrowserManager's own launch-argument decisions, not real browser
behavior (that's covered by the live investigation recorded in docs/decisions.md).
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from autoapply.browser import BrowserManager


def _make_config(apply_mode: str):
    config = MagicMock()
    config.bot.apply_mode = apply_mode
    return config


@patch("autoapply.browser._find_system_chrome", return_value="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
@patch("playwright_stealth.Stealth")
@patch("playwright.sync_api.sync_playwright")
def test_headed_watch_mode_uses_system_chrome(mock_sync_playwright, _stealth, _find_chrome, tmp_path):
    mock_pw = MagicMock()
    mock_sync_playwright.return_value.start.return_value = mock_pw
    context = MagicMock()
    mock_pw.chromium.launch_persistent_context.return_value = context

    bm = BrowserManager(_make_config("watch"), profile_dir=tmp_path)
    bm.get_page()

    kwargs = mock_pw.chromium.launch_persistent_context.call_args.kwargs
    assert kwargs["headless"] is False
    assert kwargs["executable_path"] == "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


@patch("autoapply.browser._find_system_chrome", return_value="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
@patch("playwright_stealth.Stealth")
@patch("playwright.sync_api.sync_playwright")
def test_headless_review_mode_does_not_use_system_chrome(mock_sync_playwright, _stealth, _find_chrome, tmp_path):
    """The actual regression: system Chrome silently broke session
    recognition in headless mode (confirmed live against real LinkedIn) —
    headless launches must use Playwright's own bundled Chromium instead,
    i.e. no `executable_path` override at all."""
    mock_pw = MagicMock()
    mock_sync_playwright.return_value.start.return_value = mock_pw
    context = MagicMock()
    mock_pw.chromium.launch_persistent_context.return_value = context

    bm = BrowserManager(_make_config("review"), profile_dir=tmp_path)
    bm.get_page()

    kwargs = mock_pw.chromium.launch_persistent_context.call_args.kwargs
    assert kwargs["headless"] is True
    assert "executable_path" not in kwargs


@patch("autoapply.browser._find_system_chrome", return_value="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
@patch("playwright_stealth.Stealth")
@patch("playwright.sync_api.sync_playwright")
def test_stealth_applied_to_context(mock_sync_playwright, mock_stealth_cls, _find_chrome, tmp_path):
    mock_pw = MagicMock()
    mock_sync_playwright.return_value.start.return_value = mock_pw
    context = MagicMock()
    mock_pw.chromium.launch_persistent_context.return_value = context
    stealth_instance = MagicMock()
    mock_stealth_cls.return_value = stealth_instance

    bm = BrowserManager(_make_config("review"), profile_dir=tmp_path)
    bm.get_page()

    stealth_instance.apply_stealth_sync.assert_called_once_with(context)


@patch("autoapply.browser._find_system_chrome", return_value=None)
@patch("playwright_stealth.Stealth")
@patch("playwright.sync_api.sync_playwright")
def test_no_system_chrome_found_falls_back_cleanly(mock_sync_playwright, _stealth, _find_chrome, tmp_path):
    """When no system Chrome exists at all (e.g. CI, a fresh machine), headed
    mode must not crash trying to use one — falls back to bundled Chromium
    same as headless."""
    mock_pw = MagicMock()
    mock_sync_playwright.return_value.start.return_value = mock_pw
    context = MagicMock()
    mock_pw.chromium.launch_persistent_context.return_value = context

    bm = BrowserManager(_make_config("watch"), profile_dir=tmp_path)
    bm.get_page()

    kwargs = mock_pw.chromium.launch_persistent_context.call_args.kwargs
    assert "executable_path" not in kwargs


def test_headless_is_the_default_and_watch_forces_a_window(tmp_path):
    """2026-10-02: headless by default; "watch" always shows the window."""
    from types import SimpleNamespace
    review = SimpleNamespace(bot=SimpleNamespace(apply_mode="review"))            # no setting -> default
    assert BrowserManager(review, profile_dir=tmp_path).headless is True
    watch = SimpleNamespace(bot=SimpleNamespace(apply_mode="watch", headless=True))
    assert BrowserManager(watch, profile_dir=tmp_path).headless is False
    headed = SimpleNamespace(bot=SimpleNamespace(apply_mode="review", headless=False))
    assert BrowserManager(headed, profile_dir=tmp_path).headless is False


def test_config_default_is_headless():
    from autoapply.config import BotConfig
    assert BotConfig().headless is True
