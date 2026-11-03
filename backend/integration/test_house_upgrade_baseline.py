"""Passing old-client contracts and actual atomic upgrade/replay rehearsals."""

import subprocess

import pytest

from .upgrade_fixtures import (
    UpgradeHomes,
    assert_preserved,
    capture_home,
    populate_home,
    staged_migration,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def upgrade_homes(upgrade_home_factory):
    decorated = upgrade_home_factory(name="Existing nook", timezone="Asia/Singapore")
    other = upgrade_home_factory(name="Outsider home", timezone="America/Los_Angeles")
    empty = upgrade_home_factory(name="Empty inventory")
    populate_home(decorated, coins=137, wall="wall_mint", floor="floor_teal")
    populate_home(other, coins=421, wall="wall_yellow", floor="floor_brick")
    empty.stack.sql("delete from public.items where room_id=%s", (empty.room["id"],))
    return UpgradeHomes(decorated, other, empty)


def test_pinned_populated_fixture_has_preservable_state_and_real_access_boundaries(
    upgrade_homes,
):
    home = upgrade_homes.decorated
    versions = home.stack.sql(
        "select version from supabase_migrations.schema_migrations order by version"
    )
    assert versions == [(f"{number:04}",) for number in range(1, 11)]
    assert home.stack.sql("select to_regclass('public.areas')") == [(None,)]
    baseline = capture_home(home)
    assert baseline["rooms"][0]["coins"] == 137
    assert len(baseline["items"]) == 6
    assert sum(item["is_placed"] for item in baseline["items"]) == 4
    assert any(item["flipped"] for item in baseline["items"])
    assert any(item["item_key"] == "food_berries" for item in baseline["items"])
    assert len(baseline["pets"]) == 1
    assert len(baseline["eggs"]) == 2
    assert len(baseline["quest_posts"]) == len(baseline["reactions"]) == 1
    assert len(baseline["push_subscriptions"]) == 1
    assert capture_home(upgrade_homes.other)["rooms"][0]["coins"] == 421
    assert capture_home(upgrade_homes.empty)["items"] == []
    for actor in (home.owner, home.partner):
        visible = home.stack.request(
            "GET", f"/rest/v1/items?room_id=eq.{home.room['id']}", actor=actor
        )
        assert visible.status_code == 200
        assert {row["id"] for row in visible.json()} == {
            row["id"] for row in baseline["items"]
        }
    denied = home.stack.request(
        "GET",
        f"/rest/v1/items?room_id=eq.{home.room['id']}",
        actor=upgrade_homes.other.owner,
    )
    assert denied.status_code == 200
    assert denied.json() == []
    assert_preserved(home, baseline)


def test_legacy_purchase_place_move_flip_store_and_theme_payloads(upgrade_homes):
    home = upgrade_homes.decorated
    before = home.current_room()["coins"]
    purchased = home.rpc(
        home.owner, "buy_item", {"p_room": home.room["id"], "p_item_key": "stool"}
    )
    assert purchased.status_code == 200
    item = purchased.json()
    assert item["is_placed"] is False
    assert home.current_room()["coins"] == before - 15
    patches = [
        {"is_placed": True, "tile_x": 2, "tile_y": 4},
        {"tile_x": 3, "tile_y": 5},
        {"flipped": True},
        {"is_placed": False, "tile_x": None, "tile_y": None},
    ]
    expected = dict(item)
    for patch in patches:
        response = home.stack.request(
            "PATCH",
            f"/rest/v1/items?id=eq.{item['id']}",
            actor=home.partner,
            json=patch,
            headers={"Prefer": "return=representation"},
        )
        assert response.status_code == 200
        expected.update(patch)
        assert response.json() == [expected]
    theme = home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{home.room['id']}",
        actor=home.partner,
        json={"wall_key": "wall_wood", "floor_key": "floor_grey"},
    )
    assert theme.status_code in (200, 204)
    assert home.current_room()["wall_key"] == "wall_wood"
    assert home.current_room()["floor_key"] == "floor_grey"


@pytest.fixture
def migration_probe(upgrade_stack):
    """Clean only this disposable project's synthetic schema, column and ledger rows."""
    yield
    upgrade_stack.sql("drop schema if exists pocket_upgrade_probe cascade")
    upgrade_stack.sql(
        "alter table public.items drop column if exists pocket_upgrade_marker"
    )
    upgrade_stack.sql(
        "delete from supabase_migrations.schema_migrations where version=any(%s)",
        (["9001", "9002", "9003"],),
    )


def test_cli_applies_replays_and_rolls_back_real_ddl_and_data(
    upgrade_homes, migration_probe
):
    home = upgrade_homes.decorated
    before = capture_home(home)
    other_before = capture_home(upgrade_homes.other)
    empty_before = capture_home(upgrade_homes.empty)
    upgrade_sql = """
        create schema if not exists pocket_upgrade_probe;
        create table if not exists pocket_upgrade_probe.labels (
            id integer primary key, name text not null
        );
        insert into pocket_upgrade_probe.labels values (1, 'initial')
            on conflict (id) do nothing;
        alter table public.items add column if not exists pocket_upgrade_marker text;
        update public.items set pocket_upgrade_marker='initial'
            where is_placed and pocket_upgrade_marker is null;
    """
    with staged_migration(home.stack, "9001_upgrade_probe.sql", upgrade_sql):
        home.stack.apply_pending_migrations()
        assert_preserved(home, before)
        assert home.stack.sql(
            "select count(*) from public.items where pocket_upgrade_marker='initial'"
        ) == [(8,)]
        home.stack.sql(
            "update pocket_upgrade_probe.labels set name='partner edit' where id=1"
        )
        home.stack.sql(
            "update public.items set pocket_upgrade_marker='partner edit' where room_id=%s and is_placed",
            (home.room["id"],),
        )
        with staged_migration(home.stack, "9002_upgrade_replay.sql", upgrade_sql):
            home.stack.apply_pending_migrations()
            assert home.stack.sql("select name from pocket_upgrade_probe.labels") == [
                ("partner edit",)
            ]
            assert home.stack.sql(
                "select count(*) from public.items where room_id=%s and pocket_upgrade_marker='partner edit'",
                (home.room["id"],),
            ) == [(4,)]
            assert_preserved(home, before)
            failed_sql = """
                create table pocket_upgrade_probe.must_roll_back (id integer);
                update public.rooms set coins=coins+1000;
                select 1/0;
            """
            with (
                staged_migration(home.stack, "9003_upgrade_failure.sql", failed_sql),
                pytest.raises(RuntimeError, match="division by zero"),
            ):
                home.stack.apply_pending_migrations()
            assert home.stack.sql(
                "select to_regclass('pocket_upgrade_probe.must_roll_back')"
            ) == [(None,)]
            assert (
                home.stack.sql(
                    "select version from supabase_migrations.schema_migrations where version='9003'"
                )
                == []
            )
            assert_preserved(home, before)
            assert_preserved(upgrade_homes.other, other_before)
            assert_preserved(upgrade_homes.empty, empty_before)


def test_scratch_psql_transaction_flag_rolls_back_schema_and_wallet_changes(
    upgrade_homes, migration_probe
):
    home = upgrade_homes.decorated
    baseline = capture_home(home)
    # Same psql transaction/error flags as frontend/scripts/db-test-runner.ts.
    result = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            f"supabase_db_{home.stack.project_id}",
            "psql",
            "-X",
            "-U",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-q",
            "--single-transaction",
        ],
        input="""
            create schema pocket_upgrade_probe;
            alter table public.items add column pocket_upgrade_marker text;
            update public.rooms set coins=0;
            select 1/0;
        """,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "division by zero" in result.stderr
    assert home.stack.sql("select to_regnamespace('pocket_upgrade_probe')") == [(None,)]
    column = home.stack.sql(
        "select attname from pg_attribute where attrelid='public.items'::regclass and attname=%s and not attisdropped",
        ("pocket_upgrade_marker",),
    )
    assert column == []
    assert_preserved(home, baseline)
