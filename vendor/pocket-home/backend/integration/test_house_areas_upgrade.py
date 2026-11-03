"""The actual 0011 SQL on populated 0010 homes: failure, upgrade and replay."""

import time
from pathlib import Path

import pytest

from .area_helpers import (
    buy,
    enable_expansion,
    get_quote,
    place,
    purchase_body,
    read_areas,
)
from .upgrade_fixtures import (
    assert_preserved,
    capture_home,
    populate_home,
    staged_migration,
)

pytestmark = pytest.mark.integration


def test_real_migration_is_atomic_and_replay_preserves_paid_rooms_policy_and_layout(
    upgrade_home_factory,
):
    first = upgrade_home_factory(name="Preserve our nook", timezone="Asia/Singapore")
    other = upgrade_home_factory(name="Separate household")
    empty = upgrade_home_factory(name="Empty inventory")
    populate_home(first, coins=137, wall="wall_mint", floor="floor_teal")
    populate_home(other, coins=421, wall="wall_yellow", floor="floor_brick")
    empty.stack.sql("delete from public.items where room_id=%s", (empty.room["id"],))
    homes = (first, other, empty)
    before = [capture_home(home) for home in homes]
    path = (
        Path(__file__).resolve().parents[1] / "supabase/migrations/0011_house_areas.sql"
    )
    migration = path.read_text(encoding="utf-8")
    stack = first.stack

    with (
        staged_migration(stack, path.name, migration + "\nselect 1/0;\n"),
        pytest.raises(RuntimeError, match="division by zero"),
    ):
        stack.apply_pending_migrations()
    assert stack.sql("select to_regclass('public.areas')") == [(None,)]
    assert (
        stack.sql(
            "select version from supabase_migrations.schema_migrations where version='0011'"
        )
        == []
    )
    for home, baseline in zip(homes, before, strict=True):
        assert_preserved(home, baseline)

    with staged_migration(stack, path.name, migration):
        stack.apply_pending_migrations()
        # NOTIFY triggers a schema-cache reload after commit; wait for readiness,
        # not a guessed fixed delay, before exercising the new REST resources.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            response = stack.request("GET", "/rest/v1/areas?limit=0", actor=first.owner)
            if response.status_code == 200:
                break
            time.sleep(0.05)
        else:
            pytest.fail("PostgREST did not load the new area schema")

        for home, baseline in zip(homes, before, strict=True):
            assert_preserved(home, baseline)
            areas = read_areas(home)
            assert len(areas) == 4
            living = next(a["id"] for a in areas if a["template_key"] == "living_room")
            rows = stack.request(
                "GET", f"/rest/v1/items?room_id=eq.{home.room['id']}", actor=home.owner
            ).json()
            assert all(
                row["area_id"] == (living if row["is_placed"] else None) for row in rows
            )
            assert home.current_room()["coins"] == baseline["rooms"][0]["coins"]

        enable_expansion(first, coins=1000)
        receipt = buy(first, name="Guest bedroom")
        living = next(
            a for a in read_areas(first) if a["template_key"] == "living_room"
        )
        renamed = stack.request(
            "PATCH",
            f"/rest/v1/areas?id=eq.{living['id']}",
            actor=first.partner,
            json={"name": "Quiet space"},
        )
        assert renamed.status_code in (200, 204)
        item = next(row for row in before[0]["items"] if row["is_placed"])
        assert place(first, item["id"], receipt["area_id"]).status_code == 200

        old_quote = purchase_body(first)
        with stack.connect(autocommit=False) as connection:
            connection.execute(
                "insert into public.house_types(key,version,name,max_total_rooms) values ('starter_cottage',2,'Reviewed larger policy',7)"
            )
            connection.execute("""insert into public.house_type_rooms
                select house_type_key,2,template_key,starter_count,
                  case when template_key='bedroom' then 4 else max_count end
                from public.house_type_rooms where house_type_key='starter_cottage' and house_type_version=1""")
            connection.execute(
                "update public.rooms set house_type_version=2 where id=%s",
                (first.room["id"],),
            )
        stale = first.rpc(first.owner, "buy_area", old_quote)
        assert (
            stale.status_code == 400 and stale.json()["message"] == "area_quote_changed"
        )
        stack.sql(
            "update public.area_templates set base_price=250,purchasable=false where key='bedroom'"
        )
        expected_templates = stack.sql(
            "select to_jsonb(t) from public.area_templates t order by key"
        )
        expected_areas = stack.sql("select to_jsonb(a) from public.areas a order by id")
        expected_receipts = stack.sql(
            "select to_jsonb(p) from public.area_purchases p order by id"
        )
        after_edits = [capture_home(home) for home in homes]

        with staged_migration(stack, "9004_house_area_replay.sql", migration):
            stack.apply_pending_migrations()
        for home, baseline in zip(homes, after_edits, strict=True):
            assert_preserved(home, baseline)
        assert (
            stack.sql("select to_jsonb(t) from public.area_templates t order by key")
            == expected_templates
        )
        assert (
            stack.sql("select to_jsonb(a) from public.areas a order by id")
            == expected_areas
        )
        assert (
            stack.sql("select to_jsonb(p) from public.area_purchases p order by id")
            == expected_receipts
        )
        assert first.current_room()["house_type_version"] == 2
        assert get_quote(first)["status"] == "area_template_unavailable"
        assert stack.sql(
            "select count(*) from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='areas'"
        ) == [(1,)]
