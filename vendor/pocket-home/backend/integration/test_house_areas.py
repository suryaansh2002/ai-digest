"""Real Auth/RLS, capped Fibonacci purchases, retry and concurrent spend checks."""

from contextlib import contextmanager
from uuid import UUID, uuid4

import pytest
from psycopg.errors import RaiseException

from .area_helpers import (
    buy,
    enable_expansion,
    get_quote,
    place,
    purchase_body,
    read_areas,
    state,
)
from .concurrency import room_lock

pytestmark = pytest.mark.integration


@pytest.fixture
def expanded_home(home):
    enable_expansion(home)
    return home


@pytest.fixture
def policy_factory(stack):
    owned = []

    def assign(home, *, cap=12, bedrooms=5, multiple_starters=False):
        key = "fixture_" + uuid4().hex
        with stack.connect(autocommit=False) as connection:
            connection.execute(
                "insert into public.house_types(key,version,name,max_total_rooms) values (%s,1,'Synthetic house',%s)",
                (key, cap),
            )
            for template, starters, maximum in (
                ("living_room", 1, 2),
                ("kitchen", 1, 2),
                ("bedroom", 2 if multiple_starters else 1, bedrooms),
                ("bathroom", 2 if multiple_starters else 1, 3),
            ):
                connection.execute(
                    "insert into public.house_type_rooms values (%s,1,%s,%s,%s)",
                    (key, template, starters, maximum),
                )
            connection.execute(
                "update public.rooms set house_type_key=%s,house_type_version=1 where id=%s",
                (key, home.room["id"]),
            )
            connection.execute(
                """
                insert into public.areas(room_id,template_key,name,starter_slot)
                select h.id,r.template_key,t.name,s.slot from public.rooms h
                join public.house_type_rooms r on r.house_type_key=h.house_type_key and r.house_type_version=h.house_type_version
                join public.area_templates t on t.key=r.template_key
                cross join lateral generate_series(1,r.starter_count) s(slot)
                where h.id=%s and not exists (select 1 from public.areas a where a.room_id=h.id and a.template_key=r.template_key and a.starter_slot=s.slot)
            """,
                (home.room["id"],),
            )
        owned.append((key, home.room["id"]))
        return key

    yield assign
    for key, room in owned:
        stack.sql("delete from public.rooms where id=%s", (room,))
        # Published policies are deliberately permanent, including after their
        # last house is deleted. The owned stack removes its catalogue on exit.


def assert_refused(home, body, message, *, actor=None):
    before = state(home)
    response = home.rpc(actor or home.owner, "buy_area", body)
    assert response.status_code == 400, response.text
    assert response.json()["message"] == message
    assert state(home) == before


def test_four_free_starters_and_rollout_gate_preserve_existing_house(home):
    areas = read_areas(home)
    assert {(a["template_key"], a["starter_slot"]) for a in areas} == {
        ("living_room", 1),
        ("kitchen", 1),
        ("bedroom", 1),
        ("bathroom", 1),
    }
    assert len(areas) == 4
    assert state(home) == (200, 4, 0)
    living = next(a["id"] for a in areas if a["template_key"] == "living_room")
    assert home.stack.sql(
        "select distinct area_id from public.items where room_id=%s and is_placed",
        (home.room["id"],),
    ) == [(UUID(living),)]
    assert get_quote(home)["status"] == "area_expansion_not_enabled"
    forged = home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{home.room['id']}",
        actor=home.owner,
        json={"area_expansion_enabled": True},
    )
    assert forged.status_code == 403
    assert home.current_room()["area_expansion_enabled"] is False


def test_fibonacci_price_function_and_overflow_are_bounded(stack):
    assert stack.sql("select public.area_price(200,n) from generate_series(1,8) n") == [
        (n,) for n in (200, 400, 600, 1000, 1600, 2600, 4200, 6800)
    ]
    with pytest.raises(RaiseException, match="area_price_overflow"):
        stack.sql("select public.area_price(2147483647,2147483647)")


def test_paid_instances_are_distinct_named_rooms_with_independent_template_prices(
    expanded_home,
):
    home = expanded_home
    bedroom = buy(home, name="  Kitchen  ")
    assert bedroom["coins_paid"] == 200
    assert bedroom["requested_name"] == "Kitchen"
    assert get_quote(home)["price"] == 400
    assert get_quote(home, "bathroom")["price"] == 200
    bathroom = buy(home, template="bathroom", name="Kitchen", actor=home.partner)
    assert bathroom["coins_paid"] == 200
    assert bathroom["area_id"] != bedroom["area_id"]
    assert state(home) == (4600, 6, 2)
    assert get_quote(home)["status"] == "house_full"
    assert_refused(home, purchase_body(home), "house_full")


def test_template_limit_includes_free_starter_even_with_house_space(expanded_home):
    home = expanded_home
    assert get_quote(home, "kitchen")["status"] == "area_template_limit"
    assert_refused(home, purchase_body(home, template="kitchen"), "area_template_limit")


def test_multiple_starter_slots_and_actual_later_fibonacci_prices(
    expanded_home, policy_factory
):
    home = expanded_home
    policy_factory(home, bedrooms=6, multiple_starters=True)
    areas = read_areas(home)
    assert {a["starter_slot"] for a in areas if a["template_key"] == "bedroom"} == {
        1,
        2,
    }
    assert len(areas) == 6
    assert [buy(home)["coins_paid"] for _ in range(4)] == [200, 400, 600, 1000]
    assert get_quote(home)["status"] == "area_template_limit"
    assert state(home) == (2800, 10, 4)


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("p_name", "   ", "invalid_area_purchase"),
        ("p_name", "\t\n", "invalid_area_purchase"),
        ("p_name", "x" * 41, "invalid_area_purchase"),
        ("p_name", None, "invalid_area_purchase"),
        ("p_request_id", None, "invalid_area_purchase"),
        ("p_expected_price", 0, "area_quote_changed"),
        ("p_expected_price", None, "area_quote_changed"),
        ("p_expected_ordinal", 2, "area_quote_changed"),
        ("p_pricing_version", -1, "area_quote_changed"),
        ("p_house_type_key", "forged", "area_quote_changed"),
        ("p_house_type_version", 99, "area_quote_changed"),
    ],
)
def test_invalid_or_forged_purchase_intent_never_spends(
    expanded_home, field, value, message
):
    body = purchase_body(expanded_home)
    body[field] = value
    assert_refused(expanded_home, body, message)


def test_insufficient_funds_never_creates_a_room(home):
    enable_expansion(home, coins=199)
    assert get_quote(home)["affordable"] is False
    assert_refused(home, purchase_body(home), "not enough coins")


def test_retry_returns_original_receipt_after_rename_price_change_and_full_capacity(
    expanded_home,
):
    home = expanded_home
    body = purchase_body(home)
    original = home.rpc(home.owner, "buy_area", body)
    assert original.status_code == 200
    receipt = original.json()
    renamed = home.stack.request(
        "PATCH",
        f"/rest/v1/areas?id=eq.{receipt['area_id']}",
        actor=home.partner,
        json={"name": "Library"},
    )
    assert renamed.status_code in (200, 204)
    buy(home, template="bathroom")
    home.stack.sql(
        "update public.rooms set area_expansion_enabled=false where id=%s",
        (home.room["id"],),
    )
    before = state(home)
    again = home.rpc(home.owner, "buy_area", body)
    assert again.status_code == 200
    assert again.json() == receipt
    assert state(home) == before
    assert_refused(home, {**body, "p_name": "Different"}, "area_request_conflict")
    assert_refused(home, body, "area_request_conflict", actor=home.partner)


@contextmanager
def template_setting(stack, **settings):
    before = stack.sql(
        "select base_price,purchasable from public.area_templates where key='bedroom'"
    )[0]
    # Fixed column names only; never interpolate client-supplied SQL identifiers.
    if "base_price" in settings:
        stack.sql(
            "update public.area_templates set base_price=%s where key='bedroom'",
            (settings["base_price"],),
        )
    if "purchasable" in settings:
        stack.sql(
            "update public.area_templates set purchasable=%s where key='bedroom'",
            (settings["purchasable"],),
        )
    try:
        yield
    finally:
        stack.sql(
            "update public.area_templates set base_price=%s,purchasable=%s where key='bedroom'",
            before,
        )


def test_quote_rechecks_availability_price_version_and_overflow(expanded_home):
    home = expanded_home
    body = purchase_body(home)
    with template_setting(home.stack, base_price=201):
        assert_refused(home, body, "area_quote_changed")
    with template_setting(home.stack, purchasable=False):
        assert_refused(home, body, "area_template_unavailable")
    buy(home)
    with template_setting(home.stack, base_price=2147483647):
        assert_refused(
            home, body | {"p_request_id": str(uuid4())}, "area_price_overflow"
        )


def test_rpc_rejects_nonmember_and_anonymous_and_private_helper_calls(home):
    for name, body in (
        ("get_area_quote", {"p_room": home.room["id"], "p_template": "bedroom"}),
        ("buy_area", purchase_body(home)),
        (
            "set_item_placement",
            {
                "p_room": home.room["id"],
                "p_item": str(uuid4()),
                "p_area": None,
                "p_is_placed": False,
                "p_tile_x": None,
                "p_tile_y": None,
                "p_flipped": False,
            },
        ),
    ):
        denied = home.rpc(home.outsider, name, body)
        assert denied.status_code == 400
        assert denied.json()["message"] == "not a member"
        anonymous = home.stack.request("POST", f"/rest/v1/rpc/{name}", json=body)
        assert anonymous.status_code in (401, 403)
    for name, body in (
        ("area_price", {"p_base": 200, "p_ordinal": 1}),
        ("area_quote_internal", {"p_room": home.room["id"], "p_template": "bedroom"}),
    ):
        assert home.rpc(home.owner, name, body).status_code == 403


@pytest.mark.parametrize(
    "table,patch",
    [
        ("areas", {"template_key": "kitchen"}),
        ("areas", {"room_id": str(uuid4())}),
        ("areas", {"starter_slot": None}),
        ("house_types", {"max_total_rooms": 999}),
        ("house_type_rooms", {"max_count": 999}),
        ("area_templates", {"base_price": 1}),
        ("area_purchases", {"coins_paid": 1}),
        ("rooms", {"house_type_key": "forged"}),
        ("rooms", {"house_type_version": 99}),
    ],
)
def test_column_and_table_grants_prevent_forged_policy_ownership_or_receipts(
    expanded_home, table, patch
):
    home = expanded_home
    receipt = buy(home)
    before = state(home)
    filters = {
        "areas": f"id=eq.{receipt['area_id']}",
        "house_types": "key=eq.starter_cottage&version=eq.1",
        "house_type_rooms": "house_type_key=eq.starter_cottage&house_type_version=eq.1&template_key=eq.bedroom",
        "area_templates": "key=eq.bedroom",
        "area_purchases": f"id=eq.{receipt['id']}",
        "rooms": f"id=eq.{home.room['id']}",
    }
    response = home.stack.request(
        "PATCH", f"/rest/v1/{table}?{filters[table]}", actor=home.owner, json=patch
    )
    assert response.status_code == 403, response.text
    assert response.json()["code"] == "42501"
    assert state(home) == before


def test_members_can_rename_but_outsider_and_invalid_names_cannot(home, home_factory):
    area = read_areas(home)[0]
    other = home_factory()
    outsider = home.stack.request(
        "GET", f"/rest/v1/areas?room_id=eq.{home.room['id']}", actor=other.owner
    )
    assert outsider.status_code == 200 and outsider.json() == []
    denied = home.stack.request(
        "PATCH",
        f"/rest/v1/areas?id=eq.{area['id']}",
        actor=other.owner,
        json={"name": "Stolen"},
        headers={"Prefer": "return=representation"},
    )
    assert denied.status_code == 200 and denied.json() == []
    for label in (" ", "x" * 41):
        assert (
            home.stack.request(
                "PATCH",
                f"/rest/v1/areas?id=eq.{area['id']}",
                actor=home.owner,
                json={"name": label},
            ).status_code
            == 400
        )
    label = "🏠" * 40
    accepted = home.stack.request(
        "PATCH",
        f"/rest/v1/areas?id=eq.{area['id']}",
        actor=home.partner,
        json={"name": label},
    )
    assert accepted.status_code in (200, 204)
    assert next(a for a in read_areas(home) if a["id"] == area["id"])["name"] == label
    for table in ("areas", "area_purchases"):
        assert (
            home.stack.request(
                "POST",
                f"/rest/v1/{table}",
                actor=home.owner,
                json={"room_id": home.room["id"]},
            ).status_code
            == 403
        )


def test_legacy_write_gate_and_area_ownership_preserve_house_inventory(
    home, home_factory
):
    living = next(a for a in read_areas(home) if a["template_key"] == "living_room")
    bought = home.rpc(
        home.owner, "buy_item", {"p_room": home.room["id"], "p_item_key": "stool"}
    ).json()
    item = bought["id"]
    # The current client already uses this RPC. Pre-RPC direct PATCH is now
    # deliberately revoked, including while the rotation feature is disabled.
    legacy = home.rpc(
        home.owner,
        "set_item_placement",
        {
            "p_room": home.room["id"],
            "p_item": item,
            "p_area": living["id"],
            "p_is_placed": True,
            "p_tile_x": 2,
            "p_tile_y": 4,
            "p_flipped": False,
        },
    )
    assert legacy.status_code == 200
    row = legacy.json()
    assert row["area_id"] == living["id"]
    for patch in (
        {"tile_x": 3, "tile_y": 5},
        {"flipped": True},
        {"is_placed": False, "tile_x": None, "tile_y": None},
        {"is_placed": True, "tile_x": 2, "tile_y": 4},
    ):
        target = row | patch
        response = home.rpc(
            home.partner,
            "set_item_placement",
            {
                "p_room": home.room["id"],
                "p_item": item,
                "p_area": living["id"] if target["is_placed"] else None,
                "p_is_placed": target["is_placed"],
                "p_tile_x": target["tile_x"],
                "p_tile_y": target["tile_y"],
                "p_flipped": target["flipped"],
            },
        )
        assert response.status_code == 200, response.text
        row = response.json()
        assert row["id"] == item
        assert row["area_id"] == (living["id"] if row["is_placed"] else None)
        assert all(row[key] == value for key, value in patch.items())
    cleared = home.stack.request(
        "PATCH",
        f"/rest/v1/items?id=eq.{item}",
        actor=home.owner,
        json={"area_id": None},
    )
    assert cleared.status_code == 403
    enable_expansion(home)
    bedroom = next(a for a in read_areas(home) if a["template_key"] == "bedroom")
    direct = home.stack.request(
        "PATCH", f"/rest/v1/items?id=eq.{item}", actor=home.owner, json={"tile_x": 5}
    )
    assert direct.status_code == 403
    moved = place(home, item, bedroom["id"])
    assert moved.status_code == 200 and moved.json()["area_id"] == bedroom["id"]
    other = home_factory()
    foreign = read_areas(other)[0]["id"]
    invalid = place(home, item, foreign)
    assert (
        invalid.status_code == 400 and invalid.json()["message"] == "invalid_item_area"
    )
    assert place(home, item, str(uuid4())).status_code == 400
    stored = place(home, item, None)
    assert stored.status_code == 200 and stored.json()["area_id"] is None
    reused = place(home, item, living["id"])
    assert reused.status_code == 200 and reused.json()["id"] == item


def test_policy_and_receipt_integrity_and_whole_house_cleanup(expanded_home):
    home = expanded_home
    receipt = buy(home)
    for statement in (
        "update public.house_types set max_total_rooms=99 where key='starter_cottage' and version=1",
        "update public.house_type_rooms set max_count=99 where house_type_key='starter_cottage' and house_type_version=1",
    ):
        with pytest.raises(Exception, match="house_policy_in_use"):
            home.stack.sql(statement)
    with pytest.raises(Exception, match="area_delete_not_supported"):
        home.stack.sql("delete from public.areas where id=%s", (receipt["area_id"],))
    with pytest.raises(Exception, match="invalid_area_receipt"):
        home.stack.sql(
            "delete from public.area_purchases where id=%s", (receipt["id"],)
        )
    with pytest.raises(Exception, match="area_receipt_immutable"):
        home.stack.sql(
            "update public.area_purchases set coins_paid=1 where id=%s",
            (receipt["id"],),
        )
    home.stack.sql("delete from public.rooms where id=%s", (home.room["id"],))
    for table in ("areas", "area_purchases", "items", "room_members"):
        assert home.stack.sql(
            f"select count(*) from public.{table} where room_id=%s", (home.room["id"],)
        ) == [(0,)]


def test_failure_after_debit_rolls_back_wallet_room_and_receipt(expanded_home):
    home = expanded_home
    before = state(home)
    home.stack.sql(
        """create function public.fixture_receipt_failure() returns trigger language plpgsql as $$ begin raise exception 'injected_receipt_failure'; end $$"""
    )
    try:
        home.stack.sql(
            "create trigger fixture_receipt_failure before insert on public.area_purchases for each row execute function public.fixture_receipt_failure()"
        )
        assert_refused(home, purchase_body(home), "injected_receipt_failure")
        assert state(home) == before
    finally:
        home.stack.sql(
            "drop trigger if exists fixture_receipt_failure on public.area_purchases"
        )
        home.stack.sql("drop function public.fixture_receipt_failure()")


def test_two_partners_competing_for_last_total_slot_cannot_overexpand(expanded_home):
    home = expanded_home
    buy(home)
    before = state(home)
    bodies = [purchase_body(home), purchase_body(home, template="bathroom")]
    responses = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", bodies[0]),
            lambda: home.rpc(home.partner, "buy_area", bodies[1]),
        ],
    )
    assert sorted(r.status_code for r in responses) == [200, 400]
    successful = next(r.json() for r in responses if r.status_code == 200)
    assert (
        next(r.json()["message"] for r in responses if r.status_code == 400)
        == "house_full"
    )
    assert state(home) == (before[0] - successful["coins_paid"], 6, 2)


def test_simultaneous_same_request_charges_once_and_same_template_requotes(
    expanded_home,
):
    home = expanded_home
    body = purchase_body(home)
    responses = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", body),
            lambda: home.rpc(home.owner, "buy_area", body),
        ],
    )
    assert [r.status_code for r in responses] == [200, 200]
    assert responses[0].json() == responses[1].json()
    assert state(home) == (4800, 5, 1)


def test_two_stale_same_template_quotes_cannot_buy_at_old_price(expanded_home):
    home = expanded_home
    body = purchase_body(home)
    other = body | {"p_request_id": str(uuid4())}
    responses = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", body),
            lambda: home.rpc(home.partner, "buy_area", other),
        ],
    )
    assert sorted(r.status_code for r in responses) == [200, 400]
    assert (
        next(r.json()["message"] for r in responses if r.status_code == 400)
        == "area_quote_changed"
    )
    assert state(home) == (4800, 5, 1)


@pytest.mark.parametrize("other,cost", [("buy_item", 15), ("buy_egg", 50)])
def test_room_purchase_serializes_with_existing_shared_spending(home, other, cost):
    enable_expansion(home, coins=200 + cost - 1)
    body = purchase_body(home)
    other_body = {"p_room": home.room["id"]}
    if other == "buy_item":
        other_body["p_item_key"] = "stool"
    responses = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", body),
            lambda: home.rpc(home.partner, other, other_body),
        ],
    )
    assert sorted(r.status_code for r in responses) == [200, 400]
    charged = 200 if responses[0].status_code == 200 else cost
    assert home.current_room()["coins"] == 200 + cost - 1 - charged


def test_last_template_slot_is_checked_under_the_house_lock(
    expanded_home, policy_factory
):
    home = expanded_home
    policy_factory(home, cap=6, bedrooms=2)
    body = purchase_body(home)
    other = body | {"p_request_id": str(uuid4())}
    responses = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", body),
            lambda: home.rpc(home.partner, "buy_area", other),
        ],
    )
    assert sorted(r.status_code for r in responses) == [200, 400]
    assert (
        next(r.json()["message"] for r in responses if r.status_code == 400)
        == "area_template_limit"
    )
    assert state(home) == (4800, 5, 1)


def test_room_spend_and_photo_reward_do_not_lose_coins_or_deadlock(home):
    enable_expansion(home, coins=190)
    body = purchase_body(home)
    bought, posted = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", body),
            lambda: home.post(home.partner),
        ],
    )
    assert posted.status_code == 201, posted.text
    assert bought.status_code in (200, 400), bought.text
    assert home.current_room()["coins"] == (0 if bought.status_code == 200 else 200)


def test_receipts_are_house_private_and_readable_by_both_partners(
    expanded_home, home_factory
):
    home = expanded_home
    receipt = buy(home)
    other = home_factory()
    enable_expansion(other)
    buy(other)
    for actor in (home.owner, home.partner, other.owner):
        response = home.stack.request(
            "GET", f"/rest/v1/area_purchases?room_id=eq.{home.room['id']}", actor=actor
        )
        assert response.status_code == 200
        assert [r["id"] for r in response.json()] == (
            [] if actor is other.owner else [receipt["id"]]
        )
    assert home.stack.request("GET", "/rest/v1/area_purchases").status_code in (
        401,
        403,
    )
    assert (
        home.stack.request(
            "DELETE", f"/rest/v1/area_purchases?id=eq.{receipt['id']}", actor=home.owner
        ).status_code
        == 403
    )


def test_stored_items_cannot_acquire_an_area_through_direct_patch(home, home_factory):
    item = home.rpc(
        home.owner, "buy_item", {"p_room": home.room["id"], "p_item_key": "stool"}
    ).json()
    other = home_factory()
    for area in (read_areas(home)[0]["id"], read_areas(other)[0]["id"], str(uuid4())):
        response = home.stack.request(
            "PATCH",
            f"/rest/v1/items?id=eq.{item['id']}",
            actor=home.owner,
            json={"area_id": area},
        )
        assert response.status_code == 403
    current = home.stack.request(
        "GET", f"/rest/v1/items?id=eq.{item['id']}", actor=home.owner
    ).json()[0]
    assert current == item


@pytest.mark.parametrize("living,bedrooms,cap", [(0, 1, 6), (1, 3, 2)])
def test_invalid_starter_policy_is_rejected_atomically(home, living, bedrooms, cap):
    key = "invalid_" + uuid4().hex
    before = home.current_room()
    with (
        pytest.raises(RaiseException, match="invalid_house_starter_policy"),
        home.stack.connect(autocommit=False) as connection,
    ):
        connection.execute(
            "insert into public.house_types(key,version,name,max_total_rooms) values (%s,1,'Invalid fixture',%s)",
            (key, cap),
        )
        for template, count in (("living_room", living), ("bedroom", bedrooms)):
            connection.execute(
                "insert into public.house_type_rooms values (%s,1,%s,%s,%s)",
                (key, template, count, count),
            )
        connection.execute(
            "update public.rooms set house_type_key=%s where id=%s",
            (key, home.room["id"]),
        )
    assert home.current_room() == before
    assert (
        home.stack.sql("select key from public.house_types where key=%s", (key,)) == []
    )


def test_no_paid_area_can_commit_without_a_receipt(expanded_home):
    home = expanded_home
    before = state(home)
    with pytest.raises(RaiseException, match="invalid_area_receipt"):
        home.stack.sql(
            "insert into public.areas(room_id,template_key,name) values (%s,'bedroom','Unpaid')",
            (home.room["id"],),
        )
    assert state(home) == before


def test_internal_functions_have_restricted_execution_and_trusted_search_path(stack):
    names = [
        "house_policy_guard",
        "house_type_validate",
        "area_identity_and_capacity",
        "provision_house_areas",
        "item_client_contract_guard",
        "normalize_item_area",
        "assert_house_area_integrity",
        "check_house_area_integrity",
        "area_receipt_immutable",
        "area_template_pricing_version",
        "area_price",
        "area_quote_internal",
    ]
    rows = stack.sql(
        """select p.proname,p.proconfig,
        has_function_privilege('authenticated',p.oid,'execute'),
        has_function_privilege('anon',p.oid,'execute')
        from pg_proc p join pg_namespace n on n.oid=p.pronamespace
        where n.nspname='public' and p.proname=any(%s)""",
        (names,),
    )
    assert {row[0] for row in rows} == set(names)
    for _, config, member, anonymous in rows:
        assert config == ["search_path=pg_catalog"]
        assert not member and not anonymous


def test_published_policy_stays_frozen_after_its_last_house_is_removed(
    home, policy_factory
):
    key = policy_factory(home)
    home.stack.sql("delete from public.rooms where id=%s", (home.room["id"],))
    assert home.stack.sql(
        "select count(*) from public.rooms where house_type_key=%s", (key,)
    ) == [(0,)]
    with pytest.raises(RaiseException, match="house_policy_in_use"):
        home.stack.sql(
            "update public.house_types set max_total_rooms=99 where key=%s", (key,)
        )


@pytest.mark.parametrize("template", ["study", None])
def test_missing_template_rule_is_not_unlimited(expanded_home, template):
    assert_refused(
        expanded_home,
        purchase_body(expanded_home, template=template),
        "area_template_unavailable",
    )
