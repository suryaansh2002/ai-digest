"""Loads the username -> PAT map from the committed YAML accounts file.

The file is re-read whenever it changes on disk, checked per request via a stat()
call, so rotating a PAT is "edit the file, redeploy" with no code change and no
special restart step. stat() is cheap; the parse only happens on an actual change.

Nothing in this module ever logs, returns or renders a `pat` value. `Account.pat`
is the only place a token is exposed, and only callers about to hand it to GitHub
should touch it.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import yaml

from gh_approver.config import settings

log = logging.getLogger(__name__)


class AccountsConfigError(RuntimeError):
    """The accounts file is missing or malformed. Surfaced as a 500, never a 404 —
    a broken config must not look like 'that username isn't configured'."""


@dataclass(frozen=True)
class Account:
    username: str   # as written in the file, used for display/audit
    pat: str

    def __repr__(self) -> str:  # pragma: no cover - defensive
        # Stops a stray repr()/f-string in a log line or traceback from leaking the token.
        return f"Account(username={self.username!r}, pat=<redacted>)"


# (mtime_ns, size) of the parsed file, plus the parse result. Guarded by a lock so
# two concurrent requests can't interleave a reload.
_lock = threading.Lock()
_stamp: tuple[int, int] | None = None
_accounts: dict[str, Account] = {}


def _parse(raw: str, path: Path) -> dict[str, Account]:
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError as e:
        raise AccountsConfigError(f"{path.name} is not valid YAML: {e}") from e

    if not isinstance(data, dict) or "accounts" not in data:
        raise AccountsConfigError(f"{path.name} must contain a top-level 'accounts:' list")
    entries = data.get("accounts")
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise AccountsConfigError(f"{path.name}: 'accounts' must be a list")

    out: dict[str, Account] = {}
    for i, entry in enumerate(entries):
        where = f"{path.name} accounts[{i}]"
        if not isinstance(entry, dict):
            raise AccountsConfigError(f"{where} must be a mapping with 'username' and 'pat'")
        username = str(entry.get("username") or "").strip()
        pat = str(entry.get("pat") or "").strip()
        if not username:
            raise AccountsConfigError(f"{where} is missing 'username'")
        if not pat:
            raise AccountsConfigError(f"{where} ({username}) is missing 'pat'")
        key = username.lower()
        if key in out:
            # Last wins: the common way to hit this is pasting a rotated token above
            # or below the old entry, where the new one is the one you meant.
            log.warning("[gh] duplicate account %r in %s — using the last entry", username, path.name)
        out[key] = Account(username=username, pat=pat)
    return out


def load_accounts(force: bool = False) -> dict[str, Account]:
    """Return {lowercased username: Account}, reloading if the file changed."""
    path = Path(settings.accounts_file)
    try:
        st = path.stat()
    except FileNotFoundError:
        raise AccountsConfigError(
            f"accounts file not found at {path} — it is committed to the repo, so this "
            f"usually means the working directory or GH_ACCOUNTS_FILE is wrong"
        ) from None
    except OSError as e:
        raise AccountsConfigError(f"cannot read accounts file {path}: {e}") from e

    stamp = (st.st_mtime_ns, st.st_size)
    with _lock:
        global _stamp, _accounts
        if force or _stamp != stamp:
            _accounts = _parse(path.read_text(encoding="utf-8"), path)
            _stamp = stamp
            log.info("[gh] loaded %d account(s) from %s", len(_accounts), path.name)
        return _accounts


def get_account(username: str) -> Account | None:
    """Look up by username, case-insensitively (GitHub logins are case-insensitive)."""
    return load_accounts().get((username or "").strip().lower())


def known_usernames() -> list[str]:
    """Configured usernames, for error messages and the health check. No tokens."""
    return sorted(a.username for a in load_accounts().values())
