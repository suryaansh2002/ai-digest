"""Groq cost tracking and Telegram update de-duplication.

Every Groq call (Whisper transcription + LLM intent parsing) is logged to the
`usage` collection with its billable units and an estimated USD cost, so totals
can be reported per user and overall. Pricing comes from config (env-overridable).

The `processed_updates` collection backs idempotent webhook handling: each
Telegram `update_id` is recorded once; retries are detected and skipped.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from pymongo.errors import DuplicateKeyError

from todo_bot.config import settings
from todo_bot.db import processed_updates_col, usage_col

log = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Cost math
# --------------------------------------------------------------------------- #

def llm_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return (
        prompt_tokens / 1_000_000 * settings.groq_llm_usd_per_1m_input
        + completion_tokens / 1_000_000 * settings.groq_llm_usd_per_1m_output
    )


def transcription_cost(audio_seconds: float) -> float:
    return audio_seconds / 3600.0 * settings.groq_whisper_usd_per_hour


# --------------------------------------------------------------------------- #
# Recording
# --------------------------------------------------------------------------- #

async def record_llm(user_id: Optional[int], prompt_tokens: int, completion_tokens: int) -> float:
    cost = llm_cost(prompt_tokens, completion_tokens)
    await usage_col().insert_one(
        {
            "user_id": user_id,
            "kind": "llm",
            "model": settings.groq_llm_model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cost_usd": cost,
            "ts": _now(),
        }
    )
    log.info(
        "LLM usage user=%s in=%d out=%d cost=$%.6f",
        user_id, prompt_tokens, completion_tokens, cost,
    )
    return cost


async def record_transcription(user_id: Optional[int], audio_seconds: float) -> float:
    cost = transcription_cost(audio_seconds)
    await usage_col().insert_one(
        {
            "user_id": user_id,
            "kind": "transcription",
            "model": settings.groq_transcribe_model,
            "audio_seconds": audio_seconds,
            "cost_usd": cost,
            "ts": _now(),
        }
    )
    log.info("Transcription usage user=%s sec=%.1f cost=$%.6f", user_id, audio_seconds, cost)
    return cost


# --------------------------------------------------------------------------- #
# Aggregation
# --------------------------------------------------------------------------- #

async def totals(user_id: Optional[int] = None, since: Optional[datetime] = None) -> dict[str, Any]:
    """Aggregate cost/usage. Filter by user and/or a start timestamp."""
    match: dict[str, Any] = {}
    if user_id is not None:
        match["user_id"] = user_id
    if since is not None:
        match["ts"] = {"$gte": since}

    pipeline: list[dict[str, Any]] = []
    if match:
        pipeline.append({"$match": match})
    pipeline.append(
        {
            "$group": {
                "_id": "$kind",
                "cost_usd": {"$sum": "$cost_usd"},
                "count": {"$sum": 1},
                "tokens": {"$sum": {"$ifNull": ["$total_tokens", 0]}},
                "audio_seconds": {"$sum": {"$ifNull": ["$audio_seconds", 0]}},
            }
        }
    )

    rows = await usage_col().aggregate(pipeline).to_list(length=None)
    by_kind = {r["_id"]: r for r in rows}
    llm = by_kind.get("llm", {})
    tr = by_kind.get("transcription", {})
    return {
        "total_cost_usd": sum(r.get("cost_usd", 0.0) for r in rows),
        "llm": {
            "cost_usd": llm.get("cost_usd", 0.0),
            "calls": llm.get("count", 0),
            "tokens": llm.get("tokens", 0),
        },
        "transcription": {
            "cost_usd": tr.get("cost_usd", 0.0),
            "calls": tr.get("count", 0),
            "audio_seconds": tr.get("audio_seconds", 0.0),
        },
    }


def render_cost(all_time: dict[str, Any], today: dict[str, Any]) -> str:
    """Human-friendly cost summary for the /cost command."""
    return (
        "💰 Groq usage (estimated)\n\n"
        f"Today: ${today['total_cost_usd']:.4f}\n"
        f"All-time: ${all_time['total_cost_usd']:.4f}\n\n"
        f"LLM: {all_time['llm']['calls']} calls, "
        f"{all_time['llm']['tokens']:,} tokens — ${all_time['llm']['cost_usd']:.4f}\n"
        f"Whisper: {all_time['transcription']['calls']} clips, "
        f"{all_time['transcription']['audio_seconds']:.0f}s audio — "
        f"${all_time['transcription']['cost_usd']:.4f}"
    )


# --------------------------------------------------------------------------- #
# Update de-duplication (idempotent webhook)
# --------------------------------------------------------------------------- #

async def mark_update_processed(update_id: int) -> bool:
    """Record an update_id. Returns True if newly seen (process it), False if a
    duplicate/retry (skip it). Atomic via the unique index on `update_id`.
    """
    try:
        await processed_updates_col().insert_one(
            {"update_id": update_id, "created_at": _now()}
        )
        return True
    except DuplicateKeyError:
        return False
