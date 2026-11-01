from fastapi.testclient import TestClient


def test_health(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_me_requires_token(client: TestClient):
    assert client.get("/v1/me").status_code == 401


def test_cors_blocks_unknown_origin(client: TestClient):
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
