"""Hermetic tests for the runtime billing flag (cache logic only; no DB)."""
from app.users import runtime_flags as rf


def _reset():
    rf._CACHE["billing_enabled"] = None


def test_billing_falls_back_to_config(monkeypatch):
    _reset()
    monkeypatch.setattr(rf.settings, "billing_enabled", False)
    assert rf.billing_enabled() is False
    monkeypatch.setattr(rf.settings, "billing_enabled", True)
    assert rf.billing_enabled() is True
    _reset()


def test_override_beats_config(monkeypatch):
    monkeypatch.setattr(rf.settings, "billing_enabled", False)
    rf._CACHE["billing_enabled"] = True
    assert rf.billing_enabled() is True
    rf._CACHE["billing_enabled"] = False
    assert rf.billing_enabled() is False
    _reset()


def test_current_flags_shape(monkeypatch):
    _reset()
    monkeypatch.setattr(rf.settings, "billing_enabled", False)
    f = rf.current_flags()["billing_enabled"]
    assert f == {"effective": False, "override": None, "config_default": False}
