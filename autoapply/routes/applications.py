"""Application CRUD, export, cover letter, resume, and job description routes.
FastAPI port of the forked AutoApply's routes/applications.py.

File serving changed from local-disk `send_file` to GridFS reads (see
autoapply/session_store.py) — Render's free tier has no persistent disk, so
`_is_safe_path`'s local-filesystem traversal check no longer applies; a
missing GridFS blob for a given key is the equivalent 404 case.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from autoapply import db as aa_db
from autoapply import session_store
from autoapply.deps import require_api_key
from autoapply.i18n import t

router = APIRouter(dependencies=[Depends(require_api_key)])

VALID_APP_STATUSES = {
    "applied", "manual_required", "error", "skipped", "saved",
    "reviewed", "interview", "interviewed", "interviewing",
    "rejected", "accepted", "withdrawn", "offer",
}


@router.get("/api/applications")
async def get_applications(
    status: str | None = None,
    platform: str | None = None,
    search: str | None = None,
    limit: int = Query(default=50),
    offset: int = Query(default=0),
):
    applications = await aa_db.get_all_applications(
        status=status, platform=platform, search=search, limit=limit, offset=offset,
    )
    return [a.model_dump() for a in applications]


@router.get("/api/applications/{app_id}")
async def get_application_detail(app_id: int):
    application = await aa_db.get_application(app_id)
    if not application:
        raise HTTPException(404, t("errors.application_not_found"))
    return application.model_dump()


@router.get("/api/applications/{app_id}/events")
async def get_application_events(app_id: int):
    application = await aa_db.get_application(app_id)
    if not application:
        raise HTTPException(404, t("errors.application_not_found"))
    events = await aa_db.get_feed_events_for_job(application.job_title, application.company)
    return [e.model_dump() for e in events]


@router.get("/api/applications/export")
async def export_applications_csv():
    import csv as _csv

    rows = [
        aa_db._out(doc, aa_db.APPLICATION_TS_FIELDS)
        async for doc in aa_db._col("applications").find({}).sort("applied_at", -1)
    ]
    buf = io.StringIO()
    if rows:
        writer = _csv.writer(buf)
        writer.writerow(rows[0].keys())
        for row in rows:
            writer.writerow(row.values())
    data = buf.getvalue().encode("utf-8")

    filename = f"applications_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.patch("/api/applications/{app_id}")
async def update_application(app_id: int, body: dict = Body(...)):
    if not body:
        raise HTTPException(400, t("errors.request_body_required"))
    application = await aa_db.get_application(app_id)
    if not application:
        raise HTTPException(404, t("errors.application_not_found"))
    status = body.get("status", application.status)
    if status not in VALID_APP_STATUSES:
        raise HTTPException(
            400,
            t("errors.invalid_status", valid_statuses=", ".join(sorted(VALID_APP_STATUSES))),
        )
    notes = body.get("notes", application.notes)
    await aa_db.update_status(app_id, status=status, notes=notes)
    return {"success": True}


@router.get("/api/applications/{app_id}/cover_letter")
async def get_cover_letter(app_id: int):
    application = await aa_db.get_application(app_id)
    if not application:
        raise HTTPException(404, t("errors.application_not_found"))
    return {
        "cover_letter_text": application.cover_letter_text,
        "file_path": application.cover_letter_path,
    }


@router.get("/api/applications/{app_id}/resume")
async def get_resume(app_id: int):
    application = await aa_db.get_application(app_id)
    if not application:
        raise HTTPException(404, t("errors.application_not_found"))
    resume_path = application.resume_path
    data = await session_store.load_blob("resume_pdfs", resume_path) if resume_path else None
    if data is None:
        raise HTTPException(404, t("errors.resume_not_found"))
    return StreamingResponse(io.BytesIO(data), media_type="application/pdf")


@router.get("/api/applications/{app_id}/description")
async def get_job_description(app_id: int):
    application = await aa_db.get_application(app_id)
    if not application:
        raise HTTPException(404, t("errors.application_not_found"))
    desc_path = application.description_path
    data = await session_store.load_blob("job_descriptions", desc_path) if desc_path else None
    if data is None:
        raise HTTPException(404, t("errors.description_not_found"))
    return StreamingResponse(io.BytesIO(data), media_type="text/html")
