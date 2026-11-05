"""Petting and playing with a pet through the real API: recorded, rate limited, members only, free."""

import pytest

pytestmark = pytest.mark.integration


def pet_row(home, pet_id, actor=None):
    response = home.stack.request(
        "GET",
        f"/rest/v1/pets?id=eq.{pet_id}&select=*",
        actor=actor or home.owner,
    )
    assert response.status_code == 200, response.text
    return response.json()[0]


def interact(home, actor, pet_id):
    return home.rpc(actor, "pet_interact", {"p_pet": pet_id})


def test_a_pat_is_recorded_without_touching_hunger_or_coins(home):
    pet = home.hatch()
    before = home.current_room()["coins"]
    assert pet_row(home, pet["id"])["last_petted_at"] is None

    response = interact(home, home.owner, pet["id"])
    assert response.status_code == 200, response.text
    assert response.json()["last_petted_at"] is not None
    row = pet_row(home, pet["id"], home.partner)  # the partner sees it too
    assert row["last_petted_at"] is not None
    assert row["fullness"] == pet["fullness"]
    assert home.current_room()["coins"] == before


def test_taps_inside_ten_seconds_do_not_rewrite_and_a_later_one_does(home):
    pet = home.hatch()
    first = interact(home, home.owner, pet["id"]).json()["last_petted_at"]
    again = interact(home, home.partner, pet["id"]).json()["last_petted_at"]
    assert again == first

    home.stack.sql(
        "update public.pets set last_petted_at = now() - interval '1 minute' where id=%s",
        (pet["id"],),
    )
    later = interact(home, home.partner, pet["id"]).json()["last_petted_at"]
    assert later > first


def test_only_members_can_pet_and_a_missing_pet_is_refused(home):
    pet = home.hatch()
    refused = interact(home, home.outsider, pet["id"])
    assert refused.status_code == 400 and refused.json()["message"] == "not a member"
    missing = interact(home, home.owner, "00000000-0000-4000-8000-0000000000aa")
    assert missing.status_code == 400 and missing.json()["message"] == "pet not found"
    assert pet_row(home, pet["id"])["last_petted_at"] is None


def test_clients_cannot_write_the_column_directly(home):
    pet = home.hatch()
    response = home.stack.request(
        "PATCH",
        f"/rest/v1/pets?id=eq.{pet['id']}",
        actor=home.owner,
        json={"last_petted_at": "2099-01-01T00:00:00Z"},
    )
    assert response.status_code in (400, 401, 403), response.text
    assert pet_row(home, pet["id"])["last_petted_at"] is None
