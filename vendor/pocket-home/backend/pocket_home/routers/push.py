"""Subscribe / unsubscribe. Runs as the caller (their token + RLS), so no secret key is involved."""
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from ..auth import CurrentUser
from ..config import Settings, get_settings

router = APIRouter(prefix="/v1/push")


class Keys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class SubscribeBody(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000, pattern=r"^https://")
    keys: Keys


class UnsubscribeBody(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)


def _rest(settings: Settings, authorization: str) -> tuple[str, dict]:
    return (
        f"{settings.supabase_url}/rest/v1/push_subscriptions",
        {"apikey": settings.supabase_anon_key, "Authorization": authorization, "Content-Type": "application/json"},
    )


@router.post("/subscribe", status_code=204)
def subscribe(
    body: SubscribeBody,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str, Header()],
    user_agent: Annotated[str | None, Header()] = None,
) -> None:
    url, headers = _rest(settings, authorization)
    row = {
        "user_id": user.user_id,
        "endpoint": body.endpoint,
        "p256dh": body.keys.p256dh,
        "auth": body.keys.auth,
        "user_agent": (user_agent or "")[:200],
    }
    headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
    try:
        r = httpx.post(url, params={"on_conflict": "endpoint"}, json=row, headers=headers, timeout=8)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not reach Supabase")
    if r.status_code >= 300:
        raise HTTPException(status_code=502, detail="Could not save the subscription")


@router.delete("/subscribe", status_code=204)
def unsubscribe(
    body: UnsubscribeBody,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str, Header()],
) -> None:
    url, headers = _rest(settings, authorization)
    try:
        httpx.delete(
            url, params={"endpoint": f"eq.{body.endpoint}", "user_id": f"eq.{user.user_id}"}, headers=headers, timeout=8
        ).raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not remove the subscription")
