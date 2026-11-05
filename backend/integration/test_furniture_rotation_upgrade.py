"""Actual 0021 upgrade/rollback/replay on populated pre-rotation homes.

Run in a separate pytest invocation from the fresh-stack tests, keeping just
one five-container Supabase stack alive at a time.
"""

import time
from pathlib import Path
from uuid import uuid4

import pytest

from .area_helpers import buy, enable_expansion, place, read_areas
from .homes import homes_for_stack
from .local_stack import disposable_stack
from .rotation_helpers import activate, placement_body, read_item, save, saved
from .upgrade_fixtures import assert_preserved, capture_home, staged_migration

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def rotation_upgrade_stack():
    with disposable_stack(migration_through="0020") as stack:
        yield stack


@pytest.fixture
def rotation_upgrade_home_factory(rotation_upgrade_stack):
    yield from homes_for_stack(rotation_upgrade_stack)


def test_populated_upgrade_is_atomic_and_replay_preserves_saved_rotations(
    rotation_upgrade_home_factory,
):
    make = rotation_upgrade_home_factory
    home = make(name="Decorated pre-rotation home")
    other = make(name="Separate household")
    empty = make(name="Empty pre-rotation home")
    stack = home.stack
    enable_expansion(home, coins=1400)
    receipt = buy(home, name="Existing guest room")
    key = "upgrade_rotation_probe_" + uuid4().hex
    stack.sql(
        "insert into public.catalog(key,kind,name,price,purchasable) values(%s,'furniture','Upgrade probe',20,true)",
        (key,),
    )
    item = saved(
        home.rpc(home.owner, "buy_item", {"p_room": home.room["id"], "p_item_key": key})
    )
    assert place(home, item["id"], receipt["area_id"]).status_code == 200
    saved(
        home.rpc(
            home.owner,
            "buy_item",
            {"p_room": home.room["id"], "p_item_key": "food_berries"},
        )
    )
    stack.sql("delete from public.items where room_id=%s", (empty.room["id"],))
    homes = (home, other, empty)
    baseline = [capture_home(value) for value in homes]
    areas_before = stack.sql("select to_jsonb(a) from public.areas a order by id")
    receipts_before = stack.sql(
        "select to_jsonb(p) from public.area_purchases p order by id"
    )
    assert stack.sql(
        "select version from supabase_migrations.schema_migrations order by version"
    ) == [(f"{n:04}",) for n in range(1, 21)]
    migration = (
        Path(__file__).resolve().parents[1]
        / "supabase/migrations/0021_furniture_rotation.sql"
    ).read_text(encoding="utf-8")
    filename = "0021_furniture_rotation.sql"
    with (
        staged_migration(stack, filename, migration + "\nselect 1/0;"),
        pytest.raises(RuntimeError, match="division by zero"),
    ):
        stack.apply_pending_migrations()
    assert stack.sql(
        "select count(*) from information_schema.columns where table_schema='public' and table_name='items' and column_name='rotation'"
    ) == [(0,)]
    assert stack.sql(
        "select count(*) from supabase_migrations.schema_migrations where version='0021'"
    ) == [(0,)]
    for value, before in zip(homes, baseline, strict=True):
        assert_preserved(value, before)
    # Rollback also restored old column grants, not merely the data/columns.
    old = baseline[1]["items"][0]
    old_patch = stack.request(
        "PATCH",
        f"/rest/v1/items?id=eq.{old['id']}",
        actor=other.owner,
        json={"flipped": old["flipped"]},
    )
    assert old_patch.status_code in (200, 204)
    with staged_migration(stack, filename, migration):
        stack.apply_pending_migrations()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        response = stack.request(
            "GET",
            f"/rest/v1/items?id=eq.{item['id']}&select=rotation,placement_version",
            actor=home.owner,
        )
        if response.status_code == 200:
            break
        time.sleep(0.05)
    assert response.status_code == 200, response.text
    for value, before in zip(homes, baseline, strict=True):
        assert_preserved(value, before)
        assert value.current_room()["furniture_contract_version"] == 1
        assert value.current_room()["furniture_rotation_enabled"] is False
    assert stack.sql(
        "select count(*) from public.items where rotation<>0 or placement_version<>0"
    ) == [(0,)]
    assert (
        stack.sql("select to_jsonb(a) from public.areas a order by id") == areas_before
    )
    assert (
        stack.sql("select to_jsonb(p) from public.area_purchases p order by id")
        == receipts_before
    )
    assert stack.sql(
        "select count(*) from public.items where room_id=%s", (empty.room["id"],)
    ) == [(0,)]
    refused = stack.request(
        "PATCH",
        f"/rest/v1/items?id=eq.{old['id']}",
        actor=other.owner,
        json={"flipped": True},
    )
    assert refused.status_code == 403
    # The existing seven-argument client still edits unactivated houses.
    old_rpc = {
        "p_room": other.room["id"],
        "p_item": old["id"],
        "p_area": old["area_id"],
        "p_is_placed": old["is_placed"],
        "p_tile_x": old["tile_x"],
        "p_tile_y": old["tile_y"],
        "p_flipped": not old["flipped"],
    }
    assert (
        saved(other.rpc(other.owner, "set_item_placement", old_rpc))[
            "placement_version"
        ]
        == 1
    )
    stack.sql(
        "update public.catalog set allowed_rotations='{0,90}' where key=%s", (key,)
    )
    activate(home)
    turned = saved(save(home, read_item(home, item["id"]), p_rotation=90))
    stack.sql(
        "update public.rooms set furniture_rotation_enabled=false where id=%s",
        (home.room["id"],),
    )
    before_replay = [capture_home(value) for value in homes]
    # The CLI requires every applied version to remain in its local directory.
    # Keep the original beside the replay instead of repairing migration history.
    with (
        staged_migration(stack, filename, migration),
        staged_migration(stack, "9001_furniture_rotation_replay.sql", migration),
    ):
        stack.apply_pending_migrations()
    for value, before in zip(homes, before_replay, strict=True):
        assert_preserved(value, before)
    assert read_item(home, item["id"]) == turned
    assert home.current_room()["furniture_contract_version"] == 2
    assert home.current_room()["furniture_rotation_enabled"] is False
    # Refreshing the source-generated seed keeps unknown test keys and all poses.
    seed = (
        Path(__file__).resolve().parents[1] / "supabase/seed_catalog.sql"
    ).read_text(encoding="utf-8")
    with stack.connect(autocommit=False) as connection:
        connection.execute(seed)
    assert read_item(home, item["id"]) == turned
    modern = saved(save(home, turned, p_flipped=not turned["flipped"]))
    assert (
        modern["rotation"] == 90
        and modern["placement_version"] == turned["placement_version"] + 1
    )
    legacy = placement_body(modern)
    del legacy["p_rotation"], legacy["p_expected_version"]
    rejected = home.rpc(home.owner, "set_item_placement", legacy)
    assert (
        rejected.status_code == 400
        and rejected.json()["message"] == "furniture_client_update_required"
    )
    assert len(read_areas(home)) == 5
