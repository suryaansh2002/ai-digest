"""Contract checks for test isolation, rather than application feature coverage."""

import asyncio
import socket

import httpx
import pytest
import requests
from fastapi import FastAPI

from pocket_home.config import get_settings


def test_settings_do_not_load_personal_environment():
    settings = get_settings()
    assert settings.supabase_url == ""
    assert settings.supabase_service_role_key == ""
    assert settings.vapid_private_key == ""


def test_working_directory_has_no_personal_env(tmp_path):
    assert not (tmp_path / ".env").exists()
    assert get_settings().webhook_secret == ""


@pytest.mark.parametrize("value", ["first-test", "second-test"])
def test_each_test_has_fresh_settings_and_app(app: FastAPI, monkeypatch, value: str):
    assert get_settings().webhook_secret == ""
    assert app.dependency_overrides == {}
    monkeypatch.setenv("POCKET_WEBHOOK_SECRET", value)
    get_settings.cache_clear()
    assert get_settings().webhook_secret == value
    app.dependency_overrides[get_settings] = lambda: None


def test_external_connections_are_rejected():
    with pytest.raises(AssertionError, match="Unexpected network access"):
        socket.create_connection(("example.test", 443))


@pytest.mark.parametrize("get", [httpx.get, requests.get])
def test_real_http_transports_are_rejected(get):
    with pytest.raises(AssertionError, match="Unexpected network access"):
        get("https://example.test")


def test_real_async_http_transport_is_rejected():
    async def request():
        async with httpx.AsyncClient() as client:
            await client.get("https://example.test")

    with pytest.raises(AssertionError, match="Unexpected network access"):
        asyncio.run(request())
