"""One-time sign-in for a job site, in the bot's OWN browser profile, so the
bot loop reuses the session cookies afterwards (the same way LinkedIn's li_at
cookie persists). Opens a visible Chrome window at the site's sign-in page,
waits until the site's signed-in session cookie appears (then closes by
itself), or until you close the window.

Use email/password or the emailed code — NOT "Continue with Google/Apple":
Google refuses sign-in from an automation-controlled browser ("This browser
or app may not be secure"), which is how the first Indeed attempt stalled
(2026-09-26: g_state/google_n cookies, no session cookie).

    python scripts/autoapply_login.py indeed
    python scripts/autoapply_login.py linkedin

Stop the bot loop first (/autoapply stop): the profile directory can only be
open in one browser at a time.

After signing in (or if already signed in), the LinkedIn/Indeed session
cookies are UPLOADED (encrypted) to Mongo — that's how the headless cloud
instance, which has no window to sign in with, gets logged in. When the
server says the LinkedIn session expired, run this, then /autoapply start. Launches through BrowserManager in headed mode,
i.e. with exactly the browser and flags the loop itself uses in watch mode.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autoapply.bot_loop import LOCAL_DATA_DIR  # noqa: E402
from autoapply.browser import BrowserManager  # noqa: E402

SIGN_IN_URLS = {
    "indeed": "https://secure.indeed.com/auth?hl=en_SG&co=SG",
    "linkedin": "https://www.linkedin.com/login",
}
# Cookies that only exist once actually signed in (checked against the
# signed-out Indeed profile, which had CTK/SURF/cf_clearance but none of these).
SESSION_COOKIES = {
    "indeed": {"PPID", "SOCK", "SHOE"},
    "linkedin": {"li_at"},
}
TIMEOUT_SECONDS = 20 * 60


def signed_in(context, site: str) -> bool:
    try:
        names = {c["name"] for c in context.cookies() if site in c.get("domain", "")}
    except Exception:
        return False
    return bool(names & SESSION_COOKIES[site])


def _upload(cookies: list[dict]) -> None:
    """Save the session for the cloud instance (Mongo, encrypted)."""
    import asyncio
    from autoapply import db as aa_db, session_store

    async def go():
        await aa_db.connect()
        await session_store.save_session_cookies(cookies)

    try:
        asyncio.run(go())
        sites = sorted({c.get("domain", "").lstrip(".") for c in cookies})
        print(f"Session uploaded for the cloud instance ({len(cookies)} cookies: {', '.join(sites)}).",
              flush=True)
    except Exception as e:
        print(f"!! Couldn't upload the session: {e}", flush=True)


def main() -> None:
    site = sys.argv[1] if len(sys.argv) > 1 else ""
    if site not in SIGN_IN_URLS:
        sys.exit(f"usage: autoapply_login.py {{{'|'.join(SIGN_IN_URLS)}}}")

    config = SimpleNamespace(bot=SimpleNamespace(apply_mode="watch"))
    browser = BrowserManager(config, profile_dir=LOCAL_DATA_DIR / "profile" / "browser_profile")
    page = browser.get_page()
    page.goto(SIGN_IN_URLS[site], wait_until="domcontentloaded", timeout=45000)
    if signed_in(browser._context, site):
        print(f"Already signed in to {site}.", flush=True)
        cookies = browser.session_cookies()
        browser.close()  # BEFORE uploading: asyncio can't run inside Playwright's sync loop
        _upload(cookies)
        return
    print(f"Sign in to {site} in the Chrome window with EMAIL (not Google/Apple).", flush=True)
    ok = False
    deadline = time.time() + TIMEOUT_SECONDS
    cookies: list[dict] = []
    try:
        while not page.is_closed() and time.time() < deadline:
            if signed_in(browser._context, site):
                ok = True
                time.sleep(3)  # let the post-login redirect settle before closing
                cookies = browser.session_cookies()
                break
            time.sleep(1)
    finally:
        browser.close()
    if ok:
        _upload(cookies)
    print(f"Signed in to {site} — session saved in the bot's profile." if ok
          else f"NOT signed in to {site} (window closed or timed out).", flush=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
