"""Authenticated room-economy requests shared by fresh-install and upgrade tests."""

from uuid import uuid4

from .homes import Home


def read_areas(home: Home, *, actor=None) -> list[dict]:
    response = home.stack.request(
        "GET",
        f"/rest/v1/areas?room_id=eq.{home.room['id']}&order=created_at,id",
        actor=actor or home.owner,
    )
    assert response.status_code == 200, response.text
    return response.json()


def enable_expansion(home: Home, *, coins=5000) -> None:
    home.stack.sql(
        "update public.rooms set area_expansion_enabled=true,coins=%s where id=%s",
        (coins, home.room["id"]),
    )


def get_quote(home: Home, template="bedroom") -> dict:
    response = home.rpc(
        home.owner,
        "get_area_quote",
        {"p_room": home.room["id"], "p_template": template},
    )
    assert response.status_code == 200, response.text
    return response.json()


def purchase_body(
    home: Home, *, template="bedroom", name="Guest room", quote=None, request_id=None
) -> dict:
    quote = quote or get_quote(home, template)
    return {
        "p_room": home.room["id"],
        "p_template": template,
        "p_name": name,
        "p_request_id": request_id or str(uuid4()),
        "p_expected_price": quote["price"],
        "p_expected_ordinal": quote["purchase_ordinal"],
        "p_pricing_version": quote["pricing_version"],
        "p_house_type_key": quote["house_type_key"],
        "p_house_type_version": quote["house_type_version"],
    }


def buy(home: Home, *, template="bedroom", name="Guest room", actor=None) -> dict:
    response = home.rpc(
        actor or home.owner,
        "buy_area",
        purchase_body(home, template=template, name=name),
    )
    assert response.status_code == 200, response.text
    return response.json()


def state(home: Home) -> tuple:
    return (
        home.current_room()["coins"],
        home.stack.sql(
            "select count(*) from public.areas where room_id=%s", (home.room["id"],)
        )[0][0],
        home.stack.sql(
            "select count(*) from public.area_purchases where room_id=%s",
            (home.room["id"],),
        )[0][0],
    )


def place(home: Home, item: str, area: str | None):
    return home.rpc(
        home.partner,
        "set_item_placement",
        {
            "p_room": home.room["id"],
            "p_item": item,
            "p_area": area,
            "p_is_placed": area is not None,
            "p_tile_x": 2 if area else None,
            "p_tile_y": 4 if area else None,
            "p_flipped": True,
        },
    )
