"""Cosy-time coins through the real API: paid, spaced, capped per person per day, members only (issue #23)."""

import pytest

from .concurrency import room_lock

pytestmark = pytest.mark.integration


def claim(home, actor):
    response = home.rpc(actor, "claim_cosy_time", {"p_room": home.room["id"]})
    assert response.status_code == 200, response.text
    return response.json()


def space_out(home, actor_id):
    """Make this person's previous claim old enough that the spacing rule no longer applies."""
    home.stack.sql(
        "update public.cosy_claims set last_claimed_at = now() - interval '1 minute' where user_id=%s",
        (actor_id,),
    )


def test_a_claim_pays_two_into_the_shared_wallet_and_both_phones_see_it(home):
    before = home.current_room()["coins"]
    result = claim(home, home.owner)
    assert result["reason"] == "paid" and result["paid"] == 2
    assert result["coins"] == before + 2 and result["remaining"] == 2
    assert home.current_room()["coins"] == before + 2
    # The partner reads the same wallet.
    other = home.stack.request(
        "GET", f"/rest/v1/rooms?id=eq.{home.room['id']}", actor=home.partner
    ).json()[0]
    assert other["coins"] == before + 2


def test_rapid_repeats_pay_nothing_and_the_cap_holds_after_spacing(home):
    before = home.current_room()["coins"]
    assert claim(home, home.owner)["reason"] == "paid"
    for _ in range(5):
        assert claim(home, home.owner)["reason"] == "too_soon"
    for expected in ("paid", "paid", "daily_cap", "daily_cap"):
        space_out(home, home.owner.id)
        assert claim(home, home.owner)["reason"] == expected
    assert home.current_room()["coins"] == before + 6


def test_each_person_has_their_own_allowance_on_one_wallet(home):
    before = home.current_room()["coins"]
    assert claim(home, home.owner)["reason"] == "paid"
    assert claim(home, home.partner)["reason"] == "paid"
    assert home.current_room()["coins"] == before + 4


def test_two_claims_at_the_same_moment_pay_once(home):
    before = home.current_room()["coins"]
    first, second = room_lock(
        home,
        [
            lambda: claim(home, home.owner),
            lambda: claim(home, home.owner),
        ],
    )
    assert sorted([first["reason"], second["reason"]]) == ["paid", "too_soon"]
    assert home.current_room()["coins"] == before + 2


def test_a_new_local_day_starts_a_new_allowance(home):
    for _ in range(3):
        assert claim(home, home.owner)["reason"] in ("paid", "too_soon")
        space_out(home, home.owner.id)
    home.stack.sql(
        "update public.cosy_claims set day = day - 1 where user_id=%s",
        (home.owner.id,),
    )
    assert claim(home, home.owner)["reason"] == "paid"


def test_strangers_are_refused_and_nobody_can_touch_the_claims_directly(home):
    refused = home.rpc(home.outsider, "claim_cosy_time", {"p_room": home.room["id"]})
    assert refused.status_code == 400 and refused.json()["message"] == "not a member"
    claim(home, home.owner)
    for actor in (home.owner, home.partner):
        read = home.stack.request("GET", "/rest/v1/cosy_claims?select=*", actor=actor)
        assert read.status_code in (401, 403, 404), read.text
        write = home.stack.request(
            "PATCH",
            "/rest/v1/cosy_claims?claims=gte.0",
            actor=actor,
            json={"claims": 0},
        )
        assert write.status_code in (401, 403, 404), write.text
