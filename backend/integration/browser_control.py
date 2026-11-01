"""Loopback-only fixture capabilities for the disposable browser-test project."""

from collections.abc import Callable
from dataclasses import dataclass
from secrets import compare_digest, token_urlsafe
from typing import TYPE_CHECKING, Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from .local_stack import LocalStack


class Arrange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["wallet", "egg-ready", "pet-hunger"]
    coins: int = Field(default=200, ge=0, le=4000)
    fullness: int = Field(default=10, ge=0, le=100)


@dataclass
class Scope:
    id: str
    people: list[dict[str, str]]


class BrowserControl:
    def __init__(self, stack: "LocalStack"):
        self.stack = stack
        self.token = token_urlsafe(32)
        self.scopes: dict[str, Scope] = {}
        self.publish_update: Callable[[], str] | None = None

    def rows(self, query, params=()):
        from psycopg.rows import dict_row

        with self.stack.connect() as connection:
            cursor = connection.cursor(row_factory=dict_row)
            cursor.execute(query, params)
            return cursor.fetchall()

    def users(self, scope: Scope):
        return self.rows(
            "select id, email from auth.users where email=any(%s)",
            ([person["email"] for person in scope.people],),
        )

    def room_ids(self, scope: Scope):
        return [
            row["room_id"]
            for row in self.rows(
                "select distinct room_id from public.room_members where user_id=any(%s)",
                ([row["id"] for row in self.users(scope)],),
            )
        ]

    def state(self, scope: Scope):
        rooms = self.room_ids(scope)
        return {
            "users": self.users(scope),
            "rooms": self.rows(
                "select * from public.rooms where id=any(%s) order by created_at",
                (rooms,),
            ),
            "items": self.rows(
                "select * from public.items where room_id=any(%s)", (rooms,)
            ),
            "pets": self.rows(
                "select * from public.pets where room_id=any(%s)", (rooms,)
            ),
            "eggs": self.rows(
                "select * from public.eggs where room_id=any(%s)", (rooms,)
            ),
            "posts": self.rows(
                "select * from public.quest_posts where room_id=any(%s)", (rooms,)
            ),
        }

    def cleanup(self, scope: Scope):
        rooms = self.room_ids(scope)
        for room_id in rooms:
            paths = [
                row["name"]
                for row in self.rows(
                    "select name from storage.objects where bucket_id='quest-photos' and name like %s",
                    (f"{room_id}/%",),
                )
            ]
            if paths:
                response = self.stack.request(
                    "DELETE",
                    "/storage/v1/object/quest-photos",
                    admin=True,
                    json={"prefixes": paths},
                )
                response.raise_for_status()
        self.stack.sql("delete from public.rooms where id=any(%s)", (rooms,))
        for user in self.users(scope):
            self.stack.request(
                "DELETE", f"/auth/v1/admin/users/{user['id']}", admin=True
            ).raise_for_status()
        del self.scopes[scope.id]

    def attach(self, app: FastAPI):
        def authorize(authorization: Annotated[str | None, Header()] = None):
            if not authorization or not compare_digest(
                authorization, f"Bearer {self.token}"
            ):
                raise HTTPException(401, "Missing test-run authorization")

        def owned(scope_id: UUID) -> Scope:
            scope = self.scopes.get(str(scope_id))
            if scope is None:
                raise HTTPException(404, "Unknown test scope")
            return scope

        dependencies = [Depends(authorize)]

        @app.get("/__test/health", dependencies=dependencies)
        def health():
            return {"project_id": self.stack.project_id}

        @app.post("/__test/scopes", dependencies=dependencies)
        def create():
            scope_id = str(uuid4())
            scope = Scope(
                scope_id,
                [
                    {
                        "name": name,
                        "email": f"browser-{scope_id}-{index}@example.test",
                        "password": f"Test-{token_urlsafe(18)}-1!",
                    }
                    for index, name in enumerate(("Ada", "Bo", "Cy"))
                ],
            )
            self.scopes[scope_id] = scope
            return {"id": scope_id, "people": scope.people}

        @app.get("/__test/scopes/{scope_id}", dependencies=dependencies)
        def state(scope: Annotated[Scope, Depends(owned)]):
            return self.state(scope)

        @app.post("/__test/scopes/{scope_id}/arrange", dependencies=dependencies)
        def arrange(body: Arrange, scope: Annotated[Scope, Depends(owned)]):
            rooms = self.room_ids(scope)
            if len(rooms) != 1:
                raise HTTPException(
                    409, "Arrange requires this scope's one paired room"
                )
            room_id = rooms[0]
            if body.action == "wallet":
                self.stack.sql(
                    "update public.rooms set coins=%s where id=%s",
                    (body.coins, room_id),
                )
            elif body.action == "egg-ready":
                self.stack.sql(
                    "update public.eggs set hatches_at=now()-interval '1 minute' where room_id=%s",
                    (room_id,),
                )
            elif body.action == "pet-hunger":
                self.stack.sql(
                    "update public.pets set fullness=%s, last_fed_at=now() where room_id=%s",
                    (body.fullness, room_id),
                )
            return self.state(scope)

        @app.post("/__test/scopes/{scope_id}/publish-update", dependencies=dependencies)
        def publish(scope: Annotated[Scope, Depends(owned)]):
            if self.publish_update is None:
                raise HTTPException(409, "The owned production build is not ready")
            return {"version": self.publish_update()}

        @app.delete("/__test/scopes/{scope_id}", dependencies=dependencies)
        def remove(scope: Annotated[Scope, Depends(owned)]):
            self.cleanup(scope)
            return {"cleaned": True}
