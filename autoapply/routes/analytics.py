"""Analytics and feed event routes — FastAPI port of the forked AutoApply's
routes/analytics.py (Flask blueprint). Pure reads off autoapply/db.py, so
this needed no core/bot dependency to port, unlike most other blueprints
(see docs/decisions.md's "Planned: AutoApply merge" status section).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from autoapply import db as aa_db
from autoapply.deps import require_api_key

router = APIRouter(dependencies=[Depends(require_api_key)])


@router.get("/api/analytics/enhanced")
async def analytics_enhanced(days: int = Query(default=30)):
    if days < 0:
        days = 30
    elif days > 3650:
        days = 3650
    return await aa_db.get_enhanced_analytics(days)


@router.get("/api/analytics/summary")
async def analytics_summary():
    return await aa_db.get_analytics_summary()


@router.get("/api/analytics/daily")
async def analytics_daily(days: int = Query(default=30)):
    return await aa_db.get_daily_analytics(days)


@router.get("/api/feed")
async def get_feed_events(limit: int = Query(default=50)):
    events = await aa_db.get_feed_events(limit=limit)
    return [e.model_dump() for e in events]


@router.get("/api/analytics/reuse-stats")
async def reuse_stats():
    """Aggregate KB assembly statistics: total_assemblies, total_entries_used,
    unique_entries_used, interviews_from_kb, avg_effectiveness, top_categories."""
    return await aa_db.get_reuse_stats()
