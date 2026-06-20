"""Groq Whisper transcription: audio bytes -> text."""
from __future__ import annotations

import logging

from groq import AsyncGroq

from todo_bot.config import settings

log = logging.getLogger(__name__)

_client: AsyncGroq | None = None


def _groq() -> AsyncGroq:
    global _client
    if _client is None:
        _client = AsyncGroq(api_key=settings.groq_api_key)
    return _client


async def transcribe(audio: bytes, filename: str = "voice.ogg") -> str:
    """Transcribe OGG/Opus (or other Groq-accepted) audio to plain text.

    Raises on API failure so the caller can ask the user to resend.
    """
    resp = await _groq().audio.transcriptions.create(
        file=(filename, audio),
        model=settings.groq_transcribe_model,
        response_format="text",
    )
    # With response_format="text" the SDK returns a plain string.
    text = resp if isinstance(resp, str) else getattr(resp, "text", "")
    return (text or "").strip()
