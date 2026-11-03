"""Renaming the house through the real API."""

import pytest

pytestmark = pytest.mark.integration

REPRESENT = {"Prefer": "return=representation"}


def rename(home, actor, name):
    return home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{home.room['id']}",
        actor=actor,
        json={"name": name},
        headers=REPRESENT,
    )


def test_either_partner_can_rename_and_the_name_is_trimmed(home):
    first = rename(home, home.owner, "   Sweet Home   ")
    assert first.status_code == 200 and first.json()[0]["name"] == "Sweet Home"
    second = rename(home, home.partner, "Our Place")
    assert second.status_code == 200
    assert home.current_room()["name"] == "Our Place"


@pytest.mark.parametrize("name", ["", "     ", "x" * 41, "bad\nname"])
def test_blank_oversized_or_control_character_names_are_refused(home, name):
    before = home.current_room()["name"]
    response = rename(home, home.owner, name)
    assert response.status_code == 400, response.text
    assert response.json()["code"] == "23514"  # check_violation
    assert home.current_room()["name"] == before


def test_someone_outside_the_house_cannot_rename_it(home):
    before = home.current_room()["name"]
    response = rename(home, home.outsider, "Hijacked")
    assert response.status_code == 200 and response.json() == []  # matched no row
    assert home.current_room()["name"] == before


def test_the_name_is_the_only_thing_a_rename_can_change(home):
    response = home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{home.room['id']}",
        actor=home.owner,
        json={"name": "Fine", "coins": 99999},
        headers=REPRESENT,
    )
    assert response.status_code in (401, 403), response.text  # coins stay server-owned
    assert home.current_room()["coins"] != 99999
