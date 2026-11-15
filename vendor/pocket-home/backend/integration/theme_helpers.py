"""Requests shared by fresh and populated-upgrade room-theme verification."""

from .area_helpers import read_areas


def area(home, template="living_room"):
    return next(a for a in read_areas(home) if a["template_key"] == template)


def save_theme(home, row, *, actor=None, **overrides):
    body = {
        "p_room": home.room["id"],
        "p_area": row["id"],
        "p_wall_key": "wall_mint",
        "p_floor_key": "floor_grey",
        "p_expected_revision": row["theme_revision"],
        **overrides,
    }
    return home.rpc(actor or home.owner, "set_area_theme", body)


def legacy_theme(home, patch, *, actor=None):
    return home.stack.request(
        "PATCH",
        f"/rest/v1/rooms?id=eq.{home.room['id']}",
        actor=actor or home.owner,
        json=patch,
    )
