from datetime import date, timedelta

import pytest

pytestmark = pytest.mark.integration


def test_only_first_posts_earn_coins_and_complete_one_shared_streak(home):
    assert home.post(home.owner).status_code == 201
    assert home.current_room()["coins"] == 210
    assert home.current_room()["streak_count"] == 0
    assert home.post(home.partner).status_code == 201
    for _ in range(4):
        assert home.post(home.owner).status_code == 201
        assert home.post(home.partner).status_code == 201
    room = home.current_room()
    assert (room["coins"], room["streak_count"], room["best_streak"]) == (240, 1, 1)
    assert room["last_streak_date"] == home.today()
    rejected = home.post(home.owner)
    assert rejected.status_code == 400
    assert rejected.json()["message"] == "daily photo limit reached"
    assert home.current_room() == room
    assert home.stack.sql(
        "select count(*) from public.quest_posts where room_id=%s", (home.room["id"],)
    ) == [(10,)]


@pytest.mark.parametrize("offset", [-1, 1])
def test_backdated_and_future_posts_are_rejected_without_rewards(home, offset):
    invalid = date.fromisoformat(home.today()) + timedelta(days=offset)
    response = home.post(home.owner, day=str(invalid))
    assert response.status_code == 400
    assert response.json()["message"] == "quest_date must be today in the room timezone"
    assert home.current_room()["coins"] == 200
    assert home.stack.sql(
        "select count(*) from public.quest_posts where room_id=%s", (home.room["id"],)
    ) == [(0,)]


@pytest.mark.parametrize("timezone", ["Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_daily_boundary_uses_room_timezone_rather_than_client_or_utc(home, timezone):
    home.stack.sql(
        "update public.rooms set timezone=%s where id=%s", (timezone, home.room["id"])
    )
    assert home.post(home.owner).status_code == 201
    assert home.current_room()["coins"] == 210
    posted_date = home.stack.sql(
        "select quest_date from public.quest_posts where room_id=%s", (home.room["id"],)
    )[0][0]
    assert str(posted_date) == home.today()


@pytest.mark.parametrize(
    "gap,expected_streak,expected_coins", [(1, 7, 290), (2, 1, 240)]
)
def test_weekly_bonus_or_missed_day_reset_preserves_best_streak(
    home, gap, expected_streak, expected_coins
):
    previous = date.fromisoformat(home.today()) - timedelta(days=gap)
    home.stack.sql(
        "update public.rooms set streak_count=6, best_streak=9, last_streak_date=%s where id=%s",
        (previous, home.room["id"]),
    )
    assert home.post(home.owner).status_code == 201
    assert home.post(home.partner).status_code == 201
    room = home.current_room()
    assert (room["coins"], room["streak_count"], room["best_streak"]) == (
        expected_coins,
        expected_streak,
        9,
    )


def test_cannot_post_for_partner_or_unrelated_room(home):
    response = home.stack.request(
        "POST",
        "/rest/v1/quest_posts",
        actor=home.owner,
        json={
            "room_id": home.room["id"],
            "user_id": home.partner.id,
            "quest_date": home.today(),
            "photo_path": "forged.jpg",
        },
    )
    assert response.status_code == 403
    assert home.post(home.outsider).status_code == 403
    assert home.current_room()["coins"] == 200
