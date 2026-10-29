from typing import Annotated

from fastapi import APIRouter, Depends

from ..config import Settings, get_settings
from ..models import Health

router = APIRouter()


# No auth, no database calls: UptimeRobot hits this every 5 minutes.
@router.api_route("/health", methods=["GET", "HEAD"], response_model=Health)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> Health:
    return Health(status="ok", version=settings.app_version)
