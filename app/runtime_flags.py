"""Admin-toggleable runtime flags — change product behaviour live from the dashboard with no
redeploy. Persisted in the `app_settings` collection (single doc `_id="global"`) and cached in
process (the service is single-process: web + scheduler share it).

Currently one flag: `billing_enabled`. A flag value of None means "fall back to the env/config
default" (`settings.billing_enabled`), so behaviour is unchanged until an admin explicitly sets it.

`billing_enabled()` is sync (so `accounts.is_entitled` stays sync); it reads the in-process cache,
which `load_flags()` fills at startup and `set_flag()` updates on every toggle.
"""
from __future__ import annotations

import logging

from app.config import settings

log = logging.getLogger(__name__)

# Flags an admin can toggle; value None => use the env/config default.
_FLAG_NAMES = ("billing_enabled",)
_CACHE: dict[str, object | None] = {name: None for name in _FLAG_NAMES}


async def load_flags() -> None:
    """Load persisted flag overrides into the in-process cache (call once at startup)."""
    from app.db import app_settings
    doc = await app_settings.find_one({"_id": "global"}) or {}
    for name in _FLAG_NAMES:
        _CACHE[name] = doc.get(name)
    log.info("[startup] runtime flags loaded: %s", {k: _CACHE[k] for k in _FLAG_NAMES})


async def set_flag(name: str, value: bool | None) -> None:
    """Persist a flag override and update the cache. value=None clears the override
    (reverts to the env/config default)."""
    if name not in _FLAG_NAMES:
        raise ValueError(f"unknown flag {name!r}")
    from app.db import app_settings
    await app_settings.update_one({"_id": "global"}, {"$set": {name: value}}, upsert=True)
    _CACHE[name] = value


def billing_enabled() -> bool:
    """Whether paid entitlement is enforced. Runtime override if set, else the config default."""
    override = _CACHE.get("billing_enabled")
    return settings.billing_enabled if override is None else bool(override)


def current_flags() -> dict:
    """Snapshot for the admin API: each flag's effective value + whether it's overridden."""
    return {
        "billing_enabled": {
            "effective": billing_enabled(),
            "override": _CACHE.get("billing_enabled"),
            "config_default": settings.billing_enabled,
        }
    }
