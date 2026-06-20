"""Load the finalized question bank into the ``questions`` collection.

The file (``data/dsa_questions.json``) is already final: 394 unique, all-LeetCode
questions, deduped across sheets with ``sheet`` set. This script does NOT parse
spreadsheets, match titles, or dedupe — it idempotently upserts each record keyed
on ``leetcode_slug``. Running it twice yields exactly the same counts.

Usage:
    python -m scripts.ingest [path]          # default: data/dsa_questions.json
"""
from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from dsa_bot import db as dbmod

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "dsa_questions.json"

# Fields carried straight from the file into the questions collection. We keep the
# extra provenance fields (origin/original_*/section/in_sheets) as-is; we never
# mutate `sheet`. `created_at` is set only on first insert.
_IMMUTABLE_ON_REINGEST = {"_id", "created_at"}


def load_records(path: str | Path) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON array of question records")
    return data


def _filter_and_update(record: dict[str, Any], now: datetime) -> tuple[dict, dict]:
    slug = record.get("leetcode_slug")
    if not slug:
        raise ValueError(
            f"Record missing leetcode_slug (upsert key): {record.get('title')!r}"
        )
    set_fields = {k: v for k, v in record.items() if k not in _IMMUTABLE_ON_REINGEST}
    return (
        {"leetcode_slug": slug},
        {"$set": set_fields, "$setOnInsert": {"created_at": now}},
    )


async def ingest_questions(
    db: AsyncIOMotorDatabase, path: str | Path = DEFAULT_PATH
) -> dict[str, Any]:
    """Idempotent-upsert every record. Returns a summary of the resulting state."""
    await dbmod.ensure_indexes(db)
    records = load_records(path)
    now = datetime.now(timezone.utc)

    upserted = modified = matched = 0
    for record in records:
        flt, update = _filter_and_update(record, now)
        result = await dbmod.questions(db).update_one(flt, update, upsert=True)
        if result.upserted_id is not None:
            upserted += 1
        else:
            matched += result.matched_count
            modified += result.modified_count

    total = await dbmod.questions(db).count_documents({})
    sheet1 = await dbmod.questions(db).count_documents({"sheet": 1})
    sheet2 = await dbmod.questions(db).count_documents({"sheet": 2})
    return {
        "file_records": len(records),
        "upserted": upserted,
        "modified": modified,
        "matched": matched,
        "total_in_db": total,
        "sheet1_in_db": sheet1,
        "sheet2_in_db": sheet2,
    }


async def _main(path: str | Path) -> None:
    db = await dbmod.init_db()
    try:
        summary = await ingest_questions(db, path)
    finally:
        await dbmod.close_db()
    print("Ingestion complete:")
    for k, v in summary.items():
        print(f"  {k:>14}: {v}")
    if summary["total_in_db"] != summary["file_records"]:
        print(
            f"  WARNING: DB total ({summary['total_in_db']}) != file records "
            f"({summary['file_records']}). Investigate before relying on the bank."
        )


if __name__ == "__main__":
    arg_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH
    asyncio.run(_main(arg_path))
