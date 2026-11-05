"""Full-pose requests shared by fresh and populated-upgrade rehearsals."""


def placement_body(item: dict, **changes) -> dict:
    return {
        "p_room": item["room_id"],
        "p_item": item["id"],
        "p_area": item["area_id"],
        "p_is_placed": item["is_placed"],
        "p_tile_x": item["tile_x"],
        "p_tile_y": item["tile_y"],
        "p_flipped": item["flipped"],
        "p_rotation": item["rotation"],
        "p_expected_version": item["placement_version"],
        **changes,
    }


def read_item(home, item_id: str, *, actor=None) -> dict:
    response = home.stack.request(
        "GET", f"/rest/v1/items?id=eq.{item_id}", actor=actor or home.owner
    )
    assert response.status_code == 200, response.text
    assert len(response.json()) == 1
    return response.json()[0]


def save(home, item: dict, *, actor=None, **changes):
    return home.rpc(
        actor or home.owner,
        "set_item_placement_v2",
        placement_body(item, **changes),
    )


def saved(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


def activate(home):
    home.stack.sql(
        "update public.rooms set furniture_contract_version=2, furniture_rotation_enabled=true where id=%s",
        (home.room["id"],),
    )
