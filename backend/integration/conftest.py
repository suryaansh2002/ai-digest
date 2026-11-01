import os
from dataclasses import dataclass, field
from uuid import uuid4

import pytest

from .local_stack import Actor, LocalStack, disposable_stack


@pytest.fixture(autouse=True)
def local_environment(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("POCKET_", "VITE_", "SUPABASE_")) or key.upper() in {
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
        }:
            monkeypatch.delenv(key)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")


@pytest.fixture(scope="session")
def stack():
    with disposable_stack() as local:
        yield local


@dataclass
class Home:
    stack: LocalStack
    owner: Actor
    partner: Actor
    outsider: Actor
    room: dict
    uploads: list[str] = field(default_factory=list)

    def rpc(self, actor: Actor, name: str, body: dict):
        return self.stack.request(
            "POST", f"/rest/v1/rpc/{name}", actor=actor, json=body
        )

    def current_room(self) -> dict:
        response = self.stack.request(
            "GET", f"/rest/v1/rooms?id=eq.{self.room['id']}", actor=self.owner
        )
        assert response.status_code == 200
        return response.json()[0]

    def today(self) -> str:
        return str(
            self.stack.sql(
                "select (now() at time zone timezone)::date from public.rooms where id=%s",
                (self.room["id"],),
            )[0][0]
        )

    def post(self, actor: Actor, *, day: str | None = None):
        return self.stack.request(
            "POST",
            "/rest/v1/quest_posts",
            actor=actor,
            json={
                "room_id": self.room["id"],
                "user_id": actor.id,
                "quest_date": day or self.today(),
                "photo_path": f"{self.room['id']}/{actor.id}/{uuid4().hex}.jpg",
            },
            headers={"Prefer": "return=representation"},
        )

    def ready_egg(self) -> dict:
        response = self.rpc(self.owner, "buy_egg", {"p_room": self.room["id"]})
        assert response.status_code == 200
        egg = response.json()
        self.stack.sql(
            "update public.eggs set hatches_at=now()-interval '1 minute' where id=%s",
            (egg["id"],),
        )
        return egg

    def hatch(self) -> dict:
        egg = self.ready_egg()
        response = self.rpc(self.owner, "hatch_egg", {"p_egg": egg["id"]})
        assert response.status_code == 200
        return response.json()


@pytest.fixture
def home_factory(stack: LocalStack):
    homes: list[Home] = []
    actors: list[Actor] = []

    def create(*, paired: bool = True):
        people = []
        for _ in range(3):
            actor = stack.new_actor()
            people.append(actor)
            actors.append(actor)
        response = stack.request(
            "POST",
            "/rest/v1/rpc/create_room",
            actor=people[0],
            json={"p_name": "Integration home", "p_timezone": "UTC"},
        )
        assert response.status_code == 200, f"Create room: {response.text}"
        home = Home(stack, *people, response.json())
        homes.append(home)
        if paired:
            response = home.rpc(
                home.partner, "join_room", {"p_code": home.room["invite_code"]}
            )
            assert response.status_code == 200, f"Join room: {response.text}"
        return home

    yield create

    for home in homes:
        if home.uploads:
            response = stack.request(
                "DELETE",
                "/storage/v1/object/quest-photos",
                admin=True,
                json={"prefixes": home.uploads},
            )
            assert response.status_code == 200
        stack.sql("delete from public.rooms where id=%s", (home.room["id"],))
    for actor in actors:
        response = stack.request(
            "DELETE", f"/auth/v1/admin/users/{actor.id}", admin=True
        )
        assert response.status_code in (200, 204)


@pytest.fixture
def home(home_factory):
    return home_factory()
