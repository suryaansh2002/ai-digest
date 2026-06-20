"""Manually broadcast today's set to all active users (a manual morning trigger).

Re-resolves today's POTD via ``ensure_assignment``, which self-heals a POTD that was
frozen before LeetCode's daily rolled over. Bank (non-POTD) questions are left exactly
as they were; only a stale POTD is corrected. Refuses to run without ``--yes`` because
it messages real users.

Usage:
    python -m scripts.send_today --yes            # plain re-send of today's set
    python -m scripts.send_today --yes --note      # prepend a "POTD corrected" notice
"""
from __future__ import annotations

import asyncio
import sys
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from dsa_bot import db as dbmod, handlers, leetcode
from dsa_bot import telegram as tg

NOTE = (
    "🔄 <b>Update — today's Problem of the Day was corrected.</b>\n"
    "Here's your updated set (your other 2 questions are unchanged):\n\n"
)


async def send_today(db: AsyncIOMotorDatabase, *, note: str = "", preview: bool = False) -> dict[str, Any]:
    potd = await leetcode.get_potd(force=True)
    sent = failed = 0
    async for user in dbmod.users(db).find({"status": "active"}):
        try:
            assignment = await handlers.ensure_assignment(db, user["_id"], potd)
            text, kb = await handlers.render_assignment(db, assignment)
            print(f"\n--- user {user['_id']} (chat {user.get('chat_id')}) ---\n{note + text}")
            if not preview:
                await tg.send_long(user["chat_id"], note + text, kb)
                sent += 1
        except Exception as exc:  # never let one user break the batch
            failed += 1
            print(f"  ! user {user.get('_id')}: {exc}")
    return {"potd": potd.get("slug"), "potd_date": potd.get("date"), "sent": sent, "failed": failed}


async def _main(note: str, preview: bool) -> None:
    db = await dbmod.init_db()
    try:
        summary = await send_today(db, note=note, preview=preview)
    finally:
        await tg.close_client()
        await dbmod.close_db()
    verb = "Would send" if preview else "Sent"
    print(
        f"\n{verb} today's set (POTD={summary['potd']}, date={summary['potd_date']}) "
        f"to {summary['sent']} users ({summary['failed']} failed)."
    )


if __name__ == "__main__":
    if "--yes" not in sys.argv and "--preview" not in sys.argv:
        print(
            "Refusing to run without --yes (this messages all active users).\n"
            "    python -m scripts.send_today --yes [--note]\n"
            "    python -m scripts.send_today --preview   # render only, no send"
        )
        raise SystemExit(1)
    asyncio.run(_main(NOTE if "--note" in sys.argv else "", "--preview" in sys.argv))
