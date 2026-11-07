"""Privileged fixture routes must reject unowned requests before any database IO."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from integration.browser_control import BrowserControl


@pytest.fixture
def browser_control():
    control = BrowserControl(SimpleNamespace(project_id="pocket-test-012345abcdef"))
    app = FastAPI()
    control.attach(app)
    with TestClient(app) as client:
        yield control, client, {"Authorization": f"Bearer {control.token}"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer another-run"}])
def test_fixture_routes_reject_missing_or_other_run_authorization(
    browser_control, headers
):
    control, client, _ = browser_control
    assert client.get("/__test/health", headers=headers).status_code == 401
    assert client.post("/__test/scopes", headers=headers).status_code == 401
    assert control.scopes == {}


def test_fixture_scope_reserves_only_unique_synthetic_accounts(browser_control):
    control, client, headers = browser_control
    first = client.post("/__test/scopes", headers=headers)
    second = client.post("/__test/scopes", headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] != second.json()["id"]
    assert set(control.scopes) == {first.json()["id"], second.json()["id"]}
    people = first.json()["people"] + second.json()["people"]
    assert len({person["email"] for person in people}) == 6
    assert all(person["email"].endswith("@example.test") for person in people)
    assert control.token not in first.text


def test_fixture_capabilities_reject_unregistered_scope_ids(browser_control):
    _, client, headers = browser_control
    scope_id = uuid4()
    for method in ("GET", "DELETE"):
        assert (
            client.request(
                method, f"/__test/scopes/{scope_id}", headers=headers
            ).status_code
            == 404
        )


def test_owned_cleanup_replays_success_without_repeating_database_work(browser_control):
    control, client, headers = browser_control
    scope_id = client.post("/__test/scopes", headers=headers).json()["id"]
    scope = control.scopes[scope_id]
    cleanup = Mock(side_effect=lambda value: control.scopes.pop(value.id))
    control.cleanup = cleanup
    url = f"/__test/scopes/{scope_id}"

    for _ in range(2):
        response = client.delete(url, headers=headers)
        assert response.status_code == 200
        assert response.json() == {"cleaned": True}
    cleanup.assert_called_once_with(scope)
    assert client.get(url, headers=headers).status_code == 404
    assert client.delete(url).status_code == 401
    assert (
        client.delete(url, headers={"Authorization": "Bearer another-run"}).status_code
        == 401
    )
    assert control.scopes == {}


def test_failed_cleanup_is_not_recorded_as_success(browser_control):
    control, client, headers = browser_control
    scope_id = client.post("/__test/scopes", headers=headers).json()["id"]
    attempts = []

    def cleanup(scope):
        attempts.append(scope.id)
        if len(attempts) == 1:
            raise RuntimeError("fixture cleanup failed")
        control.scopes.pop(scope.id)

    control.cleanup = cleanup
    url = f"/__test/scopes/{scope_id}"
    with pytest.raises(RuntimeError, match="fixture cleanup failed"):
        client.delete(url, headers=headers)
    assert scope_id in control.scopes
    assert scope_id not in control.cleaned_scopes
    assert client.delete(url, headers=headers).json() == {"cleaned": True}
    assert client.delete(url, headers=headers).json() == {"cleaned": True}
    assert attempts == [scope_id, scope_id]


@pytest.mark.parametrize("capability", ["publish-update", "publish-baseline"])
def test_update_build_requires_an_owned_scope_and_prepared_capability(
    browser_control, capability
):
    control, client, headers = browser_control
    assert (
        client.post(
            f"/__test/scopes/{uuid4()}/{capability}", headers=headers
        ).status_code
        == 404
    )
    scope_id = client.post("/__test/scopes", headers=headers).json()["id"]
    url = f"/__test/scopes/{scope_id}/{capability}"
    assert client.post(url, headers=headers).status_code == 409
    build = Mock(return_value="synthetic-update")
    setattr(control, capability.replace("-", "_"), build)
    assert client.post(url).status_code == 401
    build.assert_not_called()
    key = "version" if capability == "publish-update" else "revision"
    assert client.post(url, headers=headers).json() == {key: "synthetic-update"}
    build.assert_called_once_with()


@pytest.mark.parametrize(
    "body",
    [
        {"action": "arbitrary-sql"},
        {"action": "wallet", "coins": -1},
        {"action": "wallet", "coins": 99999},
        {"action": "pet-hunger", "fullness": 101},
        {"action": "wallet", "query": "delete from rooms"},
        {"action": "word-seed", "seed": 0},
        {"action": "word-seed", "seed": 3_000_000_000},
    ],
)
def test_fixture_mutations_are_validated_named_capabilities_not_sql(
    browser_control, body
):
    _, client, headers = browser_control
    scope_id = client.post("/__test/scopes", headers=headers).json()["id"]
    response = client.post(
        f"/__test/scopes/{scope_id}/arrange", headers=headers, json=body
    )
    assert response.status_code == 422
