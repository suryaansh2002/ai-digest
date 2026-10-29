"""Verifies the caller's Supabase access token.

We ask Supabase's /auth/v1/user endpoint to validate it. That works whatever signing
method the project uses (asymmetric keys or legacy secret), at the cost of one extra hop.
The user id always comes from the verified response, never from the request body.
"""
from typing import Annotated

import httpx
from fastapi import Depends, Header, HTTPException

from .config import Settings, get_settings
from .models import Me


async def current_user(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> Me:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if not settings.supabase_url:
        raise HTTPException(status_code=503, detail="Server is not configured")
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            res = await client.get(
                f"{settings.supabase_url}/auth/v1/user",
                headers={"Authorization": f"Bearer {token}", "apikey": settings.supabase_anon_key},
            )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not reach Supabase")
    if res.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    data = res.json()
    return Me(user_id=data["id"], email=data.get("email"))


CurrentUser = Annotated[Me, Depends(current_user)]
