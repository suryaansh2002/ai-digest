"""Real Auth/PostgREST permissions, sticky rollout and overlapping pose saves."""

import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest

from .area_helpers import read_areas
from .concurrency import room_lock
from .rotation_helpers import activate, placement_body, read_item, save, saved

pytestmark = pytest.mark.integration


@pytest.fixture
def rotation_item(home):
    # Private synthetic capability, not an assertion that a shipping sprite exists.
    key = "rotation_probe_" + uuid4().hex
    home.stack.sql(
        "insert into public.catalog(key,kind,name,price,purchasable,allowed_rotations) values(%s,'furniture','Rotation probe',20,true,'{0,90,180}')",
        (key,),
    )
    item = saved(
        home.rpc(home.owner, "buy_item", {"p_room": home.room["id"], "p_item_key": key})
    )
    try:
        yield item
    finally:
        home.stack.sql("delete from public.items where item_key=%s", (key,))
        home.stack.sql("delete from public.catalog where key=%s", (key,))


def living(home):
    return next(
        area["id"] for area in read_areas(home) if area["template_key"] == "living_room"
    )


def test_new_homes_and_purchases_stay_zero_and_legacy_rpc_still_works(
    home, rotation_item
):
    room = home.current_room()
    assert room["furniture_contract_version"] == 1
    assert room["furniture_rotation_enabled"] is False
    assert rotation_item["rotation"] == rotation_item["placement_version"] == 0
    assert home.stack.sql(
        "select count(*) from public.items where room_id=%s and (rotation<>0 or placement_version<>0)",
        (room["id"],),
    ) == [(0,)]
    body = placement_body(
        rotation_item, p_area=living(home), p_is_placed=True, p_tile_x=2, p_tile_y=4
    )
    del body["p_rotation"], body["p_expected_version"]
    first = saved(home.rpc(home.owner, "set_item_placement", body))
    assert first["rotation"] == 0 and first["placement_version"] == 1
    assert saved(home.rpc(home.partner, "set_item_placement", body)) == first
    assert saved(save(home, first)) == first
    assert saved(save(home, first, p_flipped=True))["placement_version"] == 2


def test_complete_pose_partner_read_store_and_replacement_preserve_identity_and_wallet(
    home, rotation_item
):
    activate(home)
    before = home.current_room()["coins"]
    area = living(home)
    placed = saved(
        save(
            home,
            rotation_item,
            p_area=area,
            p_is_placed=True,
            p_tile_x=3,
            p_tile_y=5,
            p_rotation=90,
            p_flipped=True,
        )
    )
    assert placed["placement_version"] == 1 and placed["rotation"] == 90
    assert read_item(home, placed["id"], actor=home.partner) == placed
    stored = saved(
        save(
            home,
            placed,
            actor=home.partner,
            p_area=None,
            p_is_placed=False,
            p_tile_x=None,
            p_tile_y=None,
        )
    )
    assert (
        stored["rotation"] == 90
        and stored["flipped"] is True
        and stored["placement_version"] == 2
    )
    assert stored["area_id"] is stored["tile_x"] is stored["tile_y"] is None
    replaced = saved(
        save(
            home,
            stored,
            p_area=area,
            p_is_placed=True,
            p_tile_x=4,
            p_tile_y=6,
            p_rotation=180,
        )
    )
    assert replaced["id"] == rotation_item["id"] and replaced["placement_version"] == 3
    assert home.current_room()["coins"] == before
    assert home.stack.sql(
        "select count(*) from public.items where room_id=%s", (home.room["id"],)
    ) == [(5,)]


def test_activation_pause_and_required_contract_are_independent(home, rotation_item):
    refused = save(home, rotation_item, p_rotation=90)
    assert (
        refused.status_code == 400
        and refused.json()["message"] == "furniture_rotation_not_enabled"
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        home.stack.sql(
            "update public.rooms set furniture_rotation_enabled=true where id=%s",
            (home.room["id"],),
        )
    activate(home)
    turned = saved(save(home, rotation_item, p_rotation=90))
    home.stack.sql(
        "update public.rooms set furniture_rotation_enabled=false where id=%s",
        (home.room["id"],),
    )
    with pytest.raises(
        psycopg.errors.RaiseException, match="furniture_contract_downgrade"
    ):
        home.stack.sql(
            "update public.rooms set furniture_contract_version=1 where id=%s",
            (home.room["id"],),
        )
    assert saved(save(home, turned, p_flipped=True))["rotation"] == 90
    current = read_item(home, turned["id"])
    rejected = save(home, current, p_rotation=0)
    assert (
        rejected.status_code == 400
        and rejected.json()["message"] == "furniture_rotation_not_enabled"
    )
    legacy = placement_body(current)
    del legacy["p_rotation"], legacy["p_expected_version"]
    blocked = home.rpc(home.owner, "set_item_placement", legacy)
    assert (
        blocked.status_code == 400
        and blocked.json()["message"] == "furniture_client_update_required"
    )
    assert read_item(home, current["id"]) == current


@pytest.mark.parametrize(
    "changes,message",
    [
        ({"p_rotation": 45}, "unsupported_item_rotation"),
        ({"p_rotation": 270}, "unsupported_item_rotation"),
        ({"p_rotation": None}, "unsupported_item_rotation"),
        ({"p_expected_version": -1}, "invalid_placement_version"),
        ({"p_expected_version": None}, "invalid_placement_version"),
        ({"p_is_placed": None}, "invalid_item_placement"),
        ({"p_flipped": None}, "invalid_item_placement"),
        ({"p_is_placed": True}, "invalid_item_placement"),
        ({"p_tile_x": 3}, "invalid_item_placement"),
        ({"p_area": str(uuid4())}, "invalid_item_placement"),
    ],
)
def test_invalid_full_poses_are_atomic(home, rotation_item, changes, message):
    activate(home)
    response = save(home, rotation_item, **changes)
    assert response.status_code == 400 and response.json()["message"] == message
    assert read_item(home, rotation_item["id"]) == rotation_item


def test_stale_and_future_versions_never_replay_an_absolute_turn(home, rotation_item):
    activate(home)
    current = saved(save(home, rotation_item, p_rotation=90))
    for version in (0, 2):
        refused = save(home, current, p_expected_version=version)
        assert (
            refused.status_code == 400
            and refused.json()["message"] == "item_placement_conflict"
        )
    assert saved(save(home, current)) == current
    assert read_item(home, current["id"]) == current


@pytest.mark.parametrize(
    "patch",
    [
        {"tile_x": 4},
        {"tile_y": 4},
        {"flipped": True},
        {"area_id": None},
        {"is_placed": True},
        {"rotation": 90},
        {"placement_version": 100},
    ],
)
def test_members_cannot_bypass_pose_rpc_even_before_activation(
    home, rotation_item, patch
):
    response = home.stack.request(
        "PATCH",
        f"/rest/v1/items?id=eq.{rotation_item['id']}",
        actor=home.owner,
        json=patch,
    )
    assert response.status_code == 403, response.text
    assert read_item(home, rotation_item["id"]) == rotation_item


def test_member_cannot_edit_rollout_or_catalogue_policy(home, rotation_item):
    for table, query, patch in [
        ("rooms", f"id=eq.{home.room['id']}", {"furniture_rotation_enabled": True}),
        ("rooms", f"id=eq.{home.room['id']}", {"furniture_contract_version": 2}),
        (
            "catalog",
            f"key=eq.{rotation_item['item_key']}",
            {"allowed_rotations": [0, 90, 180, 270]},
        ),
    ]:
        response = home.stack.request(
            "PATCH", f"/rest/v1/{table}?{query}", actor=home.owner, json=patch
        )
        assert response.status_code == 403, response.text


def test_outsider_anonymous_cross_house_and_foreign_area_cannot_mutate(
    home, rotation_item, home_factory
):
    activate(home)
    response = save(home, rotation_item, actor=home.outsider)
    assert response.status_code == 400 and response.json()["message"] == "not a member"
    anonymous = home.stack.request(
        "POST", "/rest/v1/rpc/set_item_placement_v2", json=placement_body(rotation_item)
    )
    assert anonymous.status_code in (401, 403)
    hidden = home.stack.request(
        "GET", f"/rest/v1/items?id=eq.{rotation_item['id']}", actor=home.outsider
    )
    assert hidden.status_code == 200 and hidden.json() == []
    other = home_factory()
    foreign_item = saved(
        other.rpc(
            other.owner, "buy_item", {"p_room": other.room["id"], "p_item_key": "stool"}
        )
    )
    refused = save(home, rotation_item, p_item=foreign_item["id"])
    assert refused.status_code == 400 and refused.json()["message"] == "item_not_found"
    invalid = save(
        home,
        rotation_item,
        p_is_placed=True,
        p_area=living(other),
        p_tile_x=2,
        p_tile_y=4,
    )
    assert (
        invalid.status_code == 400 and invalid.json()["message"] == "invalid_item_area"
    )
    assert read_item(home, rotation_item["id"]) == rotation_item


@pytest.mark.parametrize(
    "other_change",
    [
        {"p_tile_x": 5},
        {"p_flipped": True},
        {"p_is_placed": False, "p_area": None, "p_tile_x": None, "p_tile_y": None},
    ],
)
def test_two_overlapping_partner_writes_have_one_winner(
    home, rotation_item, other_change
):
    activate(home)
    initial = saved(
        save(
            home,
            rotation_item,
            p_area=living(home),
            p_is_placed=True,
            p_tile_x=2,
            p_tile_y=4,
        )
    )
    responses = room_lock(
        home,
        [
            lambda: save(home, initial, p_rotation=90),
            lambda: save(home, initial, actor=home.partner, **other_change),
        ],
    )
    assert sorted(response.status_code for response in responses) == [200, 400]
    winner = next(
        response.json() for response in responses if response.status_code == 200
    )
    loser = next(
        response.json() for response in responses if response.status_code == 400
    )
    assert loser["message"] == "item_placement_conflict"
    assert winner["placement_version"] == 2
    assert read_item(home, initial["id"]) == winner


def test_in_use_facing_cannot_be_removed_even_when_item_is_stored(home, rotation_item):
    activate(home)
    current = saved(save(home, rotation_item, p_rotation=90))
    with pytest.raises(
        psycopg.errors.RaiseException, match="furniture_rotation_in_use"
    ):
        home.stack.sql(
            "update public.catalog set allowed_rotations='{0}' where key=%s",
            (current["item_key"],),
        )
    assert read_item(home, current["id"]) == current


def test_catalogue_removal_waits_for_committing_rotation_then_rechecks(
    home, rotation_item
):
    activate(home)
    marker = "rotation-policy-" + uuid4().hex

    def remove():
        with home.stack.connect() as connection:
            connection.execute(
                "select set_config('application_name',%s,false)", (marker,)
            )
            with pytest.raises(
                psycopg.errors.RaiseException, match="furniture_rotation_in_use"
            ):
                connection.execute(
                    "update public.catalog set allowed_rotations='{0}' where key=%s",
                    (rotation_item["item_key"],),
                )

    with ThreadPoolExecutor(max_workers=1) as pool:
        with home.stack.connect(autocommit=False) as transaction:
            transaction.execute("set local role authenticated")
            transaction.execute(
                "select set_config('request.jwt.claim.sub',%s,true)", (home.owner.id,)
            )
            transaction.execute(
                "select to_jsonb(public.set_item_placement_v2(%s::uuid,%s::uuid,null,false,null,null,false,90::smallint,0))",
                (home.room["id"], rotation_item["id"]),
            )
            future = pool.submit(remove)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if (
                    home.stack.sql(
                        "select count(*) from pg_stat_activity where application_name=%s and wait_event_type='Lock'",
                        (marker,),
                    )[0][0]
                    == 1
                ):
                    break
                time.sleep(0.025)
            else:
                pytest.fail("Catalogue removal did not wait for the held facing lock")
            transaction.commit()
        future.result(timeout=15)
    assert read_item(home, rotation_item["id"])["rotation"] == 90
