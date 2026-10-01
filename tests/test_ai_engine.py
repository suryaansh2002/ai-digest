"""Unit tests for autoapply/ai_engine.py's provider dispatch, request shape,
retry/backoff, and error classification. All HTTP calls are mocked — no
network, no real API key needed. See test_autoapply_ai_engine_live.py for a
real Groq smoke test (skipped unless GROQ_API_KEY is set).
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from autoapply import ai_engine


class FakeConfig:
    def __init__(self, provider, api_key, model=""):
        self.provider = provider
        self.api_key = api_key
        self.model = model


def _resp(status_code=200, json_data=None, text=""):
    return SimpleNamespace(status_code=status_code, json=lambda: json_data or {}, text=text)


def test_check_ai_available():
    assert ai_engine.check_ai_available(None) is False
    assert ai_engine.check_ai_available(FakeConfig("groq", "")) is False
    assert ai_engine.check_ai_available(FakeConfig("groq", "sk-x")) is True


def test_groq_uses_openai_compatible_shape_and_default_model():
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None, params=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _resp(200, {"choices": [{"message": {"content": " Hello "}}]})

    with patch.object(ai_engine.requests, "post", side_effect=fake_post):
        result = ai_engine.invoke_llm("hi", FakeConfig("groq", "sk-x"))

    assert result == "Hello"
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-x"
    assert captured["json"]["model"] == "openai/gpt-oss-120b"  # DEFAULT_MODELS fallback


def test_groq_respects_explicit_model_override():
    with patch.object(
        ai_engine.requests, "post",
        return_value=_resp(200, {"choices": [{"message": {"content": "x"}}]}),
    ) as mock_post:
        ai_engine.invoke_llm("hi", FakeConfig("groq", "sk-x", model="llama-3.1-8b-instant"))
    assert mock_post.call_args.kwargs["json"]["model"] == "llama-3.1-8b-instant"


def test_anthropic_request_shape():
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured.update(url=url, headers=headers, json=json)
        return _resp(200, {"content": [{"text": "resume text"}]})

    with patch.object(ai_engine.requests, "post", side_effect=fake_post):
        result = ai_engine.invoke_llm("hi", FakeConfig("anthropic", "sk-ant"))

    assert result == "resume text"
    assert captured["headers"]["x-api-key"] == "sk-ant"
    assert captured["json"]["model"] == "claude-sonnet-4-20250514"


def test_google_request_shape():
    def fake_post(url, params=None, headers=None, json=None, timeout=None):
        assert params == {"key": "sk-g"}
        assert "gemini-2.0-flash" in url
        return _resp(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})

    with patch.object(ai_engine.requests, "post", side_effect=fake_post):
        result = ai_engine.invoke_llm("hi", FakeConfig("google", "sk-g"))
    assert result == "ok"


def test_no_api_key_raises_without_network_call():
    with patch.object(ai_engine.requests, "post") as mock_post:
        with pytest.raises(RuntimeError, match="No AI provider configured"):
            ai_engine.invoke_llm("hi", FakeConfig("groq", ""))
    mock_post.assert_not_called()


def test_unsupported_provider_raises():
    with pytest.raises(RuntimeError, match="Unsupported LLM provider"):
        ai_engine.invoke_llm("hi", FakeConfig("cohere", "sk-x"))


def test_auth_error_does_not_retry():
    call_count = 0

    def fake_post(*a, **k):
        nonlocal call_count
        call_count += 1
        return _resp(401, {"error": {"message": "invalid api key"}})

    with patch.object(ai_engine.requests, "post", side_effect=fake_post):
        with pytest.raises(RuntimeError, match=r"\(401\)"):
            ai_engine.invoke_llm("hi", FakeConfig("groq", "bad-key"))
    assert call_count == 1  # no retries on auth errors


def test_rate_limit_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr(ai_engine.time, "sleep", lambda *_: None)  # skip real backoff delay
    responses = [
        _resp(429, {"error": {"message": "rate limited"}}),
        _resp(200, {"choices": [{"message": {"content": "ok after retry"}}]}),
    ]

    def fake_post(*a, **k):
        return responses.pop(0)

    with patch.object(ai_engine.requests, "post", side_effect=fake_post):
        result = ai_engine.invoke_llm("hi", FakeConfig("groq", "sk-x"))
    assert result == "ok after retry"


def test_validate_api_key_returns_false_on_failure():
    with patch.object(
        ai_engine.requests, "post",
        return_value=_resp(401, {"error": {"message": "bad key"}}),
    ):
        assert ai_engine.validate_api_key("groq", "bad-key") is False


def test_validate_api_key_returns_true_on_success():
    with patch.object(
        ai_engine.requests, "post",
        return_value=_resp(200, {"choices": [{"message": {"content": "OK"}}]}),
    ):
        assert ai_engine.validate_api_key("groq", "sk-x") is True
