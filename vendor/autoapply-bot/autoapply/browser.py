"""Browser manager — persistent Playwright context for bot automation.
Ported from the forked AutoApply's bot/browser.py.

The profile lives in the repo (`.autoapply_local/profile/browser_profile`,
passed in by bot_loop; DEFAULT_PROFILE_DIR is the fallback), never under
`~/.autoapply`, so it can't collide with a real AutoApply install. It holds
the LinkedIn and Indeed sessions and must only ever be used on the machine
it was created on (docs/decisions.md, "LinkedIn session revocation").
`seed_cookies` (uploaded by scripts/login.py through session_store.py) only
fill a profile that has NO session yet; a live one is never overwritten.

One profile, two modes (`use_mode`): headless Chromium with the low-memory
flags, or a visible system Chrome window (always for Indeed, and for watch
mode). Chrome can't open one profile twice, so switching closes the running
browser first (docs/architecture.md, "Browser modes").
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

# Cookies that mean "signed in" per site (checked against signed-out profiles).
SESSION_COOKIE_NAMES = {
    "linkedin.com": {"li_at"},
    "indeed.com": {"PPID", "SOCK", "SHOE"},
}
BLOCKED_RESOURCE_TYPES = {"image", "media", "font"}
LOW_MEMORY_ARGS = [
    "--disable-gpu",
    "--no-zygote",
    "--renderer-process-limit=1",
    "--disable-features=site-per-process,Translate,MediaRouter",
    "--disable-background-networking",
    "--js-flags=--max-old-space-size=256",
]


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


def runs_headless(config) -> bool:
    """`config.bot.headless` (default True), except "watch" mode, which always
    opens a visible window (to watch the bot, and for Indeed)."""
    return bool(getattr(config.bot, "headless", True) and config.bot.apply_mode != "watch")


class BrowserManager:
    """Manages a Playwright persistent browser context.

    Preserves login sessions between bot runs via a persistent user-data
    directory. `headless` is `config.bot.headless` (default True) unless
    `apply_mode == "watch"`, which always opens a window — "watch"
    mode opens a real, visible browser window so you can see what the bot is
    doing, which is exactly the point of running this locally right now.
    """

    def __init__(self, config: "AppConfig", profile_dir: Path | None = None,
                 seed_cookies: list[dict] | None = None) -> None:
        self.headless = runs_headless(config)
        self.profile_dir = profile_dir or DEFAULT_PROFILE_DIR
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        # Session cookies saved from the owner's Mac (session_store), added to
        # a profile that has none — how a fresh cloud instance is logged in.
        self.seed_cookies = seed_cookies or []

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

            if self.headless:
                # Memory: the browser shares a 512MB instance with the digest
                # and to-do bots, and an out-of-memory kill takes all three
                # down. Fewer renderer processes, a smaller JS heap.
                launch_kwargs["args"] += LOW_MEMORY_ARGS
            self._context = self._playwright.chromium.launch_persistent_context(
                **launch_kwargs
            )
            self._seed_session()
            if self.headless:
                self._block_heavy_resources()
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

    def _block_heavy_resources(self) -> None:
        """Headless only: don't download images, video or fonts — nothing the
        bot reads or clicks needs them, and on LinkedIn they're most of a
        renderer's memory. Measured 2026-10-02 in a 512MB container: without
        this, Chromium was OOM-killed mid Easy Apply ("Page crashed")."""
        def route(r):
            if r.request.resource_type in BLOCKED_RESOURCE_TYPES:
                return r.abort()
            return r.continue_()
        try:
            self._context.route("**/*", route)
        except Exception as e:
            logger.warning("Couldn't install the resource filter: %s", e)

    def _seed_session(self) -> None:
        """Add the saved cookies for any site this profile isn't signed in
        to. A site already signed in locally keeps its own (newer) cookies."""
        if not self.seed_cookies or self._context is None:
            return
        try:
            have = {(c.get("domain", "").lstrip("."), c["name"]) for c in self._context.cookies()}
            missing_sites = {site for site, names in SESSION_COOKIE_NAMES.items()
                             if not any(n in names for d, n in have if site in d)}
            # Only ever FILL a missing session — never overwrite a live local
            # one. (2026-10-02: an "always overwrite when headless" rule was
            # removed once the loop moved to the Mac. And a lesson: the session
            # was used once from a Linux Docker container — a different device
            # fingerprint — and LinkedIn revoked it within the hour. The li_at
            # session must only be used by the browser profile it came from.)
            to_add = [c for c in self.seed_cookies
                      if any(site in c.get("domain", "") for site in missing_sites)]
            if to_add:
                self._context.add_cookies(to_add)
                logger.info("Restored saved session for: %s", ", ".join(sorted(missing_sites)))
        except Exception as e:
            logger.warning("Couldn't restore saved session cookies: %s", e)

    def session_cookies(self) -> list[dict]:
        """This profile's LinkedIn/Indeed cookies — what scripts/login.py
        uploads for the cloud instance."""
        if self._context is None:
            return []
        return [c for c in self._context.cookies()
                if any(site in c.get("domain", "") for site in SESSION_COOKIE_NAMES)]

    def use_mode(self, headless: bool) -> None:
        """Switch between headless and a visible window. Chrome can't open one
        profile twice, so a running browser in the other mode is closed; the
        next get_page() launches in the new mode (same profile and sessions)."""
        if headless == self.headless:
            return
        if self._context:
            self.close()
        self.headless = headless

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
