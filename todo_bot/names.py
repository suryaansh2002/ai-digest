"""How a user is labelled. Deliberately dependency-free.

Kept out of tasks.py so the dashboard can render a user list without importing the
task engine (and through it pydantic, groq and the Mongo driver).
"""
from __future__ import annotations

from typing import Any


def display_name(user: dict[str, Any]) -> str:
    """Best human-readable label for a user: real name, else @handle, else the id.

    Telegram always sends first_name for a real user, but last_name and username are
    both optional and accounts created before those fields were captured have none of
    them — so every one has to be treated as possibly missing.
    """
    name = " ".join(p for p in (user.get("first_name"), user.get("last_name")) if p).strip()
    if name:
        return name
    if user.get("username"):
        return "@" + str(user["username"])
    return str(user.get("_id", "?"))
