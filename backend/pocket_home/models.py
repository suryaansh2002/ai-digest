from pydantic import BaseModel


class Health(BaseModel):
    status: str
    version: str


class Me(BaseModel):
    user_id: str
    email: str | None = None
