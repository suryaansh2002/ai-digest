"""Mongo (Motor) data layer for autoapply — replaces the forked AutoApply's
db/database.py (SQLite). Same public method names/signatures as the original
`Database` class wherever possible (now async), so routes/core code ported
later needs minimal rewriting beyond adding `await`. See docs/decisions.md's "Planned:
AutoApply merge" section for why this exists and what it deliberately changes.

Collection layout (own Mongo *database* — see autoapply/config.py — so nothing
here can collide with the digest's or to-do bot's collections):
  counters            — one doc per collection, {_id: name, seq: int}, backs the
                         integer auto-increment ids the original SQLite schema
                         used (kept so `Application.id: int` etc. need no change).
  applications, feed_events, resume_versions, uploaded_documents,
  knowledge_base, roles, resume_presets, kb_usage_log, custom_templates,
  portal_credentials — one collection per original SQLite table, `_id` = the
                         integer id (see `_next_id`).
  config              — single document (_id="app_config") holding the user's
                         AppConfig (profile/search/bot/llm/...). See load_config/
                         save_config.
  watchdog_heartbeat  — single document (_id="heartbeat") the bot loop's tick()
                         writes to; read at boot by the watchdog's crash-on-restart
                         check (Phase 5 — not written to yet by this module).

Timestamps: stored as `datetime` (UTC), but every read converts back to the
original SQLite `"YYYY-MM-DD HH:MM:SS"` string format before returning, since
existing/ported frontend code expects that shape.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from autoapply.config import settings
from autoapply.models import Application, FeedEvent

_client: Optional[AsyncIOMotorClient] = None
_db: Optional[AsyncIOMotorDatabase] = None

TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: Any) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        return dt
    return dt.strftime(TS_FORMAT)


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("autoapply db not initialized — call connect() first.")
    return _db


def _col(name: str) -> AsyncIOMotorCollection:
    return get_db()[name]


async def connect() -> None:
    """Open the Motor client and ensure indexes. Idempotent.

    Explicit timeouts because Motor's `socketTimeoutMS` is unbounded by
    default: a connection gone stale at the TCP level (laptop sleep/wake, wifi
    drop) could otherwise block a query indefinitely. Defensive, paired with
    bot_loop's CALL_ASYNC_TIMEOUT_SECONDS — not the cause of any observed hang
    (see docs/decisions.md's review-gate note)."""
    global _client, _db
    if _client is not None:
        return
    _client = AsyncIOMotorClient(
        settings.effective_mongo_url,
        serverSelectionTimeoutMS=10_000,
        connectTimeoutMS=10_000,
        socketTimeoutMS=20_000,
    )
    _db = _client[settings.effective_mongo_db]
    await init_indexes()


async def close() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


async def init_indexes() -> None:
    db = get_db()
    await db["applications"].create_index(
        [("external_id", ASCENDING), ("platform", ASCENDING)], unique=True
    )
    await db["applications"].create_index("status")
    await db["applications"].create_index("applied_at")
    await db["applications"].create_index("review_token", sparse=True)
    await db["screening_questions"].create_index("key")
    await db["screening_questions"].create_index("prompt_message_id", sparse=True)
    await db["resume_versions"].create_index("application_id")
    await db["resume_versions"].create_index("created_at")
    await db["knowledge_base"].create_index(
        [("category", ASCENDING), ("text", ASCENDING)], unique=True
    )
    await db["knowledge_base"].create_index("category")
    await db["knowledge_base"].create_index("is_active")
    await db["kb_usage_log"].create_index("entry_id")
    await db["kb_usage_log"].create_index("application_id")
    await db["roles"].create_index(
        [("title", ASCENDING), ("company", ASCENDING), ("start_date", ASCENDING)],
        unique=True,
    )
    await db["custom_templates"].create_index("name", unique=True)
    await db["portal_credentials"].create_index("domain", unique=True)


async def _next_id(collection: str) -> int:
    """Classic Mongo auto-increment: atomically bump a per-collection counter."""
    doc = await _col("counters").find_one_and_update(
        {"_id": collection},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=True,
    )
    return doc["seq"]


def _out(doc: dict | None, ts_fields: tuple[str, ...] = ()) -> dict | None:
    """Convert a Mongo doc to the original SQLite row shape: `_id` -> `id`,
    datetime fields -> formatted strings."""
    if doc is None:
        return None
    d = dict(doc)
    d["id"] = d.pop("_id")
    for f in ts_fields:
        if f in d:
            d[f] = _fmt(d[f])
    return d


APPLICATION_TS_FIELDS = ("applied_at", "updated_at", "reviewed_at", "submitted_at")
FEED_EVENT_TS_FIELDS = ("created_at",)
RESUME_VERSION_TS_FIELDS = ("created_at",)
KB_TS_FIELDS = ("created_at", "updated_at", "last_used_at")
DOC_TS_FIELDS = ("processed_at", "created_at")
ROLE_TS_FIELDS = ("created_at",)
PRESET_TS_FIELDS = ("created_at", "updated_at")
TEMPLATE_TS_FIELDS = ("created_at", "updated_at")
CREDENTIAL_TS_FIELDS = ("last_login_at", "created_at", "updated_at")


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

async def save_application(
    external_id: str,
    platform: str,
    job_title: str,
    company: str,
    location: str | None,
    salary: str | None,
    apply_url: str,
    match_score: int,
    resume_path: str | None,
    cover_letter_path: str | None,
    cover_letter_text: str | None,
    status: str,
    error_message: str | None,
    description_path: str | None = None,
    extra: dict | None = None,
) -> int:
    now = _now()
    _id = await _next_id("applications")
    await _col("applications").insert_one({
        **(extra or {}),
        "_id": _id,
        "external_id": external_id,
        "platform": platform,
        "job_title": job_title,
        "company": company,
        "location": location,
        "salary": salary,
        "apply_url": apply_url,
        "match_score": match_score,
        "resume_path": resume_path,
        "cover_letter_path": cover_letter_path,
        "cover_letter_text": cover_letter_text,
        "description_path": description_path,
        "status": status,
        "error_message": error_message,
        "applied_at": now,
        "updated_at": now,
        "notes": None,
    })
    return _id


async def update_status(application_id: int, status: str, notes: str | None = None) -> None:
    await _col("applications").update_one(
        {"_id": application_id},
        {"$set": {"status": status, "notes": notes, "updated_at": _now()}},
    )


async def get_all_applications(
    status: str | None = None,
    platform: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Application]:
    query: dict = {}
    if status:
        query["status"] = status
    if platform:
        query["platform"] = platform
    if search:
        query["$or"] = [
            {"job_title": {"$regex": search, "$options": "i"}},
            {"company": {"$regex": search, "$options": "i"}},
        ]
    cursor = (
        _col("applications")
        .find(query)
        .sort("applied_at", DESCENDING)
        .skip(offset)
        .limit(limit)
    )
    return [Application(**_out(doc, APPLICATION_TS_FIELDS)) async for doc in cursor]


async def get_application(application_id: int) -> Application | None:
    doc = await _col("applications").find_one({"_id": application_id})
    if doc is None:
        return None
    return Application(**_out(doc, APPLICATION_TS_FIELDS))


async def exists(external_id: str, platform: str) -> bool:
    doc = await _col("applications").find_one(
        {"external_id": external_id, "platform": platform}, {"_id": 1}
    )
    return doc is not None


# ---------------------------------------------------------------------------
# Review queue (2026-09-28)
#
# A job awaiting the owner's decision is an application doc with status
# "pending_review" and a random `review_token` that its Telegram buttons carry.
# The owner's tap moves it to "approved"/"skipped" (atomically, so a double tap
# or a stale button can't act twice); the bot loop claims "approved" docs one
# at a time ("applying") and records the outcome. Before this, the loop blocked
# on each review in memory — one unanswered prompt stalled it for two days.
#
# Lifecycle: pending_review -> approved -> applying -> applied | unconfirmed
#            | error | manual_required | login_required;  pending_review -> skipped
# ---------------------------------------------------------------------------

REVIEW_DECISIONS = {"approve": "approved", "skip": "skipped"}


async def decide_review(token: str, decision: str) -> Application | None:
    """Apply the owner's Approve/Skip to the review with this token. Returns
    the updated application, or None if no PENDING review has that token
    (stale button, double tap, or already decided)."""
    status = REVIEW_DECISIONS.get(decision)
    if status is None or not token:
        return None
    now = _now()
    doc = await _col("applications").find_one_and_update(
        {"review_token": token, "status": "pending_review"},
        {"$set": {"status": status, "reviewed_at": now, "updated_at": now}},
        return_document=True,
    )
    return Application(**_out(doc, APPLICATION_TS_FIELDS)) if doc else None


async def decide_review_by_id(application_id: int, decision: str) -> Application | None:
    """/autoapply approve|skip <id> — for a review whose Telegram prompt was
    lost (a failed send left it pending with no buttons to tap)."""
    status = REVIEW_DECISIONS.get(decision)
    if status is None:
        return None
    now = _now()
    doc = await _col("applications").find_one_and_update(
        {"_id": application_id, "status": "pending_review"},
        {"$set": {"status": status, "reviewed_at": now, "updated_at": now}},
        return_document=True,
    )
    return Application(**_out(doc, APPLICATION_TS_FIELDS)) if doc else None


async def claim_next_approved(exclude_targets: list[str] | None = None) -> Application | None:
    """Atomically take the oldest approved application for applying —
    skipping any whose target platform is excluded (e.g. LinkedIn while its
    session is expired: those wait in the queue instead of failing)."""
    query: dict = {"status": "approved"}
    if exclude_targets:
        query["target_platform"] = {"$nin": exclude_targets}
    doc = await _col("applications").find_one_and_update(
        query,
        {"$set": {"status": "applying", "updated_at": _now()}},
        sort=[("reviewed_at", ASCENDING), ("_id", ASCENDING)],
        return_document=True,
    )
    return Application(**_out(doc, APPLICATION_TS_FIELDS)) if doc else None


async def count_approved_for(target_platform: str) -> int:
    """Approved applications waiting for one target platform."""
    return await _col("applications").count_documents(
        {"status": "approved", "target_platform": target_platform})


async def finish_application(application_id: int, status: str, error_message: str | None) -> None:
    now = _now()
    fields = {"status": status, "error_message": error_message, "updated_at": now}
    if status in SUBMITTED_STATUSES:
        fields["submitted_at"] = now
    await _col("applications").update_one({"_id": application_id}, {"$set": fields})


async def get_daily_limit() -> int | None:
    """Just bot.max_applications_per_day from the stored settings — read live
    by the loop, so `/autoapply set per_day N` applies without a restart."""
    doc = await _col("config").find_one({"_id": _APP_CONFIG_ID}, {"bot.max_applications_per_day": 1})
    return ((doc or {}).get("bot") or {}).get("max_applications_per_day")


async def get_active_at_company(company: str, statuses) -> list[Application]:
    """Applications in `statuses` whose company starts with the same first
    word — the candidate pool for autoapply.dedup.best_match (which then
    compares normalized company names and titles)."""
    import re as _re
    first = (company or "").strip().split(" ")[0]
    if not first:
        return []
    cursor = _col("applications").find({
        "status": {"$in": list(statuses)},
        "company": {"$regex": f"^{_re.escape(first)}", "$options": "i"},
    }).limit(50)
    return [Application(**_out(doc, APPLICATION_TS_FIELDS)) async for doc in cursor]


async def count_appliable(exclude_targets: list[str] | None = None) -> int:
    """Approved applications that could be applied right now."""
    query: dict = {"status": "approved"}
    if exclude_targets:
        query["target_platform"] = {"$nin": exclude_targets}
    return await _col("applications").count_documents(query)


async def count_status(status: str) -> int:
    return await _col("applications").count_documents({"status": status})


# "unconfirmed" = Submit was clicked (probably sent): it counts toward the
# daily limit too (2026-10-02 — it didn't, so the limit could be exceeded).
SUBMITTED_STATUSES = ("applied", "unconfirmed")


async def count_applied_since(since: datetime) -> int:
    """Submitted applications since `since` (UTC) — the daily-limit count,
    rebuilt from Mongo so a restart doesn't hand out a fresh day's quota."""
    return await _col("applications").count_documents(
        {"status": {"$in": list(SUBMITTED_STATUSES)}, "submitted_at": {"$gte": since}}
    )


async def recover_interrupted() -> int:
    """An application left "applying" means the process died mid-apply — it
    may or may not have been submitted. Never re-queue it automatically."""
    result = await _col("applications").update_many(
        {"status": "applying"},
        {"$set": {"status": "unconfirmed", "updated_at": _now(),
                  "error_message": "Interrupted while applying — check whether it was submitted"}},
    )
    return result.modified_count


RETRYABLE_STATUSES = ("login_required", "error", "needs_answers")


async def requeue_application(application_id: int) -> Application | None:
    """/autoapply retry <id>: put a login_required/error/needs_answers
    application back in the approved queue. Never for "unconfirmed" (it may
    have been sent)."""
    now = _now()
    doc = await _col("applications").find_one_and_update(
        {"_id": application_id, "status": {"$in": list(RETRYABLE_STATUSES)}},
        {"$set": {"status": "approved", "reviewed_at": now, "updated_at": now}},
        return_document=True,
    )
    return Application(**_out(doc, APPLICATION_TS_FIELDS)) if doc else None


# ---------------------------------------------------------------------------
# Screening answers & questions (2026-10-01) — see autoapply/screening.py.
# Answers live in their own collection keyed by the normalized question text
# (or a short keyword): full question text can contain "." and so can't be a
# field name inside the config document.
# ---------------------------------------------------------------------------

async def get_screening_answers() -> dict[str, str]:
    """All saved answers, key -> answer. Includes answers saved the old way
    (config profile.screening_answers) — the collection wins on conflicts."""
    answers: dict[str, str] = {}
    cfg = await _col("config").find_one({"_id": _APP_CONFIG_ID}, {"profile.screening_answers": 1})
    answers.update(((cfg or {}).get("profile") or {}).get("screening_answers") or {})
    async for doc in _col("screening_answers").find({}):
        answers[doc["_id"]] = doc["answer"]
    return answers


async def save_screening_answer(key: str, answer: str, question: str | None = None) -> None:
    await _col("screening_answers").update_one(
        {"_id": key},
        {"$set": {"answer": answer, "question": question or key, "updated_at": _now()}},
        upsert=True,
    )
    # A fresh answer clears a previous rejection of this exact question.
    await _col("screening_questions").update_one({"key": key}, {"$set": {"rejected": None}})


async def delete_screening_answer(key: str) -> bool:
    deleted = (await _col("screening_answers").delete_one({"_id": key})).deleted_count
    cfg = await _col("config").update_one(
        {"_id": _APP_CONFIG_ID, f"profile.screening_answers.{key}": {"$exists": True}},
        {"$unset": {f"profile.screening_answers.{key}": ""}},
    ) if "." not in key and not key.startswith("$") else None
    return bool(deleted or (cfg and cfg.modified_count))


async def set_screening_answer(key: str, answer: str | None) -> dict:
    """`/autoapply answer key=value` (answer None/empty removes it)."""
    if answer:
        await save_screening_answer(key, answer)
    else:
        await delete_screening_answer(key)
    return await get_screening_answers()


async def upsert_screening_question(key: str, text: str, kind: str, options: list[str],
                                    rejected: str | None = None) -> tuple[dict, bool]:
    from autoapply.screening import question_id
    qid = question_id(key)
    existing = await _col("screening_questions").find_one({"_id": qid})
    fields = {"key": key, "text": text, "kind": kind, "options": options, "updated_at": _now()}
    if rejected is not None:
        fields["rejected"] = rejected
    await _col("screening_questions").update_one(
        {"_id": qid}, {"$set": fields, "$setOnInsert": {"created_at": _now()}}, upsert=True,
    )
    doc = await _col("screening_questions").find_one({"_id": qid})
    return doc, existing is None


async def set_question_prompt(qid: str, message_id: int) -> None:
    await _col("screening_questions").update_one(
        {"_id": qid}, {"$set": {"prompt_message_id": message_id}})


async def get_screening_question(qid: str) -> dict | None:
    return await _col("screening_questions").find_one({"_id": qid})


async def get_question_by_prompt(message_id: int) -> dict | None:
    return await _col("screening_questions").find_one({"prompt_message_id": message_id})


async def set_application_questions(application_id: int, keys: list[str]) -> None:
    await _col("applications").update_one(
        {"_id": application_id}, {"$set": {"question_keys": keys, "updated_at": _now()}})


async def requeue_answered_applications(profile=None) -> list[Application]:
    """Re-queue every needs_answers application whose questions now all have
    an acceptable answer. Returns the re-queued applications."""
    from autoapply.screening import is_answered
    answers = await get_screening_answers()
    requeued = []
    async for app in _col("applications").find({"status": "needs_answers"}):
        keys = app.get("question_keys") or []
        if not keys:
            continue
        questions = [q async for q in _col("screening_questions").find({"key": {"$in": keys}})]
        if len(questions) < len(set(keys)) or not all(is_answered(q, answers, profile) for q in questions):
            continue
        now = _now()
        doc = await _col("applications").find_one_and_update(
            {"_id": app["_id"], "status": "needs_answers"},
            {"$set": {"status": "approved", "reviewed_at": now, "updated_at": now}},
            return_document=True,
        )
        if doc:
            requeued.append(Application(**_out(doc, APPLICATION_TS_FIELDS)))
    return requeued


async def export_csv(path) -> None:
    import csv

    rows = [
        _out(doc, APPLICATION_TS_FIELDS)
        async for doc in _col("applications").find({}).sort("applied_at", DESCENDING)
    ]
    if not rows:
        return
    headers = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([row.get(h) for h in headers])


# ---------------------------------------------------------------------------
# Feed events
# ---------------------------------------------------------------------------

async def save_feed_event(
    event_type: str,
    job_title: str | None = None,
    company: str | None = None,
    platform: str | None = None,
    message: str | None = None,
) -> int:
    _id = await _next_id("feed_events")
    await _col("feed_events").insert_one({
        "_id": _id,
        "event_type": event_type,
        "job_title": job_title,
        "company": company,
        "platform": platform,
        "message": message,
        "created_at": _now(),
    })
    return _id


async def get_feed_events_for_job(
    job_title: str, company: str, limit: int = 50
) -> list[FeedEvent]:
    cursor = (
        _col("feed_events")
        .find({"job_title": job_title, "company": company})
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .limit(limit)
    )
    return [FeedEvent(**_out(doc, FEED_EVENT_TS_FIELDS)) async for doc in cursor]


async def get_feed_events(limit: int = 100) -> list[FeedEvent]:
    cursor = _col("feed_events").find({}).sort("created_at", DESCENDING).limit(limit)
    return [FeedEvent(**_out(doc, FEED_EVENT_TS_FIELDS)) async for doc in cursor]


# ---------------------------------------------------------------------------
# Resume versions
# ---------------------------------------------------------------------------

async def save_resume_version(
    application_id: int,
    job_title: str,
    company: str,
    resume_md_path: str,
    resume_pdf_path: str,
    match_score: int | None,
    llm_provider: str | None,
    llm_model: str | None,
    reuse_source: str | None = None,
    source_entry_ids: str | None = None,
) -> int:
    _id = await _next_id("resume_versions")
    await _col("resume_versions").insert_one({
        "_id": _id,
        "application_id": application_id,
        "job_title": job_title,
        "company": company,
        "resume_md_path": resume_md_path,
        "resume_pdf_path": resume_pdf_path,
        "match_score": match_score,
        "llm_provider": llm_provider,
        "llm_model": llm_model,
        "is_favorite": False,
        "reuse_source": reuse_source,
        "source_entry_ids": source_entry_ids,
        "created_at": _now(),
    })
    return _id


async def _resume_pdf_exists(resume_pdf_path: str) -> bool:
    """Original checked the local filesystem; PDFs now live in GridFS
    (see session_store.py), so this checks there instead. Kept as a
    same-named field on every returned row for frontend compatibility."""
    from autoapply.session_store import pdf_exists

    return await pdf_exists(resume_pdf_path)


async def get_resume_versions(
    page: int = 1,
    per_page: int = 50,
    search: str | None = None,
    sort: str = "created_at",
    order: str = "desc",
) -> tuple[list[dict], int]:
    allowed_sort = {"created_at", "company", "job_title", "match_score", "is_favorite"}
    if sort not in allowed_sort:
        sort = "created_at"
    direction = ASCENDING if order == "asc" else DESCENDING
    if page < 1:
        page = 1
    if per_page < 1 or per_page > 100:
        per_page = 50

    query: dict = {}
    if search:
        query["$or"] = [
            {"company": {"$regex": search, "$options": "i"}},
            {"job_title": {"$regex": search, "$options": "i"}},
        ]

    total = await _col("resume_versions").count_documents(query)
    cursor = (
        _col("resume_versions")
        .find(query)
        .sort(sort, direction)
        .skip((page - 1) * per_page)
        .limit(per_page)
    )
    items = []
    async for doc in cursor:
        d = _out(doc, RESUME_VERSION_TS_FIELDS)
        app_doc = await _col("applications").find_one(
            {"_id": d["application_id"]}, {"status": 1}
        )
        d["application_status"] = app_doc["status"] if app_doc else None
        d["resume_pdf_exists"] = await _resume_pdf_exists(d.get("resume_pdf_path", ""))
        items.append(d)
    return items, total


async def get_resume_version(version_id: int) -> dict | None:
    doc = await _col("resume_versions").find_one({"_id": version_id})
    if doc is None:
        return None
    d = _out(doc, RESUME_VERSION_TS_FIELDS)
    app_doc = await _col("applications").find_one({"_id": d["application_id"]}, {"status": 1})
    d["application_status"] = app_doc["status"] if app_doc else None
    d["resume_pdf_exists"] = await _resume_pdf_exists(d.get("resume_pdf_path", ""))
    return d


async def toggle_favorite(version_id: int) -> bool | None:
    doc = await _col("resume_versions").find_one({"_id": version_id}, {"is_favorite": 1})
    if doc is None:
        return None
    new_val = not doc.get("is_favorite", False)
    await _col("resume_versions").update_one(
        {"_id": version_id}, {"$set": {"is_favorite": new_val}}
    )
    return new_val


async def get_resume_metrics() -> dict:
    interview_statuses = ("interview", "interviewing", "interviewed", "offer", "accepted")

    total = await _col("resume_versions").count_documents({})

    tailored_total = 0
    tailored_positive = 0
    async for rv in _col("resume_versions").find({}, {"application_id": 1}):
        app_doc = await _col("applications").find_one(
            {"_id": rv["application_id"]}, {"status": 1}
        )
        if app_doc is None:
            continue
        tailored_total += 1
        if app_doc["status"] in interview_statuses:
            tailored_positive += 1
    tailored_rate = (
        round(tailored_positive * 100.0 / tailored_total, 1) if tailored_total > 0 else 0.0
    )

    fallback_total = 0
    fallback_positive = 0
    rv_app_ids = {rv["application_id"] async for rv in _col("resume_versions").find({}, {"application_id": 1})}
    async for app_doc in _col("applications").find({"resume_path": {"$ne": None}}):
        if app_doc["_id"] in rv_app_ids:
            continue
        fallback_total += 1
        if app_doc["status"] in interview_statuses:
            fallback_positive += 1
    fallback_rate = (
        round(fallback_positive * 100.0 / fallback_total, 1) if fallback_total > 0 else 0.0
    )

    interviewed_scores: list[float] = []
    rejected_scores: list[float] = []
    provider_counts: dict[str, dict[str, int]] = {}
    async for rv in _col("resume_versions").find({}):
        app_doc = await _col("applications").find_one(
            {"_id": rv["application_id"]}, {"status": 1}
        )
        if app_doc is None:
            continue
        status = app_doc["status"]
        if status in interview_statuses and rv.get("match_score") is not None:
            interviewed_scores.append(rv["match_score"])
        if status == "rejected" and rv.get("match_score") is not None:
            rejected_scores.append(rv["match_score"])
        provider = rv.get("llm_provider")
        if provider:
            pc = provider_counts.setdefault(provider, {"count": 0, "interviews": 0})
            pc["count"] += 1
            if status in interview_statuses:
                pc["interviews"] += 1

    by_provider = [
        {
            "provider": provider,
            "count": pc["count"],
            "interview_rate": round(pc["interviews"] * 100.0 / pc["count"], 1) if pc["count"] else 0.0,
        }
        for provider, pc in provider_counts.items()
    ]

    return {
        "total_versions": total,
        "tailored_interview_rate": tailored_rate,
        "fallback_interview_rate": fallback_rate,
        "avg_score_interviewed": round(sum(interviewed_scores) / len(interviewed_scores), 1)
        if interviewed_scores else 0.0,
        "avg_score_rejected": round(sum(rejected_scores) / len(rejected_scores), 1)
        if rejected_scores else 0.0,
        "by_provider": by_provider,
    }


# ---------------------------------------------------------------------------
# Uploaded documents
# ---------------------------------------------------------------------------

async def save_uploaded_document(
    filename: str,
    file_type: str,
    file_path: str,
    raw_text: str | None = None,
    llm_provider: str | None = None,
    llm_model: str | None = None,
) -> int:
    _id = await _next_id("uploaded_documents")
    now = _now()
    await _col("uploaded_documents").insert_one({
        "_id": _id,
        "filename": filename,
        "file_type": file_type,
        "file_path": file_path,
        "raw_text": raw_text,
        "llm_provider": llm_provider,
        "llm_model": llm_model,
        "processed_at": now if llm_provider is not None else None,
        "created_at": now,
    })
    return _id


async def get_uploaded_documents() -> list[dict]:
    cursor = _col("uploaded_documents").find({}).sort("created_at", DESCENDING)
    return [_out(doc, DOC_TS_FIELDS) async for doc in cursor]


async def get_uploaded_document(doc_id: int) -> dict | None:
    doc = await _col("uploaded_documents").find_one({"_id": doc_id})
    return _out(doc, DOC_TS_FIELDS)


async def delete_uploaded_document(doc_id: int) -> None:
    await _col("knowledge_base").delete_many({"source_doc_id": doc_id})
    await _col("uploaded_documents").delete_one({"_id": doc_id})


# ---------------------------------------------------------------------------
# Knowledge base
# ---------------------------------------------------------------------------

async def save_kb_entry(
    category: str,
    text: str,
    subsection: str | None = None,
    role_id: int | None = None,
    job_types: str | None = None,
    tags: str | None = None,
    source_doc_id: int | None = None,
    embedding: bytes | None = None,
) -> int | None:
    _id = await _next_id("knowledge_base")
    try:
        await _col("knowledge_base").insert_one({
            "_id": _id,
            "category": category,
            "text": text,
            "subsection": subsection,
            "role_id": role_id,
            "job_types": job_types,
            "tags": tags,
            "source_doc_id": source_doc_id,
            "embedding": embedding,
            "is_active": True,
            "effectiveness_score": 0.0,
            "usage_count": 0,
            "last_used_at": None,
            "created_at": _now(),
            "updated_at": None,
        })
        return _id
    except DuplicateKeyError:
        return None


async def _with_role(doc: dict) -> dict:
    d = _out(doc, KB_TS_FIELDS)
    role = await _col("roles").find_one({"_id": d.get("role_id")}) if d.get("role_id") else None
    d["role_title"] = role["title"] if role else None
    d["role_company"] = role["company"] if role else None
    d["role_start_date"] = role["start_date"] if role else None
    d["role_end_date"] = role["end_date"] if role else None
    d["role_location"] = role.get("location") if role else None
    return d


async def get_kb_entries(
    category: str | None = None,
    active_only: bool = True,
    search: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> list[dict]:
    query: dict = {}
    if active_only:
        query["is_active"] = True
    if category:
        query["category"] = category
    if search:
        rx = {"$regex": search, "$options": "i"}
        role_ids = [
            r["_id"] async for r in _col("roles").find(
                {"$or": [{"company": rx}, {"title": rx}]}, {"_id": 1}
            )
        ]
        query["$or"] = [
            {"text": rx}, {"subsection": rx}, {"tags": rx},
            {"role_id": {"$in": role_ids}},
        ]
    cursor = (
        _col("knowledge_base")
        .find(query)
        .sort("created_at", DESCENDING)
        .skip(offset)
        .limit(limit)
    )
    return [await _with_role(doc) async for doc in cursor]


async def get_kb_entry(entry_id: int) -> dict | None:
    doc = await _col("knowledge_base").find_one({"_id": entry_id})
    if doc is None:
        return None
    return await _with_role(doc)


async def get_kb_entries_by_ids(entry_ids: list[int]) -> list[dict]:
    if not entry_ids:
        return []
    cursor = _col("knowledge_base").find({"_id": {"$in": entry_ids}})
    entries_map = {doc["_id"]: _out(doc, KB_TS_FIELDS) async for doc in cursor}
    return [entries_map[eid] for eid in entry_ids if eid in entries_map]


async def update_kb_entry(
    entry_id: int,
    text: str | None = None,
    subsection: str | None = None,
    role_id: int | None = None,
    job_types: str | None = None,
    tags: str | None = None,
) -> bool:
    updates: dict = {"updated_at": _now()}
    if text is not None:
        updates["text"] = text
    if subsection is not None:
        updates["subsection"] = subsection
    if role_id is not None:
        updates["role_id"] = role_id
    if job_types is not None:
        updates["job_types"] = job_types
    if tags is not None:
        updates["tags"] = tags
    result = await _col("knowledge_base").update_one({"_id": entry_id}, {"$set": updates})
    return result.matched_count > 0


async def soft_delete_kb_entry(entry_id: int) -> bool:
    result = await _col("knowledge_base").update_one(
        {"_id": entry_id}, {"$set": {"is_active": False, "updated_at": _now()}}
    )
    return result.matched_count > 0


async def get_kb_stats() -> dict:
    total = await _col("knowledge_base").count_documents({"is_active": True})
    pipeline = [
        {"$match": {"is_active": True}},
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
    ]
    by_category = {doc["_id"]: doc["count"] async for doc in _col("knowledge_base").aggregate(pipeline)}
    return {"total": total, "by_category": by_category}


# ---------------------------------------------------------------------------
# KB usage log + effectiveness
# ---------------------------------------------------------------------------

async def log_kb_usage(
    entry_ids: list[int],
    application_id: int | None = None,
    scores: dict[int, float] | None = None,
) -> int:
    if not entry_ids:
        return 0
    score_map = scores or {}
    for eid in entry_ids:
        _id = await _next_id("kb_usage_log")
        await _col("kb_usage_log").insert_one({
            "_id": _id,
            "entry_id": eid,
            "application_id": application_id,
            "tfidf_score": score_map.get(eid),
            "outcome": None,
            "created_at": _now(),
        })
        await _col("knowledge_base").update_one(
            {"_id": eid},
            {"$inc": {"usage_count": 1}, "$set": {"last_used_at": _now()}},
        )
    return len(entry_ids)


async def update_kb_outcome(application_id: int, outcome: str) -> int:
    result = await _col("kb_usage_log").update_many(
        {"application_id": application_id}, {"$set": {"outcome": outcome}}
    )
    updated = result.modified_count

    if updated > 0 and outcome == "interview":
        entry_ids = await _col("kb_usage_log").distinct(
            "entry_id", {"application_id": application_id}
        )
        for eid in entry_ids:
            total = await _col("kb_usage_log").count_documents(
                {"entry_id": eid, "outcome": {"$ne": None}}
            )
            wins = await _col("kb_usage_log").count_documents(
                {"entry_id": eid, "outcome": "interview"}
            )
            if total > 0:
                await _col("knowledge_base").update_one(
                    {"_id": eid}, {"$set": {"effectiveness_score": round(wins / total, 4)}}
                )
    return updated


async def get_kb_effectiveness(limit: int = 50) -> list[dict]:
    cursor = (
        _col("knowledge_base")
        .find(
            {"is_active": True, "usage_count": {"$gt": 0}},
            {
                "category": 1, "text": 1, "subsection": 1,
                "effectiveness_score": 1, "usage_count": 1, "last_used_at": 1,
            },
        )
        .sort([("effectiveness_score", DESCENDING), ("usage_count", DESCENDING)])
        .limit(limit)
    )
    out = []
    async for doc in cursor:
        d = _out(doc, ("last_used_at",))
        d["effectiveness_score"] = d.get("effectiveness_score") or 0.0
        d["usage_count"] = d.get("usage_count") or 0
        out.append(d)
    return out


async def get_reuse_stats() -> dict:
    total_used = await _col("kb_usage_log").count_documents({})
    unique_used = len(await _col("kb_usage_log").distinct("entry_id"))
    total_assemblies = len(
        await _col("kb_usage_log").distinct("application_id", {"application_id": {"$ne": None}})
    )
    interviews = len(
        await _col("kb_usage_log").distinct("application_id", {"outcome": "interview"})
    )

    avg_pipeline = [
        {"$match": {"is_active": True, "usage_count": {"$gt": 0}}},
        {"$group": {"_id": None, "avg_eff": {"$avg": {"$ifNull": ["$effectiveness_score", 0.0]}}}},
    ]
    avg_docs = [doc async for doc in _col("knowledge_base").aggregate(avg_pipeline)]
    avg_eff = round(avg_docs[0]["avg_eff"], 4) if avg_docs and avg_docs[0]["avg_eff"] else 0.0

    cats_pipeline = [
        {"$lookup": {
            "from": "knowledge_base", "localField": "entry_id",
            "foreignField": "_id", "as": "kb",
        }},
        {"$unwind": "$kb"},
        {"$group": {"_id": "$kb.category", "uses": {"$sum": 1}}},
        {"$sort": {"uses": -1}},
    ]
    top_categories = {
        doc["_id"]: doc["uses"] async for doc in _col("kb_usage_log").aggregate(cats_pipeline)
    }

    return {
        "total_assemblies": total_assemblies,
        "total_entries_used": total_used,
        "unique_entries_used": unique_used,
        "interviews_from_kb": interviews,
        "avg_effectiveness": avg_eff,
        "top_categories": top_categories,
    }


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

async def save_role(
    title: str,
    company: str,
    start_date: str | None = None,
    end_date: str | None = None,
    location: str | None = None,
    domain: str | None = None,
    source_doc_id: int | None = None,
) -> int | None:
    _id = await _next_id("roles")
    try:
        await _col("roles").insert_one({
            "_id": _id,
            "title": title,
            "company": company,
            "start_date": start_date,
            "end_date": end_date,
            "location": location,
            "domain": domain,
            "source_doc_id": source_doc_id,
            "created_at": _now(),
        })
        return _id
    except DuplicateKeyError:
        existing = await _col("roles").find_one(
            {"title": title, "company": company, "start_date": start_date}, {"_id": 1}
        )
        return existing["_id"] if existing else None


async def get_roles() -> list[dict]:
    cursor = _col("roles").find({}).sort("start_date", DESCENDING)
    return [_out(doc, ROLE_TS_FIELDS) async for doc in cursor]


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

async def get_analytics_summary() -> dict:
    total = await _col("applications").count_documents({})
    by_status = {
        doc["_id"]: doc["count"]
        async for doc in _col("applications").aggregate(
            [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
        )
    }
    by_platform = {
        doc["_id"]: doc["count"]
        async for doc in _col("applications").aggregate(
            [{"$group": {"_id": "$platform", "count": {"$sum": 1}}}]
        )
    }
    return {"total": total, "by_status": by_status, "by_platform": by_platform}


async def get_daily_analytics(days: int = 30) -> list[dict]:
    match: dict = {}
    if days > 0:
        cutoff = _now() - timedelta(days=days)
        match["applied_at"] = {"$gte": cutoff}
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$applied_at"}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"_id": 1}},
    ]
    return [
        {"date": doc["_id"], "count": doc["count"]}
        async for doc in _col("applications").aggregate(pipeline)
    ]


def _week_start_cutoff(now: datetime) -> datetime:
    """Reproduces the original tool's SQLite cutoff: `date('now','weekday 1','-7 days')`.
    'weekday 1' advances (or keeps, if already Monday) to the next Monday on/after
    `now`, then '-7 days' walks back a week. Net effect: if today IS Monday, the
    cutoff lands on the Monday *before* last, one week earlier than you'd expect —
    a quirk in the tool being ported, kept here for parity so "this week" figures
    don't silently shift. Fix deliberately (and update this comment) if that
    quirk is ever addressed."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    weekday = midnight.weekday()  # Monday=0 .. Sunday=6
    next_monday = midnight + timedelta(days=(-weekday) % 7)
    return next_monday - timedelta(days=7)


async def get_enhanced_analytics(days: int = 30) -> dict:
    interview_statuses = ("interview", "interviewing", "interviewed")
    offer_statuses = ("offer", "accepted")
    funnel_statuses = ("applied",) + interview_statuses + offer_statuses

    now = _now()
    week_cutoff = _week_start_cutoff(now)
    prev_week_cutoff = week_cutoff - timedelta(days=7)

    col = _col("applications")

    total = await col.count_documents({})
    avg_docs = [
        d async for d in col.aggregate(
            [{"$group": {"_id": None, "avg_score": {"$avg": "$match_score"}}}]
        )
    ]
    avg_score = round(avg_docs[0]["avg_score"], 1) if avg_docs and avg_docs[0]["avg_score"] is not None else None

    this_week = await col.count_documents({"applied_at": {"$gte": week_cutoff}})
    applied_count = await col.count_documents({"status": "applied"})
    interview_count = await col.count_documents({"status": {"$in": list(interview_statuses)}})
    interview_rate = round((interview_count / applied_count) * 100, 1) if applied_count > 0 else 0.0

    summary = {
        "total": total,
        "interview_rate": interview_rate,
        "avg_score": avg_score,
        "this_week": this_week,
    }

    fa = await col.count_documents({"status": {"$in": list(funnel_statuses)}})
    fi = await col.count_documents({"status": {"$in": list(interview_statuses + offer_statuses)}})
    fo = await col.count_documents({"status": {"$in": list(offer_statuses)}})
    funnel = {
        "applied": fa,
        "interview": fi,
        "offer": fo,
        "applied_to_interview_rate": round((fi / fa) * 100, 1) if fa > 0 else 0.0,
        "interview_to_offer_rate": round((fo / fi) * 100, 1) if fi > 0 else 0.0,
    }

    platform_pipeline = [
        {"$group": {
            "_id": "$platform",
            "total": {"$sum": 1},
            "interviews": {"$sum": {"$cond": [{"$in": ["$status", list(interview_statuses)]}, 1, 0]}},
            "avg_score": {"$avg": "$match_score"},
            "offers": {"$sum": {"$cond": [{"$in": ["$status", list(offer_statuses)]}, 1, 0]}},
        }},
        {"$sort": {"total": -1}},
    ]
    platforms = []
    async for row in col.aggregate(platform_pipeline):
        pt, pi = row["total"], row["interviews"]
        platforms.append({
            "platform": row["_id"],
            "total": pt,
            "interviews": pi,
            "interview_rate": round((pi / pt) * 100, 1) if pt > 0 else 0.0,
            "avg_score": round(row["avg_score"], 1) if row["avg_score"] is not None else 0.0,
            "offers": row["offers"],
        })

    bucket_labels = [
        "0-9", "10-19", "20-29", "30-39", "40-49",
        "50-59", "60-69", "70-79", "80-89", "90-100",
    ]
    score_pipeline = [
        {"$group": {
            "_id": {"$min": [{"$floor": {"$divide": ["$match_score", 10]}}, 9]},
            "count": {"$sum": 1},
            "interview_count": {"$sum": {"$cond": [{"$in": ["$status", list(interview_statuses)]}, 1, 0]}},
        }},
    ]
    score_map = {doc["_id"]: doc async for doc in col.aggregate(score_pipeline)}
    score_distribution = []
    for i, label in enumerate(bucket_labels):
        row = score_map.get(i)
        cnt = row["count"] if row else 0
        ic = row["interview_count"] if row else 0
        score_distribution.append({
            "bucket": label,
            "count": cnt,
            "interview_count": ic,
            "interview_rate": round((ic / cnt) * 100, 1) if cnt > 0 else 0.0,
        })

    async def _week_window(start: datetime, end: datetime) -> dict:
        wpipeline = [
            {"$match": {"applied_at": {"$gte": start, "$lt": end}}},
            {"$group": {
                "_id": None,
                "applications": {"$sum": 1},
                "interviews": {"$sum": {"$cond": [{"$in": ["$status", list(interview_statuses)]}, 1, 0]}},
                "avg_score": {"$avg": "$match_score"},
            }},
        ]
        docs = [d async for d in col.aggregate(wpipeline)]
        if not docs:
            return {"applications": 0, "interviews": 0, "avg_score": None}
        d = docs[0]
        return {
            "applications": d["applications"],
            "interviews": d["interviews"] or 0,
            "avg_score": round(d["avg_score"], 1) if d["avg_score"] is not None else None,
        }

    cur = await _week_window(week_cutoff, now + timedelta(days=1))
    prev = await _week_window(prev_week_cutoff, week_cutoff)
    changes_avg = None
    if cur["avg_score"] is not None and prev["avg_score"] is not None:
        changes_avg = round(cur["avg_score"] - prev["avg_score"], 1)
    weekly = {
        "current": cur,
        "previous": prev,
        "changes": {
            "applications": cur["applications"] - prev["applications"],
            "interviews": cur["interviews"] - prev["interviews"],
            "avg_score": changes_avg,
        },
    }

    top_pipeline = [
        {"$group": {"_id": "$company", "total": {"$sum": 1}}},
        {"$sort": {"total": -1, "_id": 1}},
        {"$limit": 10},
    ]
    top_rows = [d async for d in col.aggregate(top_pipeline)]
    top_company_names = [r["_id"] for r in top_rows]
    top_companies = []
    if top_company_names:
        status_pipeline = [
            {"$match": {"company": {"$in": top_company_names}}},
            {"$group": {"_id": {"company": "$company", "status": "$status"}, "count": {"$sum": 1}}},
        ]
        status_map: dict[str, dict[str, int]] = {}
        async for row in col.aggregate(status_pipeline):
            status_map.setdefault(row["_id"]["company"], {})[row["_id"]["status"]] = row["count"]
        for row in top_rows:
            top_companies.append({
                "company": row["_id"],
                "total": row["total"],
                "statuses": status_map.get(row["_id"], {}),
            })

    async def _compute_response_times(statuses: tuple[str, ...]) -> dict:
        docs = [
            d async for d in col.find(
                {"status": {"$in": list(statuses)}},
                {"applied_at": 1, "updated_at": 1},
            )
        ]
        days_list = sorted(
            (d["updated_at"] - d["applied_at"]).total_seconds() / 86400.0
            for d in docs
            if d.get("updated_at") and d.get("applied_at") and d["updated_at"] != d["applied_at"]
        )
        if not days_list:
            return {"median_days": None, "avg_days": None}
        n = len(days_list)
        median = days_list[n // 2] if n % 2 == 1 else (days_list[n // 2 - 1] + days_list[n // 2]) / 2
        avg = sum(days_list) / n
        return {"median_days": round(median, 1), "avg_days": round(avg, 1)}

    response_times = {
        "to_interview": await _compute_response_times(interview_statuses),
        "to_rejected": await _compute_response_times(("rejected",)),
    }

    daily = await get_daily_analytics(days)

    return {
        "summary": summary,
        "funnel": funnel,
        "platforms": platforms,
        "score_distribution": score_distribution,
        "weekly": weekly,
        "top_companies": top_companies,
        "response_times": response_times,
        "daily": daily,
    }


# ---------------------------------------------------------------------------
# Resume presets
# ---------------------------------------------------------------------------

async def save_preset(name: str, entry_ids: str, template: str = "classic") -> int:
    _id = await _next_id("resume_presets")
    await _col("resume_presets").insert_one({
        "_id": _id,
        "name": name,
        "entry_ids": entry_ids,
        "template": template,
        "created_at": _now(),
        "updated_at": None,
    })
    return _id


async def get_presets() -> list[dict]:
    cursor = _col("resume_presets").find({}).sort(
        [("updated_at", DESCENDING), ("created_at", DESCENDING)]
    )
    return [_out(doc, PRESET_TS_FIELDS) async for doc in cursor]


async def get_preset(preset_id: int) -> dict | None:
    doc = await _col("resume_presets").find_one({"_id": preset_id})
    return _out(doc, PRESET_TS_FIELDS)


async def update_preset(
    preset_id: int,
    name: str | None = None,
    entry_ids: str | None = None,
    template: str | None = None,
) -> bool:
    updates: dict = {}
    if name is not None:
        updates["name"] = name
    if entry_ids is not None:
        updates["entry_ids"] = entry_ids
    if template is not None:
        updates["template"] = template
    if not updates:
        return False
    updates["updated_at"] = _now()
    result = await _col("resume_presets").update_one({"_id": preset_id}, {"$set": updates})
    return result.matched_count > 0


async def delete_preset(preset_id: int) -> bool:
    result = await _col("resume_presets").delete_one({"_id": preset_id})
    return result.deleted_count > 0


# ---------------------------------------------------------------------------
# Custom LaTeX templates
# ---------------------------------------------------------------------------

async def save_custom_template(
    name: str,
    tex_content: str,
    description: str = "",
    is_default: bool = False,
) -> int:
    if is_default:
        await _col("custom_templates").update_many({}, {"$set": {"is_default": False}})
    existing = await _col("custom_templates").find_one({"name": name}, {"_id": 1})
    if existing:
        _id = existing["_id"]
        await _col("custom_templates").update_one(
            {"_id": _id},
            {"$set": {
                "tex_content": tex_content,
                "description": description,
                "is_default": is_default,
                "updated_at": _now(),
            }},
        )
        return _id
    _id = await _next_id("custom_templates")
    await _col("custom_templates").insert_one({
        "_id": _id,
        "name": name,
        "description": description,
        "tex_content": tex_content,
        "is_default": is_default,
        "created_at": _now(),
        "updated_at": None,
    })
    return _id


async def get_custom_templates() -> list[dict]:
    cursor = _col("custom_templates").find(
        {}, {"tex_content": 0}
    ).sort("name", ASCENDING)
    return [_out(doc, TEMPLATE_TS_FIELDS) async for doc in cursor]


async def get_custom_template(template_id: int) -> dict | None:
    doc = await _col("custom_templates").find_one({"_id": template_id})
    return _out(doc, TEMPLATE_TS_FIELDS)


async def get_custom_template_by_name(name: str) -> dict | None:
    doc = await _col("custom_templates").find_one({"name": name})
    return _out(doc, TEMPLATE_TS_FIELDS)


async def get_default_template() -> dict | None:
    doc = await _col("custom_templates").find_one({"is_default": True})
    return _out(doc, TEMPLATE_TS_FIELDS)


async def set_default_template(template_id: int) -> bool:
    await _col("custom_templates").update_many({}, {"$set": {"is_default": False}})
    result = await _col("custom_templates").update_one(
        {"_id": template_id}, {"$set": {"is_default": True}}
    )
    return result.matched_count > 0


async def delete_custom_template(template_id: int) -> bool:
    result = await _col("custom_templates").delete_one({"_id": template_id})
    return result.deleted_count > 0


# ---------------------------------------------------------------------------
# Portal credentials
# ---------------------------------------------------------------------------

async def save_portal_credential(
    domain: str,
    portal_type: str,
    username: str,
    password: str,
    has_keyring: bool = False,
    notes: str | None = None,
) -> int:
    """`password` is stored as `password_hash` for field-name parity with the
    original schema, but — unlike the original (a real hash) — the caller is
    expected to pass an already Fernet-encrypted string (see autoapply/crypto.py);
    there is no local OS keyring to fall back on here."""
    existing = await _col("portal_credentials").find_one({"domain": domain}, {"_id": 1})
    if existing:
        _id = existing["_id"]
        await _col("portal_credentials").update_one(
            {"_id": _id},
            {"$set": {
                "portal_type": portal_type,
                "username": username,
                "password_hash": password,
                "has_keyring_password": has_keyring,
                "notes": notes,
                "updated_at": _now(),
            }},
        )
        return _id
    _id = await _next_id("portal_credentials")
    await _col("portal_credentials").insert_one({
        "_id": _id,
        "domain": domain,
        "portal_type": portal_type,
        "username": username,
        "password_hash": password,
        "has_keyring_password": has_keyring,
        "notes": notes,
        "last_login_at": None,
        "login_success_count": 0,
        "login_failure_count": 0,
        "created_at": _now(),
        "updated_at": None,
    })
    return _id


async def get_portal_credential_by_domain(domain: str) -> dict | None:
    doc = await _col("portal_credentials").find_one({"domain": domain})
    return _out(doc, CREDENTIAL_TS_FIELDS)


async def get_all_portal_credentials() -> list[dict]:
    cursor = _col("portal_credentials").find(
        {},
        {"password_hash": 0},
    ).sort("domain", ASCENDING)
    return [_out(doc, CREDENTIAL_TS_FIELDS) async for doc in cursor]


async def delete_portal_credential_by_domain(domain: str) -> bool:
    result = await _col("portal_credentials").delete_one({"domain": domain})
    return result.deleted_count > 0


async def record_login_attempt(domain: str, success: bool) -> None:
    field = "login_success_count" if success else "login_failure_count"
    await _col("portal_credentials").update_one(
        {"domain": domain},
        {"$inc": {field: 1}, "$set": {"last_login_at": _now(), "updated_at": _now()}},
    )


# ---------------------------------------------------------------------------
# AppConfig — replaces the original ~/.autoapply/config.json + OS keyring.
# Single document, _id="app_config", in the `config` collection.
# ---------------------------------------------------------------------------

_APP_CONFIG_ID = "app_config"


async def load_config():
    """Returns an autoapply.config.AppConfig, or None if never configured
    (mirrors the original `is_first_run` / `load_config() -> None` contract)."""
    from autoapply.config import AppConfig
    from autoapply.crypto import decrypt_str

    doc = await _col("config").find_one({"_id": _APP_CONFIG_ID})
    if doc is None:
        return None
    doc = dict(doc)
    doc.pop("_id", None)
    encrypted_key = doc.get("llm", {}).get("api_key")
    if encrypted_key:
        doc["llm"]["api_key"] = decrypt_str(encrypted_key)
    return AppConfig(**doc)


async def save_config(config) -> None:
    from autoapply.crypto import encrypt_str

    dump = config.model_dump()
    if dump.get("llm", {}).get("api_key"):
        dump["llm"]["api_key"] = encrypt_str(dump["llm"]["api_key"])
    await _col("config").update_one(
        {"_id": _APP_CONFIG_ID}, {"$set": dump}, upsert=True
    )


async def is_first_run() -> bool:
    doc = await _col("config").find_one({"_id": _APP_CONFIG_ID}, {"_id": 1})
    return doc is None


# ---------------------------------------------------------------------------
# Watchdog heartbeat (Phase 5 writes to this each bot-loop tick(); this module
# only provides the read/write primitives so Phase 5 doesn't need its own
# collection wiring).
# ---------------------------------------------------------------------------

_HEARTBEAT_ID = "heartbeat"


async def write_heartbeat(**fields) -> None:
    await _col("watchdog_heartbeat").update_one(
        {"_id": _HEARTBEAT_ID},
        {"$set": {**fields, "ts": _now()}},
        upsert=True,
    )


async def get_heartbeat() -> dict | None:
    doc = await _col("watchdog_heartbeat").find_one({"_id": _HEARTBEAT_ID})
    return _out(doc, ("ts",)) if doc else None


# ---------------------------------------------------------------------------
# Bot pause flag — set/read by the /autoapply Telegram commands (Phase 4.4);
# Phase 5's bot loop must check `is_paused()` before each apply and skip while
# true. Lives in `config` alongside AppConfig rather than a new collection,
# since it's really just one more piece of bot control state.
# ---------------------------------------------------------------------------

_PAUSE_ID = "bot_pause"


async def is_paused() -> bool:
    doc = await _col("config").find_one({"_id": _PAUSE_ID})
    return bool(doc and doc.get("paused"))


async def set_paused(paused: bool) -> None:
    await _col("config").update_one(
        {"_id": _PAUSE_ID},
        {"$set": {"paused": paused, "changed_at": _now()}},
        upsert=True,
    )


# ---------------------------------------------------------------------------
# One bot loop at a time, across machines (2026-10-02). The Mac and the Render
# instance share this database, so two loops could otherwise both search,
# tailor and apply. A lease with an expiry: a crashed holder frees it after
# LOOP_LOCK_TTL without anyone having to clean up.
# ---------------------------------------------------------------------------

LOOP_LOCK_ID = "bot_loop"
LOOP_LOCK_TTL = timedelta(minutes=10)


async def acquire_lock(lock_id: str, owner: str, ttl: timedelta) -> dict | None:
    """Take (or renew) a lease. Returns None on success, else the current
    holder's lock doc (who holds it, until when)."""
    from pymongo.errors import DuplicateKeyError
    now = _now()
    try:
        await _col("locks").find_one_and_update(
            {"_id": lock_id, "$or": [{"owner": owner}, {"expires_at": {"$lt": now}}]},
            {"$set": {"owner": owner, "expires_at": now + ttl, "renewed_at": now}},
            upsert=True,
        )
        return None
    except DuplicateKeyError:
        return await _col("locks").find_one({"_id": lock_id})


async def release_lock(lock_id: str, owner: str) -> None:
    await _col("locks").delete_one({"_id": lock_id, "owner": owner})


async def acquire_loop_lock(owner: str) -> dict | None:
    return await acquire_lock(LOOP_LOCK_ID, owner, LOOP_LOCK_TTL)


async def release_loop_lock(owner: str) -> None:
    await release_lock(LOOP_LOCK_ID, owner)
