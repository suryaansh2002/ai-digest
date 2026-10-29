from fastapi.testclient import TestClient

from pocket_home.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_me_requires_token():
    assert client.get("/v1/me").status_code == 401


def test_cors_blocks_unknown_origin():
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
