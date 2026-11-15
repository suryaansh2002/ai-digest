"""Populated current-main 0025 -> 0026 atomic upgrade/replay on an owned stack."""

import time
from pathlib import Path

import pytest

from .area_helpers import buy, enable_expansion, read_areas
from .homes import homes_for_stack
from .local_stack import disposable_stack
from .rotation_helpers import read_item, save
from .theme_helpers import area, legacy_theme, save_theme
from .upgrade_fixtures import assert_preserved, capture_home, staged_migration

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def theme_upgrade_stack():
    with disposable_stack(migration_through="0025") as stack:
        yield stack


@pytest.fixture
def theme_upgrade_home_factory(theme_upgrade_stack):
    yield from homes_for_stack(theme_upgrade_stack)


def test_populated_upgrade_rolls_back_atomically_and_replays_without_reset(
    theme_upgrade_home_factory,
):
    make = theme_upgrade_home_factory
    home, other, empty = (
        make(name="Decorated old house"),
        make(name="Other old house"),
        make(name="Empty old house"),
    )
    stack = home.stack
    enable_expansion(home, coins=1500)
    receipt = buy(home, name="Existing guest room")
    assert (
        legacy_theme(
            home, {"wall_key": "wall_wood", "floor_key": "floor_brick"}
        ).status_code
        == 204
    )
    assert (
        legacy_theme(
            other, {"wall_key": "wall_mint", "floor_key": "floor_teal"}
        ).status_code
        == 204
    )
    item_id = stack.sql(
        "select id from public.items where room_id=%s order by id limit 1",
        (home.room["id"],),
    )[0][0]
    item = read_item(home, str(item_id))
    assert (
        save(
            home,
            item,
            p_area=receipt["area_id"],
            p_tile_x=2,
            p_tile_y=4,
            p_flipped=True,
        ).status_code
        == 200
    )
    home.hatch()
    home.ready_egg()
    assert home.post(home.owner).status_code == 201
    # Current main already has notification history and per-member arrival cooldowns.
    # Preserve populated values as well as schema, not just their empty defaults.
    stack.sql(
        "update public.room_members set last_arrival_notified_at='2026-11-10T10:00:00Z' "
        "where room_id=%s",
        (home.room["id"],),
    )
    stack.sql(
        "insert into public.notification_history(recipient_id,sender_id,kind,key,title,body,status) "
        "values (%s,%s,'nudge','hug','A hug','Upgrade rehearsal','sent')",
        (home.partner.id, home.owner.id),
    )
    history = stack.sql(
        "select to_jsonb(n) from public.notification_history n order by id"
    )
    stack.sql("delete from public.items where room_id=%s", (empty.room["id"],))
    homes = [home, other, empty]
    before = [capture_home(value) for value in homes]
    old_areas = stack.sql("select to_jsonb(a) from public.areas a order by id")
    receipts = stack.sql("select to_jsonb(p) from public.area_purchases p order by id")
    filename = "0026_area_themes.sql"
    migration = (
        Path(__file__).resolve().parents[1] / "supabase/migrations" / filename
    ).read_text(encoding="utf-8")
    broken = migration + "\nselect 1/0;"
    with (
        staged_migration(stack, filename, broken),
        pytest.raises(RuntimeError, match="division by zero"),
    ):
        stack.apply_pending_migrations()
    assert stack.sql(
        "select count(*) from information_schema.columns where table_schema='public' and table_name='areas' and column_name='theme_revision'"
    ) == [(0,)]
    assert stack.sql(
        "select count(*) from information_schema.columns where table_schema='public' and table_name='rooms' and column_name='area_theme_contract_version'"
    ) == [(0,)]
    for value, baseline in zip(homes, before, strict=True):
        assert_preserved(value, baseline)
    assert (
        stack.sql("select to_jsonb(n) from public.notification_history n order by id")
        == history
    )
    with staged_migration(stack, filename, migration):
        stack.apply_pending_migrations()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            response = stack.request(
                "GET", "/rest/v1/areas?select=theme_revision&limit=1", actor=home.owner
            )
            if response.status_code == 200:
                break
            time.sleep(0.05)
        assert response.status_code == 200, response.text
        for value, baseline in zip(homes, before, strict=True):
            assert_preserved(value, baseline)
            living = area(value)
            h = value.current_room()
            assert h["area_theme_contract_version"] == 1
            assert (
                living["wall_key"],
                living["floor_key"],
                living["theme_revision"],
            ) == (h["wall_key"], h["floor_key"], 0)
            assert all(
                (a["wall_key"], a["floor_key"], a["theme_revision"])
                == ("wall_default", "floor_default", 0)
                for a in read_areas(value)
                if a["id"] != living["id"]
            )
        assert (
            stack.sql(
                "select to_jsonb(n) from public.notification_history n order by id"
            )
            == history
        )
        current = {
            row[0]["id"]: row[0]
            for row in stack.sql("select to_jsonb(a) from public.areas a order by id")
        }
        for (old,) in old_areas:
            assert {key: current[old["id"]][key] for key in old} == old
        assert (
            stack.sql("select to_jsonb(p) from public.area_purchases p order by id")
            == receipts
        )
        assert save_theme(home, area(home, "kitchen")).status_code == 200
        assert save_theme(home, area(home)).status_code == 200
        assert legacy_theme(home, {"floor_key": "floor_brick"}).status_code == 204
        latest = [capture_home(value) for value in homes]
        styles = stack.sql("select to_jsonb(a) from public.areas a order by id")
        with staged_migration(stack, "9002_area_themes_replay.sql", migration):
            stack.apply_pending_migrations()
        assert stack.sql("select to_jsonb(a) from public.areas a order by id") == styles
        assert (
            stack.sql(
                "select to_jsonb(n) from public.notification_history n order by id"
            )
            == history
        )
        for value, baseline in zip(homes, latest, strict=True):
            assert_preserved(value, baseline)
        new_home = make(name="Created after upgrade")
        assert len(read_areas(new_home)) == 4
        assert all(a["theme_revision"] == 0 for a in read_areas(new_home))
