"""End-to-end tests for the mounted autoapply sub-app (Phase 4): auth
enforcement, /api/health being unauthenticated, and the applications/analytics
routers actually returning data — against mongomock-motor, no live Mongo.

All async (httpx.AsyncClient + ASGITransport) rather than the sync
TestClient, so DB seeding via autoapply/db.py's async functions and the HTTP
call share the same event loop cleanly under pytest-asyncio's auto mode.
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("AUTOAPPLY_API_KEY", "test-autoapply-token")

import pytest
from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient

from autoapply import db as aa_db


@pytest.fixture(autouse=True)
async def mock_db():
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_route_test"]
    yield
    aa_db._client = None
    aa_db._db = None


@pytest.fixture
async def http():
    from autoapply.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _auth():
    return {"Authorization": "Bearer test-autoapply-token"}


async def _seed_application() -> int:
    return await aa_db.save_application(
        external_id="e1", platform="linkedin", job_title="Engineer",
        company="Acme", location=None, salary=None, apply_url="https://x",
        match_score=80, resume_path=None, cover_letter_path=None,
        cover_letter_text=None, status="applied", error_message=None,
    )


async def test_health_is_unauthenticated(http):
    resp = await http.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


async def test_protected_route_rejects_missing_auth(http):
    resp = await http.get("/api/applications")
    assert resp.status_code == 401


async def test_protected_route_rejects_wrong_token(http):
    resp = await http.get("/api/applications", headers={"Authorization": "Bearer wrong"})
    assert resp.status_code == 401


async def test_protected_route_accepts_correct_token(http):
    resp = await http.get("/api/applications", headers=_auth())
    assert resp.status_code == 200
    assert resp.json() == []


async def test_applications_list_and_detail(http):
    app_id = await _seed_application()

    resp = await http.get("/api/applications", headers=_auth())
    assert resp.status_code == 200
    assert len(resp.json()) == 1

    resp = await http.get(f"/api/applications/{app_id}", headers=_auth())
    assert resp.status_code == 200
    assert resp.json()["company"] == "Acme"

    resp = await http.get("/api/applications/999", headers=_auth())
    assert resp.status_code == 404


async def test_analytics_summary_route(http):
    await _seed_application()

    resp = await http.get("/api/analytics/summary", headers=_auth())
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


async def test_missing_api_key_fails_closed(http):
    from autoapply.config import settings as aa_settings

    original = aa_settings.api_key
    aa_settings.api_key = ""
    try:
        resp = await http.get("/api/applications", headers=_auth())
        assert resp.status_code == 503
    finally:
        aa_settings.api_key = original
