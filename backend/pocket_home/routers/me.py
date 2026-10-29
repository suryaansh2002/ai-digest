from fastapi import APIRouter

from ..auth import CurrentUser
from ..models import Me

router = APIRouter(prefix="/v1")


@router.get("/me", response_model=Me)
def me(user: CurrentUser) -> Me:
    return user
