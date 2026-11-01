import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_home.config import Settings


def test_me_uses_the_identity_verified_by_supabase(
    client: TestClient, configured_settings: Settings, intercept_http
):
    requests = intercept_http(
        lambda r: httpx.Response(
            200, json={"id": "verified-user", "email": "ada@example.test"}, request=r
        )
    )
    response = client.get("/v1/me", headers={"Authorization": "bEaReR   test-token  "})
    assert response.status_code == 200
    assert response.json() == {"user_id": "verified-user", "email": "ada@example.test"}
    assert str(requests[0].url) == "https://supabase.example.test/auth/v1/user"
    assert requests[0].headers["Authorization"] == "Bearer test-token"
    assert requests[0].headers["apikey"] == configured_settings.supabase_anon_key
    assert requests[0].extensions["timeout"]["read"] == 6
    assert "test-token" not in response.text
    assert configured_settings.supabase_service_role_key not in response.text


@pytest.mark.parametrize("authorization", [None, "Basic test", "garbage"])
def test_missing_or_wrong_auth_scheme_is_rejected_without_an_upstream_call(
    client: TestClient, configured_settings: Settings, intercept_http, authorization
):
    requests = intercept_http(lambda r: pytest.fail("Unexpected upstream request"))
    headers = {"Authorization": authorization} if authorization else {}
    response = client.get("/v1/me", headers=headers)
    assert response.status_code == 401
    assert requests == []


@pytest.mark.parametrize("status", [401, 403])
def test_invalid_or_expired_tokens_are_rejected(
    client: TestClient, configured_settings: Settings, intercept_http, status: int
):
    intercept_http(
        lambda r: httpx.Response(status, json={"message": "rejected"}, request=r)
    )
    response = client.get("/v1/me", headers={"Authorization": "Bearer expired"})
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired token"}


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ReadTimeout])
def test_auth_upstream_failure_is_a_safe_gateway_error(
    client: TestClient, configured_settings: Settings, intercept_http, failure
):
    def fail(request):
        raise failure("private upstream detail", request=request)

    intercept_http(fail)
    response = client.get("/v1/me", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 502
    assert response.json() == {"detail": "Could not reach Supabase"}
    assert "private upstream detail" not in response.text


def test_auth_reports_missing_configuration_without_network(client: TestClient):
    response = client.get("/v1/me", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Server is not configured"}
