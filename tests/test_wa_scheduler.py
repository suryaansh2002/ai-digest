"""WhatsApp scheduler API: auth fails closed, input validation, cancel semantics.
The store is stubbed — no Mongo, no WhatsApp."""
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from wa_scheduler import main as wa, store
from wa_scheduler.config import settings

KEY = "test-wa-key"
H = {"x-api-key": KEY}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "api_key", KEY)
    monkeypatch.setattr(settings, "enabled", True)
    inserted = []

    def fake_insert(doc):
        doc = {**doc, "_id": ObjectId(), "status": "pending", "created_at": store.utcnow()}
        inserted.append(doc)
        return doc

    monkeypatch.setattr(store, "insert_message", fake_insert)
    monkeypatch.setattr(store, "session_exists", lambda: True)
    monkeypatch.setattr(store, "session_state", lambda: {})
    c = TestClient(wa.app)
    c.inserted = inserted
    return c


def _future(hours=2):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def test_fails_closed_without_key(client, monkeypatch):
    monkeypatch.setattr(settings, "api_key", "")
    r = client.post("/messages", json={"to": "+6591234567", "text": "hi", "send_at": _future()}, headers=H)
    assert r.status_code == 503
    assert client.inserted == []


def test_wrong_key(client):
    r = client.post("/messages", json={"to": "+6591234567", "text": "hi", "send_at": _future()},
                    headers={"x-api-key": "nope"})
    assert r.status_code == 401


@pytest.mark.parametrize("raw,expected", [
    ("+65 9123 4567", "6591234567"),
    ("0065-9123-4567", "6591234567"),
    ("+91 (98765) 43210", "919876543210"),
])
def test_number_normalized(client, raw, expected):
    r = client.post("/messages", json={"to": raw, "text": "hi", "send_at": _future()}, headers=H)
    assert r.status_code == 201, r.text
    assert client.inserted[-1]["to"] == expected
    assert r.json()["warnings"] == []


@pytest.mark.parametrize("raw", ["91234567x", "123", "+0 123456789"])
def test_bad_number_rejected(client, raw):
    r = client.post("/messages", json={"to": raw, "text": "hi", "send_at": _future()}, headers=H)
    assert r.status_code == 422


def test_naive_time_rejected(client):
    r = client.post("/messages", json={"to": "+6591234567", "text": "hi",
                                       "send_at": "2099-01-01T09:00:00"}, headers=H)
    assert r.status_code == 422
    assert "offset" in r.text


def test_past_time_rejected(client):
    r = client.post("/messages", json={"to": "+6591234567", "text": "hi",
                                       "send_at": _future(hours=-1)}, headers=H)
    assert r.status_code == 422


def test_stored_in_utc_and_echoed_locally(client):
    r = client.post("/messages", json={"to": "+6591234567", "text": "hi",
                                       "send_at": "2099-01-01T18:00:00+08:00"}, headers=H)
    assert r.status_code == 201
    assert client.inserted[-1]["send_at"] == datetime(2099, 1, 1, 10, 0, tzinfo=timezone.utc)
    assert r.json()["send_at_local"].startswith("2099-01-01T18:00:00")


def test_unpaired_warns_but_accepts(client, monkeypatch):
    monkeypatch.setattr(store, "session_exists", lambda: False)
    r = client.post("/messages", json={"to": "+6591234567", "text": "hi", "send_at": _future()}, headers=H)
    assert r.status_code == 201
    assert any("not paired" in w for w in r.json()["warnings"])


def test_cancel_non_pending_is_409(client, monkeypatch):
    oid = ObjectId()
    monkeypatch.setattr(store, "cancel_message", lambda _id: None)
    monkeypatch.setattr(store, "get_message", lambda _id: {"_id": oid, "status": "sent"})
    r = client.delete(f"/messages/{oid}", headers=H)
    assert r.status_code == 409
    assert "already sent" in r.text


def test_cancel_unknown_is_404(client, monkeypatch):
    monkeypatch.setattr(store, "cancel_message", lambda _id: None)
    monkeypatch.setattr(store, "get_message", lambda _id: None)
    assert client.delete(f"/messages/{ObjectId()}", headers=H).status_code == 404
    assert client.delete("/messages/not-an-id", headers=H).status_code == 404
