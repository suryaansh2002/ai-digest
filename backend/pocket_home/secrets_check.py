import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from .config import Settings, get_settings


def require_webhook_secret(
    settings: Annotated[Settings, Depends(get_settings)],
    x_webhook_secret: Annotated[str | None, Header()] = None,
) -> None:
    """Shared-secret header for the database webhook and the cron job. Unset secret = locked."""
    if not settings.webhook_secret or not x_webhook_secret:
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not hmac.compare_digest(settings.webhook_secret, x_webhook_secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
