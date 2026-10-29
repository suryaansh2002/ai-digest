"""Pocket Home is mounted at /pocket and must fail closed until configured, without disturbing the rest.

TestClient is NOT used as a context manager, so the app's lifespan (Mongo, Telegram, schedulers) never runs."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_mounted_and_healthy():
    r = client.get("/pocket/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert client.get("/health").json()["ok"] is True  # the digest's own /health is untouched


def test_secret_endpoints_fail_closed():
    for path in ("/pocket/v1/jobs/daily-reminder", "/pocket/v1/hooks/quest-posted"):
        assert client.post(path, json={}).status_code == 401
    assert client.post("/pocket/v1/push/subscribe", json={}).status_code in (401, 422)


def test_cors_only_for_allowed_origins():
    r = client.get("/pocket/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
