import json

import httpx
import pytest

from pocket_home.config import Settings
from pocket_home.services.supabase_admin import Admin


def test_admin_get_passes_filters_and_keeps_service_credentials_in_request_headers(
    configured_settings: Settings, intercept_http
):
    requests = intercept_http(
        lambda r: httpx.Response(200, json=[{"id": "room-1"}], request=r)
    )
    result = Admin(configured_settings).get("rooms", select="id", id="eq.room-1")
    assert result == [{"id": "room-1"}]
    request = requests[0]
    assert str(request.url).startswith("https://supabase.example.test/rest/v1/rooms?")
    assert request.url.params["id"] == "eq.room-1"
    assert request.headers["apikey"] == configured_settings.supabase_service_role_key
    assert configured_settings.supabase_service_role_key not in str(request.url)
    assert request.extensions["timeout"]["read"] == 8


@pytest.mark.parametrize("operation", ["patch", "delete"])
def test_admin_mutations_send_the_expected_filter_and_payload(
    configured_settings: Settings, intercept_http, operation: str
):
    requests = intercept_http(lambda r: httpx.Response(204, request=r))
    admin = Admin(configured_settings)
    if operation == "patch":
        admin.patch("rooms", {"last_reminder_date": "2026-10-31"}, id="eq.room-1")
        assert json.loads(requests[0].content) == {"last_reminder_date": "2026-10-31"}
    else:
        admin.delete("push_subscriptions", id="eq.subscription-1")
    assert requests[0].method == operation.upper()
    assert requests[0].url.params["id"].startswith("eq.")


@pytest.mark.parametrize("operation", ["get", "patch", "delete"])
def test_admin_errors_propagate_to_the_service_boundary(
    configured_settings: Settings, intercept_http, operation: str
):
    intercept_http(lambda r: httpx.Response(503, request=r))
    admin = Admin(configured_settings)
    with pytest.raises(httpx.HTTPStatusError):
        if operation == "patch":
            admin.patch("rooms", {}, id="eq.room-1")
        else:
            getattr(admin, operation)("rooms", id="eq.room-1")
