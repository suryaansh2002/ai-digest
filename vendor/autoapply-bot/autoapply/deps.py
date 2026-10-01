"""Shared FastAPI dependencies for autoapply's routers.

Auth model (Phase 4.2 of the plan): every `/autoapply/api/*` route requires
`Authorization: Bearer <AUTOAPPLY_API_KEY>`, checked here rather than as a
Starlette middleware so `/autoapply/api/health` can opt out simply by not
depending on `require_api_key` — matching the original Flask app's one
exemption (`_check_auth` let `/api/health` through unauthenticated for
UptimeRobot/watchdog checks).

Fails CLOSED when AUTOAPPLY_API_KEY is unset (see config.py) — every protected
route then 503s rather than silently running open.
"""
from __future__ import annotations

from fastapi import Header, HTTPException

from autoapply.config import settings
from autoapply.i18n import t


async def require_api_key(
    authorization: str | None = Header(default=None),
) -> None:
    if not settings.api_key:
        raise HTTPException(
            status_code=503,
            detail="AUTOAPPLY_API_KEY is not configured — the autoapply API is disabled.",
        )
    if authorization != f"Bearer {settings.api_key}":
        raise HTTPException(status_code=401, detail=t("errors.unauthorized"))
