"""Hermetic tests for the weekly orchestrator's pure helpers (no DB, no network). The
DB/LLM-driven paths (targeting, generate→QA→deliver) are verified against the dev DB +
admin-only preview separately."""
from app.reports import weekly_run as W


def test_bare_email_plain():
    assert W._bare_email("you@gmail.com") == "you@gmail.com"


def test_bare_email_with_display_name():
    assert W._bare_email("Suryaansh <you@gmail.com>") == "you@gmail.com"


def test_bare_email_none():
    assert W._bare_email(None) is None
    assert W._bare_email("") is None


def test_admin_chat_id_parses_int(monkeypatch):
    monkeypatch.setattr(W.settings, "telegram_chat_id", "8627097278")
    assert W._admin_chat_id() == 8627097278
    monkeypatch.setattr(W.settings, "telegram_chat_id", None)
    assert W._admin_chat_id() is None
    monkeypatch.setattr(W.settings, "telegram_chat_id", "not-an-int")
    assert W._admin_chat_id() is None


def test_qa_summary_reports_failed_layers():
    qa = {
        "content": {"ok": False, "issues": ["too short (10 words < 250)"]},
        "grounding": {"ok": False, "unsupported": [{"claim": "x"}, {"claim": "y"}]},
        "rubric": {"ok": True, "scores": {}},
    }
    s = W._qa_summary(qa)
    assert "content:" in s and "grounding: 2 unsupported" in s
    assert "rubric:" not in s   # rubric passed -> not listed


def test_qa_summary_all_ok():
    qa = {"content": {"ok": True}, "grounding": {"ok": True}, "rubric": {"ok": True}}
    assert W._qa_summary(qa) == "failed"   # no specific layer flagged -> generic
