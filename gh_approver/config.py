"""Configuration for the GitHub PR auto-approver, read from environment / .env.

Every var is read with a ``GH_`` prefix (e.g. ``GH_API_KEY``) so it cannot collide
with the digest's or the to-do bot's env vars in the shared process.

There is deliberately NO database here. The only state is the committed accounts
file; the audit trail is stdout (see audit.py).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root (this file is gh_approver/config.py, so parent.parent is the root).
# Both the accounts file and the .env path are anchored here rather than resolved
# against the working directory. The rest of the repo uses a bare ``env_file=".env"``,
# which silently falls back to field defaults when a script runs from anywhere else
# (this bit the to-do bot on 2026-09-14). Anchoring removes that failure mode.
REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"
DEFAULT_ACCOUNTS_FILE = CONFIG_DIR / "github_accounts.yaml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GH_",
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- auth for OUR endpoint ---
    # One fixed secret, sent as `x-api-key`. There is no default and no "unset means
    # open" path: _require_api_key fails CLOSED when this is empty. The digest's
    # equivalent check fails open, which is tolerable for its /run but not for an
    # endpoint that can approve pull requests on several accounts.
    api_key: str = ""

    # --- accounts file ---
    # Committed at config/github_accounts.yaml (the repo is private), so it ships with
    # the Docker build and needs no Render env var. Re-read on change at request time:
    # rotating a PAT is an edit + redeploy, never a code change.
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE

    # --- GitHub API ---
    github_api_base: str = "https://api.github.com"
    request_timeout_seconds: float = 20.0


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
