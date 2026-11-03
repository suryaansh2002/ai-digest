"""Owned pre-area homes and field-preservation checks for future migrations."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .homes import Home
from .local_stack import LocalStack


@dataclass
class UpgradeHomes:
    decorated: Home
    other: Home
    empty: Home


def populate_home(home: Home, *, coins: int, wall: str, floor: str) -> None:
    """Arrange through real RPCs; SQL only fixes state that would take days."""
    room_id = home.room["id"]
    theme = home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{room_id}",
        actor=home.owner,
        json={"wall_key": wall, "floor_key": floor},
    )
    assert theme.status_code in (200, 204)
    starter_id = home.stack.sql(
        "select id from public.items where room_id=%s order by id limit 1",
        (room_id,),
    )[0][0]
    moved = home.stack.request(
        "PATCH",
        f"/rest/v1/items?id=eq.{starter_id}",
        actor=home.partner,
        json={"tile_x": 7, "tile_y": 8, "flipped": True},
    )
    assert moved.status_code in (200, 204)
    for key in ("stool", "food_berries"):
        bought = home.rpc(
            home.owner, "buy_item", {"p_room": room_id, "p_item_key": key}
        )
        assert bought.status_code == 200
        assert bought.json()["is_placed"] is False
    pet = home.hatch()
    home.stack.sql(
        "update public.pets set name='Rehearsal pet', fullness=61 where id=%s",
        (pet["id"],),
    )
    egg = home.rpc(home.partner, "buy_egg", {"p_room": room_id})
    assert egg.status_code == 200
    posted = home.post(home.owner)
    assert posted.status_code == 201
    reaction = home.stack.request(
        "POST",
        "/rest/v1/reactions",
        actor=home.partner,
        json={
            "post_id": posted.json()[0]["id"],
            "user_id": home.partner.id,
            "emoji": "🔥",
        },
    )
    assert reaction.status_code == 201
    subscription = home.stack.request(
        "POST",
        "/rest/v1/push_subscriptions",
        actor=home.owner,
        json={
            "user_id": home.owner.id,
            "endpoint": f"https://push.example.test/upgrade-{uuid4().hex}",
            "p256dh": "synthetic-key",
            "auth": "synthetic-auth",
        },
    )
    assert subscription.status_code == 201
    home.stack.sql(
        """update public.rooms set coins=%s, streak_count=6, best_streak=9,
           last_streak_date=(now() at time zone timezone)::date-1,
           last_reminder_date=(now() at time zone timezone)::date-1 where id=%s""",
        (coins, room_id),
    )


def capture_home(home: Home) -> dict[str, list[dict]]:
    """Capture old fields verbatim; future columns do not invalidate the baseline."""
    queries = {
        "rooms": "select to_jsonb(t) from public.rooms t where id=%s order by id",
        "room_members": "select to_jsonb(t) from public.room_members t where room_id=%s order by user_id",
        "items": "select to_jsonb(t) from public.items t where room_id=%s order by id",
        "pets": "select to_jsonb(t) from public.pets t where room_id=%s order by id",
        "eggs": "select to_jsonb(t) from public.eggs t where room_id=%s order by id",
        "quest_posts": "select to_jsonb(t) from public.quest_posts t where room_id=%s order by id",
        "reactions": "select to_jsonb(t) from public.reactions t where post_id in (select id from public.quest_posts where room_id=%s) order by post_id,user_id",
        "profiles": "select to_jsonb(t) from public.profiles t where id in (select user_id from public.room_members where room_id=%s) order by id",
        "push_subscriptions": "select to_jsonb(t) from public.push_subscriptions t where user_id in (select user_id from public.room_members where room_id=%s) order by id",
    }
    return {
        name: [row[0] for row in home.stack.sql(query, (home.room["id"],))]
        for name, query in queries.items()
    }


def assert_preserved(home: Home, baseline: dict[str, list[dict]]) -> None:
    after = capture_home(home)
    for table, before_rows in baseline.items():
        assert len(after[table]) == len(before_rows), f"{table}: row count changed"
        for before, current in zip(before_rows, after[table], strict=True):
            assert {key: current[key] for key in before} == before, (
                f"{table}: a pre-upgrade field changed"
            )


@contextmanager
def staged_migration(stack: LocalStack, filename: str, sql: str):
    """Only add a new rehearsal file inside this stack's verified temp project."""
    if Path(filename).name != filename or not filename.endswith(".sql"):
        raise ValueError("Expected a migration filename, not a path")
    directory = (stack.workdir / "supabase/migrations").resolve()
    if directory.parent.parent != stack.workdir.resolve():
        raise ValueError("Migration directory escaped the owned project")
    path = directory / filename
    with path.open("x", encoding="utf-8") as output:
        output.write(sql)
    try:
        yield path
    finally:
        path.unlink()
