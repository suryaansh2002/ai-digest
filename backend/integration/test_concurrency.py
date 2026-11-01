"""Force overlapping real requests with database locks, rather than timed sleeps."""

import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, timedelta

import pytest

from .defects import KnownRegression

pytestmark = pytest.mark.integration


def overlap(stack, lock_sql, params, actions):
    with ThreadPoolExecutor(max_workers=2) as executor:
        with stack.connect(autocommit=False) as locker:
            locker.execute(lock_sql, params)
            futures = [executor.submit(action) for action in actions]
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    waiting = stack.sql(
                        "select count(*) from pg_stat_activity where datname=current_database() and wait_event_type='Lock'"
                    )[0][0]
                    if waiting == 2:
                        break
                    time.sleep(
                        0.025
                    )  # Poll a database condition with a bounded deadline.
                else:
                    pytest.fail(
                        "Both independent requests must reach the held database lock"
                    )
            finally:
                locker.rollback()
        return [future.result(timeout=25) for future in futures]


def room_lock(home, actions):
    return overlap(
        home.stack,
        "select id from public.rooms where id=%s for update",
        (home.room["id"],),
        actions,
    )


@contextmanager
def posts_before_rewards(stack):
    # Trigger names run alphabetically: after RI_ConstraintTrigger (FK key-share),
    # before quest_post_after_ins (room FOR UPDATE). Both requests must hold the
    # FK lock before either can upgrade it; a room lock alone has a queue race.
    with stack.connect() as connection:
        connection.execute("""
            create function public.pocket_test_post_gate() returns trigger
            language plpgsql as $$
            begin
              perform pg_advisory_xact_lock_shared(7353162);
              return new;
            end $$
        """)
        try:
            connection.execute("""
                create trigger pocket_test_post_gate after insert on public.quest_posts
                for each row execute function public.pocket_test_post_gate()
            """)
            yield
        finally:
            connection.execute(
                "drop trigger if exists pocket_test_post_gate on public.quest_posts"
            )
            connection.execute("drop function public.pocket_test_post_gate()")


def test_only_one_joiner_claims_the_last_room_slot(home_factory):
    home = home_factory(paired=False)
    results = room_lock(
        home,
        [
            lambda: home.rpc(
                home.partner, "join_room", {"p_code": home.room["invite_code"]}
            ),
            lambda: home.rpc(
                home.outsider, "join_room", {"p_code": home.room["invite_code"]}
            ),
        ],
    )
    assert sorted(response.status_code for response in results) == [200, 400]
    assert (
        next(response for response in results if response.status_code == 400).json()[
            "message"
        ]
        == "room is full"
    )
    assert home.stack.sql(
        "select count(*) from public.room_members where room_id=%s", (home.room["id"],)
    ) == [(2,)]


def test_two_purchases_cannot_overdraw_the_shared_wallet(home):
    home.stack.sql("update public.rooms set coins=15 where id=%s", (home.room["id"],))
    results = room_lock(
        home,
        [
            lambda: home.rpc(
                home.owner,
                "buy_item",
                {"p_room": home.room["id"], "p_item_key": "stool"},
            ),
            lambda: home.rpc(
                home.partner,
                "buy_item",
                {"p_room": home.room["id"], "p_item_key": "stool"},
            ),
        ],
    )
    assert sorted(response.status_code for response in results) == [200, 400]
    assert (
        next(response for response in results if response.status_code == 400).json()[
            "message"
        ]
        == "not enough coins"
    )
    assert home.current_room()["coins"] == 0
    assert home.stack.sql(
        "select count(*) from public.items where room_id=%s and item_key='stool'",
        (home.room["id"],),
    ) == [(1,)]


def test_simultaneous_extra_photos_cannot_exceed_the_daily_cap(home):
    for _ in range(4):
        assert home.post(home.owner).status_code == 201
    results = overlap(
        home.stack,
        "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (home.owner.id + home.today(),),
        [lambda: home.post(home.owner), lambda: home.post(home.owner)],
    )
    assert sorted(response.status_code for response in results) == [201, 400]
    assert (
        next(response for response in results if response.status_code == 400).json()[
            "message"
        ]
        == "daily photo limit reached"
    )
    assert home.stack.sql(
        "select count(*) from public.quest_posts where room_id=%s", (home.room["id"],)
    ) == [(5,)]
    assert home.current_room()["coins"] == 210


@pytest.mark.parametrize("weekly", [False, True])
def test_simultaneous_partner_posts_award_the_shared_bonus_exactly_once(home, weekly):
    if weekly:
        yesterday = date.fromisoformat(home.today()) - timedelta(days=1)
        home.stack.sql(
            "update public.rooms set streak_count=6, best_streak=6, last_streak_date=%s where id=%s",
            (yesterday, home.room["id"]),
        )
    with posts_before_rewards(home.stack):
        results = overlap(
            home.stack,
            "select pg_advisory_xact_lock(7353162)",
            (),
            [lambda: home.post(home.owner), lambda: home.post(home.partner)],
        )
    if any(
        response.status_code == 500 and response.json().get("code") == "40P01"
        for response in results
    ):
        raise KnownRegression(
            "REG-007: PostgreSQL deadlock rolls back one partner's post"
        )
    assert [response.status_code for response in results] == [201, 201], [
        {"status": response.status_code, "body": response.json()}
        for response in results
    ]
    room = home.current_room()
    assert room["coins"] == (290 if weekly else 240)
    assert room["streak_count"] == (7 if weekly else 1)
    assert room["best_streak"] == room["streak_count"]


def test_an_egg_can_hatch_only_once_under_concurrent_requests(home):
    egg = home.ready_egg()
    results = overlap(
        home.stack,
        "select id from public.eggs where id=%s for update",
        (egg["id"],),
        [
            lambda: home.rpc(home.owner, "hatch_egg", {"p_egg": egg["id"]}),
            lambda: home.rpc(home.partner, "hatch_egg", {"p_egg": egg["id"]}),
        ],
    )
    assert sorted(response.status_code for response in results) == [200, 400]
    assert (
        next(response for response in results if response.status_code == 400).json()[
            "message"
        ]
        == "already hatched"
    )
    assert home.stack.sql(
        "select count(*) from public.pets where room_id=%s", (home.room["id"],)
    ) == [(1,)]
    assert home.stack.sql(
        "select hatched from public.eggs where id=%s", (egg["id"],)
    ) == [(True,)]


def test_one_food_item_cannot_feed_two_pets_concurrently(home):
    pets = [home.hatch(), home.hatch()]
    home.stack.sql(
        "update public.pets set fullness=20, last_fed_at=now() where room_id=%s",
        (home.room["id"],),
    )
    food = home.rpc(
        home.owner,
        "buy_item",
        {"p_room": home.room["id"], "p_item_key": "food_berries"},
    )
    assert food.status_code == 200
    food_id = food.json()["id"]
    results = overlap(
        home.stack,
        "select id from public.items where id=%s for update",
        (food_id,),
        [
            lambda: home.rpc(
                home.owner, "feed_pet", {"p_pet": pets[0]["id"], "p_item": food_id}
            ),
            lambda: home.rpc(
                home.partner, "feed_pet", {"p_pet": pets[1]["id"], "p_item": food_id}
            ),
        ],
    )
    assert sorted(response.status_code for response in results) == [200, 400]
    assert (
        next(response for response in results if response.status_code == 400).json()[
            "message"
        ]
        == "food item not available"
    )
    assert home.stack.sql("select id from public.items where id=%s", (food_id,)) == []
    assert home.stack.sql(
        "select fullness from public.pets where room_id=%s order by fullness",
        (home.room["id"],),
    ) == [(20,), (45,)]
