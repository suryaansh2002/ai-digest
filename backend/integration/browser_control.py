"""Loopback-only fixture capabilities for the disposable browser-test project."""

from collections.abc import Callable
from dataclasses import dataclass
from secrets import compare_digest, token_urlsafe
from threading import Lock
from typing import TYPE_CHECKING, Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from .local_stack import LocalStack


class Arrange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal[
        "wallet",
        "egg-ready",
        "pet-hunger",
        "expansion",
        "many-rooms",
        "word-seed",
        "furniture",
        "lights",
        "objects",
    ]
    coins: int = Field(default=200, ge=0, le=4000)
    fullness: int = Field(default=10, ge=0, le=100)
    seed: int = Field(default=777, ge=1, le=2_000_000_000)
    enabled: bool = True


@dataclass
class Scope:
    id: str
    people: list[dict[str, str]]


class BrowserControl:
    def __init__(self, stack: "LocalStack"):
        self.stack = stack
        self.token = token_urlsafe(32)
        self.scopes: dict[str, Scope] = {}
        self.cleaned_scopes: set[str] = set()
        self.cleanup_lock = Lock()
        self.publish_update: Callable[[], str] | None = None
        self.publish_baseline: Callable[[], str] | None = None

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
            "areas": self.rows(
                "select * from public.areas where room_id=any(%s) order by created_at,id",
                (rooms,),
            ),
            "area_purchases": self.rows(
                "select * from public.area_purchases where room_id=any(%s) order by created_at,id",
                (rooms,),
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
            elif body.action == "expansion":
                self.stack.sql(
                    "update public.rooms set area_expansion_enabled=true,coins=%s where id=%s",
                    (body.coins, room_id),
                )
            elif body.action == "furniture":
                self.stack.sql(
                    "update public.rooms set furniture_contract_version=2,furniture_rotation_enabled=%s,coins=%s where id=%s",
                    (body.enabled, body.coins, room_id),
                )
            elif body.action in ("lights", "objects"):
                # Fixed, owned visual fixture; no arbitrary item/SQL mutation endpoint.
                self.stack.sql(
                    "update public.rooms set furniture_contract_version=2,furniture_rotation_enabled=true,area_expansion_enabled=true,coins=%s where id=%s",
                    (body.coins, room_id),
                )
                self.stack.sql(
                    "update public.items set is_placed=false,area_id=null,tile_x=null,tile_y=null where room_id=%s",
                    (room_id,),
                )
                self.stack.sql(
                    """insert into public.items(room_id,item_key,is_placed,area_id,tile_x,tile_y)
                    select a.room_id,v.key,true,a.id,v.x::smallint,5::smallint from public.areas a
                    cross join (values ('lamp_cream',1),('lamp_blue',3),('kitchen_tripod_lamp',5),
                      ('lamp_study_tall',7),('lamp_study_compact',9),('lamp_wide_shade',11),('fireplace',13)) v(key,x)
                    where a.room_id=%s and a.template_key='living_room' and a.starter_slot=1""",
                    (room_id,),
                )
                self.stack.sql(
                    """update public.items i set is_placed=true,area_id=a.id,tile_x=5,tile_y=8
                    from public.areas a where i.room_id=%s and i.item_key='sofa_basic'
                    and a.room_id=i.room_id and a.template_key='living_room' and a.starter_slot=1""",
                    (room_id,),
                )
                if body.action == "objects":
                    self.stack.sql(
                        """insert into public.items(room_id,item_key,is_placed,area_id,tile_x,tile_y,purchase_price)
                        select a.room_id,v.key,true,a.id,v.x::smallint,8::smallint,v.price from public.areas a
                        cross join (values ('tv',1,120),('record_player',5,90),('piano',10,160)) v(key,x,price)
                        where a.room_id=%s and a.template_key='living_room' and a.starter_slot=1""",
                        (room_id,),
                    )
                    self.stack.sql(
                        "update public.items set tile_y=10 where room_id=%s and item_key='sofa_basic'",
                        (room_id,),
                    )
            elif body.action == "word-seed":
                # Gives the room's open word-guess round a known seed, so a browser test can work out the
                # secret word from the answers file without the app ever exposing it.
                self.stack.sql(
                    "update public.game_sessions set seed=%s where room_id=%s and game_key='word_guess' and status='active'",
                    (body.seed, room_id),
                )
            elif body.action == "many-rooms":
                key = "browser_" + uuid4().hex
                with self.stack.connect(autocommit=False) as connection:
                    connection.execute(
                        "insert into public.house_types(key,version,name,max_total_rooms) values (%s,1,'Large test house',110)",
                        (key,),
                    )
                    for template, count in (
                        ("living_room", 101),
                        ("kitchen", 1),
                        ("bedroom", 1),
                        ("bathroom", 1),
                    ):
                        connection.execute(
                            "insert into public.house_type_rooms values (%s,1,%s,%s,%s)",
                            (key, template, count, count + 2),
                        )
                    connection.execute(
                        "update public.rooms set house_type_key=%s,house_type_version=1,area_expansion_enabled=true where id=%s",
                        (key, room_id),
                    )
                    connection.execute(
                        "insert into public.areas(room_id,template_key,name,starter_slot) select %s,'living_room','Living room '||n,n from generate_series(2,101) n",
                        (room_id,),
                    )
            return self.state(scope)

        @app.post("/__test/scopes/{scope_id}/publish-update", dependencies=dependencies)
        def publish(scope: Annotated[Scope, Depends(owned)]):
            if self.publish_update is None:
                raise HTTPException(409, "The owned production build is not ready")
            return {"version": self.publish_update()}

        @app.post(
            "/__test/scopes/{scope_id}/publish-baseline", dependencies=dependencies
        )
        def publish_baseline(scope: Annotated[Scope, Depends(owned)]):
            if self.publish_baseline is None:
                raise HTTPException(409, "The owned baseline build is not ready")
            return {"revision": self.publish_baseline()}

        @app.delete("/__test/scopes/{scope_id}", dependencies=dependencies)
        def remove(scope_id: UUID):
            # A lost response must not replay DB cleanup or turn success into 404.
            # Tombstones are limited to this disposable controller's owned IDs.
            key = str(scope_id)
            with self.cleanup_lock:
                if key in self.cleaned_scopes:
                    return {"cleaned": True}
                scope = self.scopes.get(key)
                if scope is None:
                    raise HTTPException(404, "Unknown fixture scope")
                self.cleanup(scope)
                self.cleaned_scopes.add(key)
            return {"cleaned": True}
