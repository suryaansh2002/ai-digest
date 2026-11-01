"""Fresh configuration/app per test; unit tests never contact external services."""

import os
import socket
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pocket_home.config import Settings, get_settings


@pytest.fixture(autouse=True)
def isolated_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[None]:
    # Settings reads .env relative to cwd. A temporary directory also isolates files.
    for key in list(os.environ):
        if key.startswith("POCKET_"):
            monkeypatch.delenv(key)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_connection(*args, **kwargs):
        raise AssertionError(
            "Unexpected network access in a unit test. Mock the HTTP boundary."
        )

    async def unexpected_async_connection(*args, **kwargs):
        unexpected_connection()

    # Block the real HTTP transports, preserving TestClient's in-process ASGI
    # transport and the loopback socket pair asyncio needs internally on Windows.
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unexpected_connection)
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport, "handle_async_request", unexpected_async_connection
    )
    monkeypatch.setattr(requests.Session, "send", unexpected_connection)
    monkeypatch.setattr(socket, "create_connection", unexpected_connection)


@pytest.fixture
def app() -> Iterator[FastAPI]:
    # Import only after isolated_environment has hidden personal settings.
    from pocket_home.main import create_app

    application = create_app()
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # TestClient uses ASGI in process and needs no listening port.
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def configured_settings(app: FastAPI) -> Settings:
    settings = Settings(
        _env_file=None,
        supabase_url="https://supabase.example.test",
        supabase_anon_key="test-public-key",
        supabase_service_role_key="test-server-key",
        webhook_secret="test-webhook-secret",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    return settings


@pytest.fixture
def intercept_http(monkeypatch: pytest.MonkeyPatch):
    """Exercise real HTTPX clients while replacing only the outbound transport."""

    def install(
        handler: Callable[[httpx.Request], httpx.Response],
    ) -> list[httpx.Request]:
        requests_seen: list[httpx.Request] = []

        def handle(_transport, request: httpx.Request) -> httpx.Response:
            requests_seen.append(request)
            return handler(request)

        async def handle_async(_transport, request: httpx.Request) -> httpx.Response:
            return handle(_transport, request)

        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
        monkeypatch.setattr(
            httpx.AsyncHTTPTransport, "handle_async_request", handle_async
        )
        return requests_seen

    return install
