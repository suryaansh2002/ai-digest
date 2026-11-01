from pathlib import Path
from uuid import uuid4

import pytest

pytestmark = pytest.mark.integration


def test_actual_migrations_seed_auth_profiles_and_private_bucket(home):
    stack = home.stack
    versions = [
        row[0]
        for row in stack.sql(
            "select version from supabase_migrations.schema_migrations order by version"
        )
    ]
    # Every migration file must have been applied, in order (new migrations need no edit here).
    migrations = Path(__file__).resolve().parents[1] / "supabase/migrations"
    assert versions == sorted(path.name[:4] for path in migrations.glob("*.sql"))
    assert stack.sql("select count(*) from public.catalog")[0][0] > 40
    assert (
        stack.sql("select count(*) from public.pet_species where hatchable")[0][0] == 12
    )
    assert stack.sql("select public from storage.buckets where id='quest-photos'") == [
        (False,)
    ]
    profile = stack.request(
        "GET", f"/rest/v1/profiles?id=eq.{home.owner.id}", actor=home.owner
    )
    assert profile.status_code == 200
    assert profile.json()[0]["display_name"] == "Test person"
    assert home.current_room()["coins"] == 200
    assert stack.sql(
        "select count(*) from public.items where room_id=%s", (home.room["id"],)
    ) == [(4,)]
    tables = [
        "profiles",
        "rooms",
        "room_members",
        "catalog",
        "items",
        "pet_species",
        "pets",
        "eggs",
        "quest_posts",
        "reactions",
        "push_subscriptions",
    ]
    policies = dict(
        stack.sql(
            "select c.relname, relrowsecurity from pg_class c join pg_namespace n on c.relnamespace=n.oid where n.nspname='public' and c.relname=any(%s)",
            (tables,),
        )
    )
    assert policies == dict.fromkeys(tables, True)


@pytest.mark.parametrize(
    "table",
    ["rooms", "room_members", "items", "pets", "eggs", "quest_posts", "reactions"],
)
def test_outsider_cannot_read_room_rows(home, table):
    if table in ("pets", "eggs"):
        home.hatch()
    if table in ("quest_posts", "reactions"):
        posted = home.post(home.owner)
        assert posted.status_code == 201
        if table == "reactions":
            reaction = home.stack.request(
                "POST",
                "/rest/v1/reactions",
                actor=home.partner,
                json={
                    "post_id": posted.json()[0]["id"],
                    "user_id": home.partner.id,
                    "emoji": "🔥",
                },
            )
            assert reaction.status_code == 201
    visible = home.stack.request("GET", f"/rest/v1/{table}?select=*", actor=home.owner)
    assert visible.status_code == 200
    assert len(visible.json()) > 0, (
        "Permission test must contain an accessible fixture row"
    )
    response = home.stack.request(
        "GET", f"/rest/v1/{table}?select=*", actor=home.outsider
    )
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "column,value",
    [
        ("coins", 99999),
        ("streak_count", 999),
        ("invite_code", "FORGED"),
        ("last_reminder_date", "2099-01-01"),
    ],
)
def test_members_cannot_edit_server_owned_room_columns(home, column, value):
    before = home.current_room()
    response = home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{home.room['id']}",
        actor=home.owner,
        json={column: value},
    )
    assert response.status_code in (400, 401, 403)
    assert home.current_room() == before


def test_outsider_cannot_join_a_full_room_or_spend_its_coins(home):
    response = home.rpc(
        home.outsider, "join_room", {"p_code": home.room["invite_code"]}
    )
    assert response.status_code == 400
    assert response.json()["message"] == "room is full"
    response = home.rpc(
        home.outsider, "buy_item", {"p_room": home.room["id"], "p_item_key": "stool"}
    )
    assert response.status_code == 400
    assert home.current_room()["coins"] == 200


def test_anonymous_clients_cannot_create_a_room(home):
    response = home.stack.request(
        "POST",
        "/rest/v1/rpc/create_room",
        json={"p_name": "forged", "p_timezone": "UTC"},
    )
    assert response.status_code in (401, 403)


def test_profiles_are_visible_only_to_self_and_partner(home):
    response = home.stack.request(
        "GET", "/rest/v1/profiles?select=id", actor=home.owner
    )
    assert response.status_code == 200
    assert {row["id"] for row in response.json()} == {home.owner.id, home.partner.id}
    response = home.stack.request(
        "GET", "/rest/v1/profiles?select=id", actor=home.outsider
    )
    assert response.status_code == 200
    assert response.json() == [{"id": home.outsider.id}]


@pytest.mark.parametrize(
    "table,body",
    [
        ("room_members", {"user_id": "outsider"}),
        ("items", {"item_key": "stool"}),
        ("pets", {"species_key": "fox", "name": "Forged pet"}),
        ("eggs", {"hatches_at": "2000-01-01T00:00:00Z"}),
    ],
)
def test_direct_inserts_cannot_bypass_pairing_or_purchases(home, table, body):
    before = home.stack.sql(
        f"select count(*) from public.{table} where room_id=%s", (home.room["id"],)
    )
    payload = {**body, "room_id": home.room["id"]}
    if table == "room_members":
        payload["user_id"] = home.outsider.id
    response = home.stack.request(
        "POST",
        f"/rest/v1/{table}",
        actor=home.outsider if table == "room_members" else home.owner,
        json=payload,
    )
    assert response.status_code == 403
    after = home.stack.sql(
        f"select count(*) from public.{table} where room_id=%s", (home.room["id"],)
    )
    assert after == before
    assert home.current_room()["coins"] == 200


def test_egg_readiness_and_membership_are_enforced_by_the_server(home):
    response = home.rpc(home.owner, "buy_egg", {"p_room": home.room["id"]})
    assert response.status_code == 200
    egg_id = response.json()["id"]
    early = home.rpc(home.owner, "hatch_egg", {"p_egg": egg_id})
    assert early.status_code == 400
    assert early.json()["message"] == "egg is not ready yet"
    outsider = home.rpc(home.outsider, "hatch_egg", {"p_egg": egg_id})
    assert outsider.status_code == 400
    assert outsider.json()["message"] == "not a member"
    assert home.stack.sql(
        "select count(*) from public.pets where room_id=%s", (home.room["id"],)
    ) == [(0,)]
    assert home.current_room()["coins"] == 150


def test_subscription_rows_are_private_to_the_owner_even_from_the_partner(home):
    endpoint = f"https://push.example.test/{uuid4().hex}"
    response = home.stack.request(
        "POST",
        "/rest/v1/push_subscriptions",
        actor=home.owner,
        json={
            "user_id": home.owner.id,
            "endpoint": endpoint,
            "p256dh": "key",
            "auth": "auth",
        },
    )
    assert response.status_code == 201
    for actor in [home.partner, home.outsider]:
        response = home.stack.request(
            "GET", "/rest/v1/push_subscriptions?select=*", actor=actor
        )
        assert response.status_code == 200
        assert response.json() == []
        response = home.stack.request(
            "DELETE", f"/rest/v1/push_subscriptions?endpoint=eq.{endpoint}", actor=actor
        )
        assert response.status_code in (200, 204)
    response = home.stack.request(
        "GET", "/rest/v1/push_subscriptions?select=endpoint", actor=home.owner
    )
    assert response.json() == [{"endpoint": endpoint}]
