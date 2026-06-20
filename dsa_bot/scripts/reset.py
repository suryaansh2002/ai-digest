"""Reset per-user state so the shared-question rotation starts fresh from scratch.

Clears the three "history" collections:
  * ``daily_assignments`` — each user's per-day set
  * ``daily_global``      — the shared daily picks (clearing this refills the global
                            pool, so the rotation restarts at sheet-1 #1)
  * ``progress``          — every completion (streaks/marked-done history)

KEEPS the question bank (``questions``), the registered users (``users``, so we keep
sending to them), and the scheduler's jobs (``apscheduler_jobs``).

Destructive and irreversible — refuses to run without ``--yes``.

Usage:
    python -m scripts.reset --yes
"""
from __future__ import annotations

import asyncio
import sys
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from dsa_bot import db as dbmod

CLEARED = ("daily_assignments", "daily_global", "progress")
PRESERVED = ("questions", "users", "apscheduler_jobs")


async def reset_state(db: AsyncIOMotorDatabase) -> dict[str, Any]:
    """Delete all docs in the history collections; report what was cleared/kept."""
    summary: dict[str, Any] = {"cleared": {}, "preserved": {}}
    for name in CLEARED:
        before = await db[name].count_documents({})
        result = await db[name].delete_many({})
        summary["cleared"][name] = {"before": before, "deleted": result.deleted_count}
    for name in PRESERVED:
        summary["preserved"][name] = await db[name].count_documents({})
    return summary


async def _main() -> None:
    db = await dbmod.init_db()
    try:
        summary = await reset_state(db)
    finally:
        await dbmod.close_db()
    print("Reset complete — cleared:")
    for name, info in summary["cleared"].items():
        print(f"  {name:>18}: deleted {info['deleted']} (was {info['before']})")
    print("Preserved (untouched):")
    for name, count in summary["preserved"].items():
        print(f"  {name:>18}: {count} docs")
    print(
        "\nDone. The next morning send (or any user's /today) will draw a fresh shared "
        "set starting from sheet-1 #1 for everyone."
    )


if __name__ == "__main__":
    if "--yes" not in sys.argv:
        print(
            "Refusing to run without --yes.\n"
            "This permanently deletes daily_assignments, daily_global, and progress "
            "(all completions/streaks). Re-run as:\n"
            "    python -m scripts.reset --yes"
        )
        raise SystemExit(1)
    asyncio.run(_main())
