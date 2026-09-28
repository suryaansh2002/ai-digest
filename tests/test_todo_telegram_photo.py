"""Tests for todo_bot/telegram.py's send_photo — added for autoapply's
failure-screenshot notifications (see autoapply/bot_loop.py's
_capture_failure_screenshot). Routed through the to-do bot, not the digest
bot — corrected 2026-09-26; see CLAUDE.md's "Planned: AutoApply merge"
section for why.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import todo_bot.telegram as telegram


def _fake_async_client(response):
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post = AsyncMock(return_value=response)
    return client


async def test_send_photo_success():
    response = SimpleNamespace(json=lambda: {"ok": True})
    with patch.object(telegram.httpx, "AsyncClient", return_value=_fake_async_client(response)) as ctor:
        ok = await telegram.send_photo(12345, b"fake-png-bytes", caption="oops")

    assert ok is True
    _, kwargs = ctor.return_value.post.call_args
    assert kwargs["data"]["chat_id"] == 12345
    assert kwargs["data"]["caption"] == "oops"
    assert kwargs["files"]["photo"][2] == "image/png"


async def test_send_photo_truncates_long_caption():
    response = SimpleNamespace(json=lambda: {"ok": True})
    long_caption = "x" * 2000
    with patch.object(telegram.httpx, "AsyncClient", return_value=_fake_async_client(response)) as ctor:
        await telegram.send_photo(12345, b"png", caption=long_caption)

    _, kwargs = ctor.return_value.post.call_args
    assert len(kwargs["data"]["caption"]) == 1024


async def test_send_photo_no_caption_omits_field():
    response = SimpleNamespace(json=lambda: {"ok": True})
    with patch.object(telegram.httpx, "AsyncClient", return_value=_fake_async_client(response)) as ctor:
        await telegram.send_photo(12345, b"png")

    _, kwargs = ctor.return_value.post.call_args
    assert "caption" not in kwargs["data"]


async def test_send_photo_telegram_error_returns_false():
    response = SimpleNamespace(json=lambda: {"ok": False, "description": "chat not found"})
    with patch.object(telegram.httpx, "AsyncClient", return_value=_fake_async_client(response)):
        ok = await telegram.send_photo(12345, b"png")
    assert ok is False


async def test_send_photo_network_error_returns_false():
    client = AsyncMock()
    client.__aenter__.side_effect = RuntimeError("network down")
    with patch.object(telegram.httpx, "AsyncClient", return_value=client):
        ok = await telegram.send_photo(12345, b"png")
    assert ok is False


async def test_send_document_success():
    """Used by autoapply's review prompt to attach the generated resume PDF."""
    response = SimpleNamespace(json=lambda: {"ok": True})
    with patch.object(telegram.httpx, "AsyncClient", return_value=_fake_async_client(response)) as ctor:
        ok = await telegram.send_document(12345, b"%PDF-1", "resume.pdf", caption="Resume for X")

    assert ok is True
    url = ctor.return_value.post.call_args.args[0]
    _, kwargs = ctor.return_value.post.call_args
    assert url.endswith("/sendDocument")
    assert kwargs["data"] == {"chat_id": 12345, "caption": "Resume for X"}
    assert kwargs["files"]["document"] == ("resume.pdf", b"%PDF-1", "application/pdf")


async def test_send_document_telegram_error_returns_false():
    response = SimpleNamespace(json=lambda: {"ok": False, "description": "file too big"})
    with patch.object(telegram.httpx, "AsyncClient", return_value=_fake_async_client(response)):
        assert await telegram.send_document(12345, b"x", "r.pdf") is False
