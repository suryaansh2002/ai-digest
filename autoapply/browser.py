"""Browser manager — persistent Playwright context for bot automation.
Ported from the forked AutoApply's bot/browser.py.

Local-run difference (see CLAUDE.md's "Planned: AutoApply merge" status
section): the original always used `Path.home() / ".autoapply" /
"browser_profile"`. For now this defaults to a repo-local
`.autoapply_local/browser_profile` instead — simpler for local dev, and
avoids colliding with a real AutoApply install's own `~/.autoapply` if one
exists on this machine. The GridFS tar/encrypt path (session_store.py) exists
for when this actually deploys to Render's ephemeral disk (Phase 6) but isn't
wired up here — local runs just keep using the same local directory across
runs, same as the original tool did.
"""
from __future__ import annotations

import logging
import os
import platform
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from autoapply.config import AppConfig

logger = logging.getLogger(__name__)

DEFAULT_PROFILE_DIR = Path(__file__).resolve().parent.parent / ".autoapply_local" / "browser_profile"


def _find_system_chrome() -> str | None:
    """Find system-installed Chrome for faster browser sessions."""
    candidates = []
    if platform.system() == "Windows":
        for base in [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.path.expandvars(r"%LOCALAPPDATA%"),
        ]:
            candidates.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    elif platform.system() == "Darwin":
        candidates.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    else:
        candidates.extend(["/usr/bin/google-chrome", "/usr/bin/chromium-browser", "/usr/bin/chromium"])

    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


class BrowserManager:
    """Manages a Playwright persistent browser context.

    Preserves login sessions between bot runs via a persistent user-data
    directory. `headless` is `config.bot.headless` (default True) unless
    `apply_mode == "watch"`, which always opens a window — "watch"
    mode opens a real, visible browser window so you can see what the bot is
    doing, which is exactly the point of running this locally right now.
    """

    def __init__(self, config: "AppConfig", profile_dir: Path | None = None) -> None:
        # Explicit `headless` setting (default True); "watch" mode forces a
        # visible window — it exists to watch the bot (and for Indeed).
        self.headless = (getattr(config.bot, "headless", True)
                         and config.bot.apply_mode != "watch")
        self.profile_dir = profile_dir or DEFAULT_PROFILE_DIR
        self.profile_dir.mkdir(parents=True, exist_ok=True)

        self._playwright: Any = None
        self._context: Any = None
        self._page: Any = None

    def get_page(self):
        if self._page and not self._page.is_closed():
            return self._page

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError(
                "Playwright is required but not installed. "
                "Run: pip install playwright && python -m playwright install chromium"
            )

        if self._playwright is None:
            self._playwright = sync_playwright().start()

        try:
            chrome_path = _find_system_chrome()
            launch_kwargs = dict(
                user_data_dir=str(self.profile_dir),
                headless=self.headless,
                viewport={"width": 1280, "height": 800},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-extensions",
                    "--disable-default-apps",
                    "--disable-popup-blocking",
                    "--disable-sync",
                    "--disable-translate",
                ],
                ignore_default_args=["--enable-automation"],
            )
            # System Chrome only for HEADED launches — added 2026-09-26 after
            # LinkedIn recognized a valid, fresh session in headed mode but
            # showed a sign-up wall in headless mode using system Chrome, and
            # then worked correctly in headless mode once switched to
            # Playwright's own bundled Chromium build (which Playwright's team
            # specifically tunes for headless/headed parity; a real consumer
            # Chrome install has no such guarantee). Confirmed via a live,
            # isolated test — this is not a guess.
            if chrome_path and not self.headless:
                launch_kwargs["executable_path"] = chrome_path
                logger.info("Using system Chrome: %s", chrome_path)
            elif self.headless:
                logger.info("Headless: using Playwright's bundled Chromium (not system Chrome)")

            self._context = self._playwright.chromium.launch_persistent_context(
                **launch_kwargs
            )
        except Exception as e:
            error_msg = str(e)
            if "executable doesn't exist" in error_msg.lower():
                raise RuntimeError(
                    "Playwright Chromium not installed. "
                    "Run: python -m playwright install chromium"
                )
            raise

        # Patches the automation fingerprints Cloudflare's bot-check actually
        # looks at (navigator.webdriver, missing chrome.runtime, permissions
        # API quirks, etc.) — added 2026-09-26 after Indeed's Cloudflare
        # challenge blocked every search with the args above alone. Applied
        # to the CONTEXT (not just one page) so it covers every page/frame
        # created from it, including ones appliers open later.
        try:
            from playwright_stealth import Stealth
            Stealth().apply_stealth_sync(self._context)
        except Exception as e:
            logger.warning("Failed to apply stealth patches: %s", e)

        self._page = self._context.new_page()
        logger.info(
            "Browser started (headless=%s, profile=%s)",
            self.headless, self.profile_dir,
        )
        return self._page

    def close(self) -> None:
        if self._context:
            try:
                self._context.close()
            except Exception as e:
                logger.debug("Failed to close browser context: %s", e)
            self._context = None
            self._page = None

        if self._playwright:
            try:
                self._playwright.stop()
            except Exception as e:
                logger.debug("Failed to stop Playwright: %s", e)
            self._playwright = None

        logger.info("Browser closed")
