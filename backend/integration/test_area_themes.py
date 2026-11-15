"""Real JWT/RLS, independent room appearance, legacy bridge and forced overlap."""

import json
from pathlib import Path

import pytest
from psycopg.errors import RaiseException

from .area_helpers import buy, enable_expansion, purchase_body, read_areas
from .concurrency import room_lock
from .theme_helpers import area, legacy_theme, save_theme

pytestmark = pytest.mark.integration


def assert_error(response, message):
    assert response.status_code == 400, response.text
    assert response.json()["message"] == message


def test_current_main_wooden_floor_applies_to_one_area_without_changing_the_house(home):
    enable_expansion(home, coins=1000)
    living = area(home)
    kitchen = area(home, "kitchen")
    response = save_theme(home, kitchen, p_floor_key="floor_wood")
    assert response.status_code == 200, response.text
    assert response.json()["floor_key"] == "floor_wood"
    assert response.json()["theme_revision"] == 1
    assert area(home) == living
    assert home.current_room()["floor_key"] == living["floor_key"]
    assert home.current_room()["coins"] == 1000


def test_starters_purchases_and_rename_preserve_other_house_data(home):
    assert home.current_room()["area_theme_contract_version"] == 1
    before = read_areas(home)
    assert len(before) == 4
    assert all(
        (a["wall_key"], a["floor_key"], a["theme_revision"])
        == ("wall_default", "floor_default", 0)
        for a in before
    )
    enable_expansion(home, coins=1000)
    receipt = buy(home)
    extra = next(a for a in read_areas(home) if a["id"] == receipt["area_id"])
    assert extra["wall_key"] == "wall_default" and extra["theme_revision"] == 0
    wallet = home.current_room()["coins"]
    kitchen = area(home, "kitchen")
    response = save_theme(home, kitchen, actor=home.partner)
    assert response.status_code == 200, response.text
    renamed = home.stack.request(
        "PATCH",
        f"/rest/v1/areas?id=eq.{kitchen['id']}",
        actor=home.owner,
        json={"name": "Cooking corner"},
    )
    assert renamed.status_code in (200, 204)
    after = area(home, "kitchen")
    assert after["name"] == "Cooking corner" and after["theme_revision"] == 1
    for old in before:
        if old["id"] != kitchen["id"]:
            assert next(a for a in read_areas(home) if a["id"] == old["id"]) == old
    assert home.current_room()["coins"] == wallet
    assert home.current_room()["wall_key"] == "wall_default"


def test_legacy_and_modern_living_saves_mirror_once_and_noop_is_stable(home):
    assert (
        legacy_theme(
            home, {"wall_key": "wall_yellow", "floor_key": "floor_brick"}
        ).status_code
        == 204
    )
    living = area(home)
    assert living["theme_revision"] == 1
    response = save_theme(home, living)
    assert response.status_code == 200, response.text
    living = response.json()
    assert living["theme_revision"] == 2
    assert home.current_room()["wall_key"] == "wall_mint"
    assert home.current_room()["floor_key"] == "floor_grey"
    assert save_theme(home, living).json() == living
    assert legacy_theme(home, {"wall_key": "wall_mint"}).status_code == 204
    assert area(home) == living
    assert (
        legacy_theme(
            home, {"floor_key": "floor_default"}, actor=home.partner
        ).status_code
        == 204
    )
    latest = area(home)
    assert latest["theme_revision"] == 3 and latest["wall_key"] == "wall_mint"
    assert_error(save_theme(home, living), "area_theme_conflict")
    assert area(home) == latest


@pytest.mark.parametrize(
    "body,message",
    [
        ({"p_wall_key": "stool"}, "invalid_area_wall"),
        ({"p_wall_key": "missing_wall"}, "invalid_area_wall"),
        ({"p_wall_key": None}, "invalid_area_wall"),
        ({"p_floor_key": "wall_mint"}, "invalid_area_floor"),
        ({"p_floor_key": None}, "invalid_area_floor"),
        ({"p_expected_revision": -1}, "invalid_theme_revision"),
        ({"p_expected_revision": None}, "invalid_theme_revision"),
        ({"p_expected_revision": 1}, "area_theme_conflict"),
    ],
)
def test_invalid_request_is_atomic(home, body, message):
    living = area(home)
    before = home.current_room()
    assert_error(save_theme(home, living, **body), message)
    assert area(home) == living and home.current_room() == before


def test_nonmembers_foreign_areas_and_disabled_rollout_are_refused(home_factory):
    home, other = home_factory(), home_factory()
    living = area(home)
    assert_error(save_theme(home, living, actor=home.outsider), "not a member")
    assert_error(save_theme(home, area(other)), "area_not_found")
    assert_error(save_theme(home, area(home, "kitchen")), "area_expansion_not_enabled")
    anonymous = home.stack.request(
        "POST",
        "/rest/v1/rpc/set_area_theme",
        json={
            "p_room": home.room["id"],
            "p_area": living["id"],
            "p_wall_key": "wall_mint",
            "p_floor_key": "floor_grey",
            "p_expected_revision": 0,
        },
    )
    assert anonymous.status_code in (401, 403)
    assert (
        home.stack.request(
            "GET", f"/rest/v1/areas?room_id=eq.{home.room['id']}", actor=home.outsider
        ).json()
        == []
    )


def test_direct_columns_internal_helpers_and_paid_catalogue_keys_are_protected(home):
    living = area(home)
    for patch in (
        {"wall_key": "wall_mint"},
        {"floor_key": "floor_grey"},
        {"theme_revision": 3},
    ):
        assert (
            home.stack.request(
                "PATCH",
                f"/rest/v1/areas?id=eq.{living['id']}",
                actor=home.owner,
                json=patch,
            ).status_code
            == 403
        )
    assert (
        home.stack.request(
            "PATCH",
            f"/rest/v1/rooms?id=eq.{home.room['id']}",
            actor=home.owner,
            json={"area_theme_contract_version": 0},
        ).status_code
        == 403
    )
    assert home.rpc(
        home.owner,
        "validate_area_theme",
        {"p_wall": "wall_mint", "p_floor": "floor_grey"},
    ).status_code in (403, 404)
    home.stack.sql(
        "insert into public.catalog(key,kind,name,price) values('theme_paid_probe','wall','Paid probe',20) on conflict do nothing"
    )
    assert_error(
        save_theme(home, living, p_wall_key="theme_paid_probe"), "invalid_area_wall"
    )
    assert area(home) == living


def test_managed_revision_and_exhaustion_leave_the_style_atomic(home):
    living = area(home)
    with pytest.raises(RaiseException, match="area_theme_revision_is_managed"):
        home.stack.sql(
            "update public.areas set theme_revision=9 where id=%s", (living["id"],)
        )
    # Boundary fixture only: inside this disposable project's transaction, never
    # a public bypass. Restore the guard before the real authenticated request.
    with home.stack.connect(autocommit=False) as connection:
        connection.execute(
            "alter table public.areas disable trigger areas_20_theme_guard"
        )
        connection.execute(
            "update public.areas set theme_revision=2147483647 where id=%s",
            (living["id"],),
        )
        # Flush deferred house-integrity events before changing trigger state.
        connection.execute("set constraints all immediate")
        connection.execute(
            "alter table public.areas enable trigger areas_20_theme_guard"
        )
    latest = area(home)
    before = home.current_room()
    assert_error(save_theme(home, latest), "area_theme_revision_exhausted")
    assert area(home) == latest and home.current_room() == before
    assert (
        save_theme(
            home, latest, p_wall_key=latest["wall_key"], p_floor_key=latest["floor_key"]
        ).json()
        == latest
    )


def test_two_modern_writers_conflict_without_half_styles(home):
    enable_expansion(home)
    kitchen = area(home, "kitchen")
    responses = room_lock(
        home,
        [
            lambda: save_theme(home, kitchen),
            lambda: save_theme(
                home,
                kitchen,
                actor=home.partner,
                p_wall_key="wall_wood",
                p_floor_key="floor_default",
            ),
        ],
    )
    assert sorted(r.status_code for r in responses) == [200, 400]
    assert (
        next(r for r in responses if r.status_code == 400).json()["message"]
        == "area_theme_conflict"
    )
    saved = area(home, "kitchen")
    assert saved["theme_revision"] == 1
    assert (saved["wall_key"], saved["floor_key"]) in [
        ("wall_mint", "floor_grey"),
        ("wall_wood", "floor_default"),
    ]


def test_old_and_new_writers_share_house_first_lock_order(home):
    living = area(home)
    responses = room_lock(
        home,
        [
            lambda: legacy_theme(home, {"wall_key": "wall_yellow"}),
            lambda: save_theme(home, living, actor=home.partner),
        ],
    )
    assert responses[0].status_code == 204
    assert responses[1].status_code in (200, 400)
    if responses[1].status_code == 400:
        assert responses[1].json()["message"] == "area_theme_conflict"
    current, projection = area(home), home.current_room()
    assert (current["wall_key"], current["floor_key"]) == (
        projection["wall_key"],
        projection["floor_key"],
    )
    assert current["theme_revision"] == (2 if responses[1].status_code == 200 else 1)


def test_theme_writes_and_room_purchase_do_not_deadlock_or_change_other_styles(home):
    enable_expansion(home, coins=1000)
    living = area(home)
    intent = purchase_body(home)
    responses = room_lock(
        home,
        [
            lambda: home.rpc(home.owner, "buy_area", intent),
            lambda: save_theme(home, living),
        ],
    )
    assert responses[0].status_code == 200, responses[0].text
    assert responses[0].json()["coins_paid"] == 200
    assert responses[1].status_code == 200
    assert home.current_room()["coins"] == 800
    assert len(read_areas(home)) == 5


def test_different_rooms_can_save_concurrently_without_a_shared_revision(home):
    enable_expansion(home)
    kitchen, bedroom = area(home, "kitchen"), area(home, "bedroom")
    responses = room_lock(
        home,
        [
            lambda: save_theme(home, kitchen),
            lambda: save_theme(
                home,
                bedroom,
                actor=home.partner,
                p_wall_key="wall_yellow",
                p_floor_key="floor_default",
            ),
        ],
    )
    assert all(r.status_code == 200 for r in responses)
    assert area(home, "kitchen")["theme_revision"] == 1
    assert area(home, "bedroom")["theme_revision"] == 1
    assert area(home)["theme_revision"] == 0


def test_phase_one_data_preview_uses_confirmed_database_results(home):
    def frame(label):
        h = home.current_room()
        return {
            "label": label,
            "coins": h["coins"],
            "legacyLiving": {"wall": h["wall_key"], "floor": h["floor_key"]},
            "rooms": [
                {
                    "name": a["name"],
                    "template": a["template_key"],
                    "wall": a["wall_key"],
                    "floor": a["floor_key"],
                    "revision": a["theme_revision"],
                }
                for a in sorted(
                    read_areas(home),
                    key=lambda row: [
                        "living_room",
                        "kitchen",
                        "bedroom",
                        "bathroom",
                    ].index(row["template_key"]),
                )
            ],
        }

    enable_expansion(home, coins=2000)
    frames = [frame("Four starter rooms")]
    assert (
        legacy_theme(
            home, {"wall_key": "wall_yellow", "floor_key": "floor_brick"}
        ).status_code
        == 204
    )
    frames.append(frame("Older client changes the living room"))
    assert save_theme(home, area(home, "kitchen")).status_code == 200
    frames.append(frame("New client changes only the kitchen"))
    assert (
        save_theme(
            home, area(home), p_wall_key="wall_wood", p_floor_key="floor_default"
        ).status_code
        == 200
    )
    frames.append(frame("New living-room style also reaches the older client"))
    assert frames[0]["coins"] == frames[-1]["coins"] == 2000
    report = {
        "source": "Disposable Supabase with real JWT requests; not the app UI",
        "frames": frames,
    }
    target = (
        Path(__file__).resolve().parents[2]
        / "frontend/test-results/issue-7/phase-1-data.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
