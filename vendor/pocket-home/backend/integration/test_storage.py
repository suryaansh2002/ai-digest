import base64
import json
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from .defects import KnownRegression

pytestmark = pytest.mark.integration

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6WQAAAAASUVORK5CYII="
)


@pytest.fixture
def photo(home):
    path = f"{home.room['id']}/{home.owner.id}/{uuid4().hex}.png"
    home.uploads.append(path)
    response = home.stack.request(
        "POST",
        f"/storage/v1/object/quest-photos/{path}",
        actor=home.owner,
        content=PNG,
        headers={"Content-Type": "image/png"},
    )
    assert response.status_code == 200
    return path


def download(home, photo, *, actor=None, admin=False):
    return home.stack.request(
        "GET",
        f"/storage/v1/object/authenticated/quest-photos/{photo}",
        actor=actor,
        admin=admin,
    )


def test_members_can_read_photos_but_outsiders_and_public_urls_cannot(home, photo):
    for member in (home.owner, home.partner):
        response = download(home, photo, actor=member)
        assert response.status_code == 200
        assert response.content == PNG
    for actor in (home.outsider, None):
        assert download(home, photo, actor=actor).status_code in (400, 403, 404)
    response = home.stack.request(
        "GET", f"/storage/v1/object/public/quest-photos/{photo}"
    )
    assert response.status_code in (400, 403, 404)


def test_signed_url_grants_bounded_access_and_outsider_cannot_mint_one(home, photo):
    path = f"/storage/v1/object/sign/quest-photos/{photo}"
    response = home.stack.request(
        "POST", path, actor=home.partner, json={"expiresIn": 60}
    )
    assert response.status_code == 200
    signed = "/storage/v1" + response.json()["signedURL"]
    token = parse_qs(urlsplit(signed).query)["token"][0]
    encoded_claims = token.split(".")[1]
    claims = json.loads(
        base64.urlsafe_b64decode(encoded_claims + "=" * (-len(encoded_claims) % 4))
    )
    assert 0 < claims["exp"] - claims["iat"] <= 60
    response = home.stack.request("GET", signed)
    assert response.status_code == 200
    assert response.content == PNG
    forged = signed.split("?token=", 1)[0] + "?token=invalid-signature"
    assert home.stack.request("GET", forged).status_code in (400, 401, 403)
    denied = home.stack.request(
        "POST", path, actor=home.outsider, json={"expiresIn": 60}
    )
    assert denied.status_code in (400, 403, 404)


@pytest.mark.parametrize(
    "uploader,folder", [("owner", "partner"), ("outsider", "outsider")]
)
def test_upload_requires_room_membership_and_own_user_folder(home, uploader, folder):
    path = f"{home.room['id']}/{getattr(home, folder).id}/{uuid4().hex}.png"
    home.uploads.append(path)
    response = home.stack.request(
        "POST",
        f"/storage/v1/object/quest-photos/{path}",
        actor=getattr(home, uploader),
        content=PNG,
        headers={"Content-Type": "image/png"},
    )
    assert response.status_code in (400, 403)
    assert download(home, path, admin=True).status_code in (400, 404)


def test_outsider_cannot_delete_an_existing_photo(home, photo):
    response = home.stack.request(
        "DELETE",
        "/storage/v1/object/quest-photos",
        actor=home.outsider,
        json={"prefixes": [photo]},
    )
    assert response.status_code in (200, 403)
    assert download(home, photo, admin=True).content == PNG


def test_owner_can_remove_uploaded_photo_after_failed_post(home, photo):
    response = home.stack.request(
        "DELETE",
        "/storage/v1/object/quest-photos",
        actor=home.owner,
        json={"prefixes": [photo]},
    )
    assert response.status_code == 200
    remaining = download(home, photo, admin=True)
    if remaining.status_code == 200 and remaining.content == PNG:
        raise KnownRegression("REG-005: upload remains after owner cleanup")
    assert remaining.status_code in (400, 404)
