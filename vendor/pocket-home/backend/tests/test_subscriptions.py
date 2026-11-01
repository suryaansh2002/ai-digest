import json

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings

AUTH = {"Authorization": "Bearer test-token"}
BODY = {
    "endpoint": "https://push.example.test/device",
    "keys": {"p256dh": "public-key", "auth": "auth-key"},
}


def subscription_transport(intercept_http, status=204, failure=None):
    def handle(request):
        if request.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": "verified-user"}, request=request)
        if failure:
            raise failure("upstream private detail", request=request)
        return httpx.Response(status, request=request)

    return intercept_http(handle)


def test_subscribe_uses_verified_user_and_public_credentials(
    client: TestClient, configured_settings: Settings, intercept_http
):
    requests = subscription_transport(intercept_http)
    response = client.post(
        "/v1/push/subscribe",
        json={**BODY, "user_id": "forged-user"},
        headers={**AUTH, "User-Agent": "a" * 250},
    )
    assert response.status_code == 204
    write = requests[-1]
    row = json.loads(write.content)
    assert row == {
        "user_id": "verified-user",
        "endpoint": BODY["endpoint"],
        **BODY["keys"],
        "user_agent": "a" * 200,
    }
    assert write.url.path == "/rest/v1/push_subscriptions"
    assert write.method == "POST"
    assert write.url.params["on_conflict"] == "endpoint"
    assert write.headers["Authorization"] == AUTH["Authorization"]
    assert write.headers["apikey"] == configured_settings.supabase_anon_key
    assert write.headers["Prefer"] == "resolution=merge-duplicates,return=minimal"
    assert (
        configured_settings.supabase_service_role_key
        not in dict(write.headers).values()
    )
    assert write.extensions["timeout"]["read"] == 8


def test_unsubscribe_filters_both_endpoint_and_verified_owner(
    client: TestClient, configured_settings: Settings, intercept_http
):
    requests = subscription_transport(intercept_http)
    response = client.request(
        "DELETE",
        "/v1/push/subscribe",
        json={"endpoint": BODY["endpoint"]},
        headers=AUTH,
    )
    assert response.status_code == 204
    delete = requests[-1]
    assert delete.method == "DELETE"
    assert delete.url.params["endpoint"] == f"eq.{BODY['endpoint']}"
    assert delete.url.params["user_id"] == "eq.verified-user"
    assert delete.headers["Authorization"] == AUTH["Authorization"]


@pytest.mark.parametrize(
    "body",
    [
        {"endpoint": "http://push.example.test/device", "keys": BODY["keys"]},
        {"endpoint": BODY["endpoint"], "keys": {"p256dh": "", "auth": "auth-key"}},
        {"endpoint": BODY["endpoint"]},
    ],
)
def test_invalid_subscriptions_never_write_to_storage(
    client: TestClient, configured_settings: Settings, intercept_http, body
):
    requests = subscription_transport(intercept_http)
    response = client.post("/v1/push/subscribe", json=body, headers=AUTH)
    assert response.status_code == 422
    assert all(r.url.path == "/auth/v1/user" for r in requests)


@pytest.mark.parametrize("status", [400, 500])
def test_failed_subscription_write_is_reported_safely(
    client: TestClient, configured_settings: Settings, intercept_http, status: int
):
    subscription_transport(intercept_http, status=status)
    response = client.post("/v1/push/subscribe", json=BODY, headers=AUTH)
    assert response.status_code == 502
    assert response.json() == {"detail": "Could not save the subscription"}


@pytest.mark.parametrize("method", ["POST", "DELETE"])
def test_subscription_network_failures_do_not_expose_upstream_details(
    client: TestClient, configured_settings: Settings, intercept_http, method: str
):
    subscription_transport(intercept_http, failure=httpx.ReadTimeout)
    response = client.request(method, "/v1/push/subscribe", json=BODY, headers=AUTH)
    assert response.status_code == 502
    assert "upstream private detail" not in response.text


def test_unsubscribe_reports_rejected_deletes(
    client: TestClient, configured_settings: Settings, intercept_http
):
    subscription_transport(intercept_http, status=500)
    response = client.request(
        "DELETE",
        "/v1/push/subscribe",
        json={"endpoint": BODY["endpoint"]},
        headers=AUTH,
    )
    assert response.status_code == 502
    assert response.json() == {"detail": "Could not remove the subscription"}
