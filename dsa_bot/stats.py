"""Metric computations for /stats and /progress.

The core functions are **pure** (operate on plain Python data) so they are trivially
unit-testable. ``compute_user_stats`` / ``compute_progress`` wire them to MongoDB.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable

from motor.motor_asyncio import AsyncIOMotorDatabase

from . import db as dbmod
from .config import SGT, sgt_date

DIFFICULTIES = ("Easy", "Medium", "Hard", "Unknown")


# --- pure helpers ---

def compute_streak(done_dates: Iterable[date], today: date) -> int:
    """Consecutive SGT days with >=1 completion, ending today or (if nothing yet
    today) yesterday. Returns 0 if the most recent activity is older than that."""
    days = set(done_dates)
    if not days:
        return 0
    if today in days:
        cur = today
    elif (today - timedelta(days=1)) in days:
        cur = today - timedelta(days=1)
    else:
        return 0
    n = 0
    while cur in days:
        n += 1
        cur -= timedelta(days=1)
    return n


def count_by_difficulty(difficulties: Iterable[str]) -> dict[str, int]:
    counts = {d: 0 for d in DIFFICULTIES}
    for d in difficulties:
        key = d if d in counts else "Unknown"
        counts[key] += 1
    return counts


def count_by_topic(tag_lists: Iterable[Iterable[str]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for tags in tag_lists:
        for tag in tags or []:
            counts[tag] = counts.get(tag, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def completion_rate(pairs: Iterable[tuple[int, int]]) -> float:
    """pairs: (assigned, done) per day. Returns done_total / assigned_total."""
    assigned_total = 0
    done_total = 0
    for assigned, done in pairs:
        assigned_total += assigned
        done_total += done
    if assigned_total == 0:
        return 0.0
    return done_total / assigned_total


def assignment_counts(assignment: dict[str, Any]) -> tuple[int, int]:
    """(assigned, done) for one daily_assignments doc: POTD + recommended."""
    assigned = 1 + len(assignment.get("recommended", []))
    done = (1 if assignment.get("potd_done") else 0) + len(
        assignment.get("recommended_done", [])
    )
    return assigned, done


# --- DB aggregators ---

async def global_used_qids(db: AsyncIOMotorDatabase) -> set:
    """Every bank id ever picked as a shared daily recommendation (across all days).

    These are excluded from future global draws so the daily pick never repeats.
    """
    used: set = set()
    async for d in dbmod.daily_global(db).find({}, {"recommended": 1}):
        used.update(d.get("recommended", []))
    return used

async def compute_user_stats(
    db: AsyncIOMotorDatabase, user_id: int, today: date | None = None
) -> dict[str, Any]:
    today = today or sgt_date()

    progress_docs = await dbmod.progress(db).find({"user_id": user_id}).to_list(None)
    done_qids = [p["question_id"] for p in progress_docs]

    # Join completed questions to read difficulty/topic/sheet.
    done_questions = (
        await dbmod.questions(db).find({"_id": {"$in": done_qids}}).to_list(None)
        if done_qids
        else []
    )

    total_sheet1 = await dbmod.questions(db).count_documents({"sheet": 1})
    done_sheet1 = sum(1 for q in done_questions if q.get("sheet") == 1)

    done_dates = [
        sgt_date(p["completed_at"]) for p in progress_docs if p.get("completed_at")
    ]

    assignments = await dbmod.daily_assignments(db).find({"user_id": user_id}).to_list(None)
    potd_solved = sum(1 for a in assignments if a.get("potd_done"))
    rate = completion_rate(assignment_counts(a) for a in assignments)

    return {
        "total_done": len(done_qids),
        "by_difficulty": count_by_difficulty(q.get("difficulty", "Unknown") for q in done_questions),
        "by_topic": count_by_topic(q.get("topic_tags", []) for q in done_questions),
        "current_streak": compute_streak(done_dates, today),
        "sheet1_total": total_sheet1,
        "sheet1_done": done_sheet1,
        "sheet1_pct": (done_sheet1 / total_sheet1) if total_sheet1 else 0.0,
        "daily_completion_rate": rate,
        "potd_solved": potd_solved,
    }


async def compute_progress(db: AsyncIOMotorDatabase, user_id: int) -> dict[str, Any]:
    """Sheet-1/sheet-2 done/total and which sheet is currently being drawn from."""
    progress_docs = await dbmod.progress(db).find({"user_id": user_id}).to_list(None)
    done_qids = [p["question_id"] for p in progress_docs]
    done_questions = (
        await dbmod.questions(db).find({"_id": {"$in": done_qids}}).to_list(None)
        if done_qids
        else []
    )

    s1_total = await dbmod.questions(db).count_documents({"sheet": 1})
    s2_total = await dbmod.questions(db).count_documents({"sheet": 2})
    s1_done = sum(1 for q in done_questions if q.get("sheet") == 1)
    s2_done = sum(1 for q in done_questions if q.get("sheet") == 2)

    # "Currently drawing from": while the shared pool has questions it's a global
    # cursor (sheet 1 until every sheet-1 question has been picked, then sheet 2).
    # Once the shared pool is exhausted we fall back to this user's own backlog,
    # again sheet-1 first.
    used = await global_used_qids(db)
    used_list = list(used)
    s1_global_remaining = await dbmod.questions(db).count_documents(
        {"sheet": 1, "_id": {"$nin": used_list}}
    )
    if s1_global_remaining > 0:
        current = 1
    else:
        s2_global_remaining = await dbmod.questions(db).count_documents(
            {"sheet": 2, "_id": {"$nin": used_list}}
        )
        if s2_global_remaining > 0:
            current = 2
        else:  # shared pool drained -> per-user backlog, sheet-1 first
            current = 1 if s1_done < s1_total else 2
    return {
        "sheet1_done": s1_done,
        "sheet1_total": s1_total,
        "sheet2_done": s2_done,
        "sheet2_total": s2_total,
        "current_sheet": current,
    }
