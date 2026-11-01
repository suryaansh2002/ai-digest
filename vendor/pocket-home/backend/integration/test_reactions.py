from uuid import UUID

import pytest

from .defects import KnownRegression

pytestmark = pytest.mark.integration


def test_partner_reaction_can_change_emoji_and_be_removed(home):
    post = home.post(home.owner)
    assert post.status_code == 201
    post_id = post.json()[0]["id"]
    response = home.stack.request(
        "POST",
        "/rest/v1/reactions",
        actor=home.partner,
        json={
            "post_id": post_id,
            "user_id": home.partner.id,
            "emoji": "🔥",
        },
    )
    assert response.status_code == 201
    path = f"/rest/v1/reactions?post_id=eq.{post_id}&user_id=eq.{home.partner.id}"
    response = home.stack.request(
        "PATCH",
        path,
        actor=home.partner,
        json={"emoji": "😂"},
        headers={"Prefer": "return=representation"},
    )
    assert response.status_code == 200
    assert response.json()[0]["emoji"] == "😂"
    assert home.stack.request("DELETE", path, actor=home.partner).status_code == 204
    assert home.stack.request("GET", path, actor=home.owner).json() == []


def test_self_reactions_cannot_be_inserted(home):
    post = home.post(home.owner)
    assert post.status_code == 201
    response = home.stack.request(
        "POST",
        "/rest/v1/reactions",
        actor=home.owner,
        json={
            "post_id": post.json()[0]["id"],
            "user_id": home.owner.id,
            "emoji": "🔥",
        },
    )
    assert response.status_code == 403


def test_reaction_cannot_be_moved_to_own_post_via_update(home):
    own_post = home.post(home.owner)
    partner_post = home.post(home.partner)
    assert own_post.status_code == partner_post.status_code == 201
    partner_id = partner_post.json()[0]["id"]
    response = home.stack.request(
        "POST",
        "/rest/v1/reactions",
        actor=home.owner,
        json={
            "post_id": partner_id,
            "user_id": home.owner.id,
            "emoji": "🔥",
        },
    )
    assert response.status_code == 201
    response = home.stack.request(
        "PATCH",
        f"/rest/v1/reactions?post_id=eq.{partner_id}&user_id=eq.{home.owner.id}",
        actor=home.owner,
        json={"post_id": own_post.json()[0]["id"]},
    )
    assert response.status_code in (200, 204, 403)
    # Inspect persistence too: a 204 can also mean a legitimate RLS-filtered no-op.
    persisted = home.stack.sql(
        "select post_id from public.reactions where user_id=%s", (home.owner.id,)
    )
    if persisted == [(UUID(own_post.json()[0]["id"]),)]:
        raise KnownRegression("REG-006: reaction moved to the author's own post")
    assert persisted == [(UUID(partner_id),)]
