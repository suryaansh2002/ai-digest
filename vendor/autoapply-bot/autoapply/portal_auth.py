"""Portal authentication manager — credential vault, login detection,
auto-login. Adapted from the forked AutoApply's core/portal_auth.py.

Two changes from the original, both load-bearing:
1. No OS keyring (there isn't one on a server) — credentials are Fernet-
   encrypted (autoapply/crypto.py) and stored in Mongo via autoapply/db.py's
   `save_portal_credential`/`get_portal_credential_by_domain`, which already
   expect a pre-encrypted string in the `password_hash` field (see that
   module's docstring note).
2. `autoapply.db`'s functions are async; this class runs inside the
   Playwright bot loop's sync worker thread, so it takes a `call_async`
   callable (the same run_coroutine_threadsafe bridge used throughout
   autoapply/bot_loop.py) instead of a sync `Database` handle.
"""
from __future__ import annotations

import logging
from typing import Callable
from urllib.parse import urlparse

from autoapply import db as aa_db
from autoapply.crypto import decrypt_str, encrypt_str

logger = logging.getLogger(__name__)

_LOGIN_PATH_SEGMENTS = {
    "login", "signin", "sign-in", "sign_in", "auth", "sso",
    "account/login", "account/signin", "authenticate",
}

_SHARED_DOMAIN_ATS = {
    "boards.greenhouse.io",
    "jobs.lever.co",
    "jobs.ashbyhq.com",
}


class PortalAuthManager:
    """Manages portal credentials, login detection, and auto-login.

    `call_async` runs an async autoapply.db coroutine from this (sync,
    worker-thread) context and blocks for the result — see
    autoapply/bot_loop.py's `_call_async` for how it's constructed.
    """

    def __init__(self, call_async: Callable) -> None:
        self._call_async = call_async

    @staticmethod
    def extract_domain(url: str) -> str:
        """Extract the company-specific domain key from a job URL.

        Examples:
            https://adobe.myworkdayjobs.com/... -> adobe.myworkdayjobs.com
            https://boards.greenhouse.io/stripe/... -> boards.greenhouse.io/stripe
            https://jobs.lever.co/openai/... -> jobs.lever.co/openai
            https://careers.google.com/apply -> careers.google.com
        """
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        path_parts = [p for p in parsed.path.split("/") if p]

        if hostname in _SHARED_DOMAIN_ATS and path_parts:
            return f"{hostname}/{path_parts[0].lower()}"

        return hostname

    @staticmethod
    def detect_portal_type(url: str) -> str:
        """Detect ATS type from URL, falling back to 'generic'."""
        from autoapply.filter import detect_ats
        return detect_ats(url) or "generic"

    # ------------------------------------------------------------------
    # Credential CRUD
    # ------------------------------------------------------------------

    def store_credential(
        self, domain: str, username: str, password: str,
        portal_type: str = "generic", notes: str | None = None,
    ) -> int:
        """Store a portal credential (password Fernet-encrypted at rest)."""
        return self._call_async(aa_db.save_portal_credential(
            domain=domain,
            portal_type=portal_type,
            username=username,
            password=encrypt_str(password),
            has_keyring=False,
            notes=notes,
        ))

    def get_credential(self, domain: str) -> tuple[str, str] | None:
        """Get (username, password) for a domain, or None if not found."""
        cred = self._call_async(aa_db.get_portal_credential_by_domain(domain))
        if not cred:
            return None
        password_hash = cred.get("password_hash", "")
        if not password_hash:
            return None
        return cred["username"], decrypt_str(password_hash)

    def delete_credential(self, domain: str) -> bool:
        return self._call_async(aa_db.delete_portal_credential_by_domain(domain))

    def list_credentials(self) -> list[dict]:
        """List all credentials (passwords already excluded by db.py's query)."""
        return self._call_async(aa_db.get_all_portal_credentials())

    # ------------------------------------------------------------------
    # Login detection
    # ------------------------------------------------------------------

    @staticmethod
    def detect_login_wall(page) -> bool:
        """Check if the current page is a login/signup wall. URL patterns
        first (fast), then DOM inspection (slower)."""
        try:
            current_url = page.url.lower()
            parsed = urlparse(current_url)
            path = parsed.path

            for segment in _LOGIN_PATH_SEGMENTS:
                if segment in path:
                    return True
        except Exception:
            pass

        login_selectors = [
            'input[type="password"]:visible',
            'form[action*="login"]',
            'form[action*="signin"]',
            '[data-automation-id="signIn-email"]',  # Workday
            '[data-automation-id="createAccountLink"]',  # Workday
        ]
        for selector in login_selectors:
            try:
                el = page.query_selector(selector)
                if el:
                    return True
            except Exception:
                continue

        return False

    # ------------------------------------------------------------------
    # Auto-login
    # ------------------------------------------------------------------

    def try_auto_login(self, page, domain: str, portal_type: str) -> bool:
        """Attempt to log in using stored credentials. Returns True if login
        succeeded (navigated past login wall)."""
        cred = self.get_credential(domain)
        if not cred:
            logger.debug("No credentials stored for %s", domain)
            return False

        username, password = cred
        logger.info("Attempting auto-login at %s with stored credentials", domain)

        success = False
        if portal_type == "workday":
            success = self._login_workday(page, username, password)
        else:
            success = self._login_generic(page, username, password)

        self._call_async(aa_db.record_login_attempt(domain, success))

        if success:
            logger.info("Auto-login succeeded at %s", domain)
        else:
            logger.warning("Auto-login failed at %s", domain)

        return success

    def _login_generic(self, page, username: str, password: str) -> bool:
        """Generic login: find email/username + password fields, fill, submit."""
        import random
        import time

        email_selectors = [
            'input[type="email"]',
            'input[name="email"]',
            'input[name="username"]',
            'input[id*="email"]',
            'input[id*="user"]',
            'input[autocomplete="email"]',
            'input[autocomplete="username"]',
        ]
        email_input = None
        for sel in email_selectors:
            el = page.query_selector(sel)
            if el and el.is_visible():
                email_input = el
                break

        if not email_input:
            logger.debug("No email/username input found for generic login")
            return False

        pw_input = page.query_selector('input[type="password"]:visible')
        if not pw_input:
            logger.debug("No password input found for generic login")
            return False

        email_input.fill("")
        for char in username:
            email_input.type(char)
            time.sleep(random.uniform(0.03, 0.08))
        time.sleep(random.uniform(0.3, 0.8))

        pw_input.fill("")
        for char in password:
            pw_input.type(char)
            time.sleep(random.uniform(0.03, 0.08))
        time.sleep(random.uniform(0.3, 0.8))

        submit_selectors = [
            'button[type="submit"]',
            'input[type="submit"]',
            'button:has-text("Sign In")',
            'button:has-text("Log In")',
            'button:has-text("Sign in")',
            'button:has-text("Log in")',
        ]
        for sel in submit_selectors:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                btn.click()
                break

        time.sleep(random.uniform(2, 4))

        return not self.detect_login_wall(page)

    def _login_workday(self, page, username: str, password: str) -> bool:
        """Workday-specific login using data-automation-id selectors."""
        import random
        import time

        email_input = page.query_selector(
            '[data-automation-id="email"], '
            '[data-automation-id="signIn-email"]'
        )
        if not email_input:
            return self._login_generic(page, username, password)

        email_input.fill("")
        for char in username:
            email_input.type(char)
            time.sleep(random.uniform(0.03, 0.08))
        time.sleep(random.uniform(0.5, 1))

        pw_input = page.query_selector(
            '[data-automation-id="password"], '
            '[data-automation-id="signIn-password"]'
        )
        if pw_input:
            pw_input.fill("")
            for char in password:
                pw_input.type(char)
                time.sleep(random.uniform(0.03, 0.08))
            time.sleep(random.uniform(0.5, 1))

        signin_btn = page.query_selector(
            '[data-automation-id="signInSubmitButton"], '
            '[data-automation-id="createAccountSubmitButton"]'
        )
        if signin_btn and signin_btn.is_visible():
            signin_btn.click()
            time.sleep(random.uniform(2, 4))

        return not self.detect_login_wall(page)
