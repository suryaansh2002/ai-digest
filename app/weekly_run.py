"""Weekly report orchestrator (Phase 2 / PR-B) — the glue that turns the Phase 3 generator
into scheduled, per-account delivery.

For each recipient: collect the week ONCE → select-for-profile → generate → QA gate
(judge_report) → render PDF → deliver (email with PDF attached + Telegram document) → persist.
QA failures are persisted but HELD (not sent) and the admin is alerted to review — the human
gate at validation scale.

Safety:
  - Reuses the pipeline run lock so a manual + scheduled run can't double-send.
  - `preview=True` is the CLAUDE.md-sanctioned safe test: admin-only delivery, NO DB writes
    (skips persist), so it can run against the real week read-only (APP_ENV=prod) without
    touching prod state or broadcasting.
  - During the trial the admin also receives the weekly each run (ongoing QA) unless they're
    already an entitled recipient.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import timedelta

from app import telegram
from app.config import local_today, settings
from app.mailer import send_email
from app.pipeline import PipelineAbort, _acquire_run_lock, _alert_admin, _release_run_lock
from app.weekly import (
    WEEKLY_LOOKBACK_DAYS,
    collect_week_business,
    generate_weekly,
    persist_report,
    render_weekly_email_cover,
    render_weekly_pdf,
    render_weekly_telegram_html,
)
from app.weekly_qa import judge_report

log = logging.getLogger(__name__)

_EMAIL_IN_ANGLE = re.compile(r"<([^>]+)>")


def _bare_email(s: str | None) -> str | None:
    """Extract the address from a possibly 'Name <addr>' EMAIL_FROM string."""
    if not s:
        return None
    m = _EMAIL_IN_ANGLE.search(s)
    return (m.group(1) if m else s).strip() or None


def _admin_chat_id() -> int | None:
    try:
        return int(settings.telegram_chat_id) if settings.telegram_chat_id else None
    except (TypeError, ValueError):
        return None


@dataclass
class WeeklyTarget:
    key: str                      # recipient id: account email, or "admin"/"admin_preview"
    profile: dict                 # the business questionnaire profile to condition on
    email: str | None = None
    chat_id: int | None = None


def _qa_summary(qa: dict) -> str:
    parts: list[str] = []
    c = qa.get("content", {})
    if not c.get("ok"):
        parts.append("content: " + "; ".join(c.get("issues", []))[:140])
    g = qa.get("grounding", {})
    if not g.get("ok"):
        parts.append(f"grounding: {len(g.get('unsupported', []))} unsupported")
    r = qa.get("rubric", {})
    if not r.get("ok"):
        parts.append(f"rubric: {r.get('scores')}")
    return " | ".join(parts) or "failed"


async def _admin_profile() -> dict:
    """The admin's own business profile if they've signed up, else a representative synthetic
    (so the trial/preview weekly is realistic)."""
    from app.accounts import get_account_by_email
    from app.profiles import SYNTHETIC_BUSINESS_PROFILES

    default = SYNTHETIC_BUSINESS_PROFILES["founder_strategic"]
    email = _bare_email(settings.email_from)
    if email:
        acct = await get_account_by_email(email)
        if acct and (acct.get("profile") or {}).get("business"):
            return acct["profile"]["business"]
    return default


async def _weekly_targets(preview: bool) -> list[WeeklyTarget]:
    """Who receives this run. Preview / trial → admin only; non-preview → entitled business
    accounts (+ the admin during the trial, for ongoing QA)."""
    admin_chat = _admin_chat_id()
    admin_email = _bare_email(settings.email_from)

    if preview:
        return [WeeklyTarget("admin_preview", await _admin_profile(),
                             email=admin_email, chat_id=admin_chat)]

    from app.db import accounts
    query: dict = {"status": "active", "editions": "business"}
    if settings.billing_enabled:
        query["paid.active"] = True
    targets: list[WeeklyTarget] = []
    seen_chats: set[int] = set()
    async for a in accounts.find(query):
        prof = (a.get("profile") or {}).get("business")
        if not prof:
            continue
        chat_id = a["_id"]
        targets.append(WeeklyTarget(a.get("email") or str(chat_id), prof,
                                    email=a.get("email"), chat_id=chat_id))
        seen_chats.add(chat_id)
    # Admin also receives it during the trial (ongoing QA), unless already entitled above.
    if admin_chat and admin_chat not in seen_chats:
        targets.append(WeeklyTarget("admin", await _admin_profile(),
                                    email=admin_email, chat_id=admin_chat))
    return targets


async def _deliver_weekly(t: WeeklyTarget, report, pdf: bytes | None,
                          preview: bool, week_end: str) -> bool:
    """Deliver to a target's Telegram (PDF document, or HTML fallback) and email (HTML body +
    PDF attachment). Returns True if any channel succeeded."""
    tag = "🧪 TEST — " if preview else ""
    filename = f"ai-weekly-{week_end}.pdf"
    ok = False

    if t.chat_id:
        if pdf:
            if await telegram.send_document(pdf, filename,
                                            caption=f"{tag}Your weekly AI briefing — {week_end}",
                                            chat_id=t.chat_id):
                ok = True
        else:  # PDF unavailable (no WeasyPrint libs) — send the Telegram HTML version
            if await telegram.send_long(render_weekly_telegram_html(report), chat_id=t.chat_id):
                ok = True

    if t.email:
        if pdf:  # email = a clean cover + the report as a PDF attachment (not the raw HTML)
            if await send_email(t.email, f"{tag}Your Week in AI — {week_end}",
                                render_weekly_email_cover(report),
                                attachments=[(filename, pdf, "pdf")]):
                ok = True
        else:  # no PDF (render libs missing) — don't email a contentless cover
            log.warning("[weekly] no PDF for %s; skipping email (needs the attachment)", t.key)
    return ok


async def _run_weekly_business(preview: bool) -> dict:
    items = await collect_week_business()
    log.info("[weekly] collected %d week items (preview=%s)", len(items), preview)
    if not items:
        if not preview:
            await _alert_admin("⚠️ Weekly (business): 0 items for the week; nothing generated.")
        return {"status": "no_items", "edition": "weekly_business", "preview": preview}

    targets = await _weekly_targets(preview)
    week_end = local_today().isoformat()
    week_start = (local_today() - timedelta(days=WEEKLY_LOOKBACK_DAYS)).isoformat()
    sent = held = failed = 0

    for t in targets:
        try:
            report = await generate_weekly(t.profile, items, profile_key=t.key)
            qa = await judge_report(report)
            if not qa["passed"]:
                # QA holds are often a non-deterministic flap — regenerate ONCE and keep the
                # better result before holding for human review.
                log.info("[weekly] %s failed QA; regenerating once", t.key)
                report2 = await generate_weekly(t.profile, items, profile_key=t.key)
                qa2 = await judge_report(report2)
                if qa2["passed"]:
                    report, qa = report2, qa2
            try:
                pdf = render_weekly_pdf(report)
            except Exception as e:  # noqa: BLE001 - render needs system libs
                pdf = None
                log.warning("[weekly] PDF render unavailable for %s: %s", t.key, e)
            # Preview is read-only (safe against prod); real runs persist for audit.
            if not preview:
                await persist_report(report, week_start=week_start, week_end=week_end,
                                     recipient=t.key, qa=qa, pdf=pdf,
                                     recipient_chat_id=t.chat_id, recipient_email=t.email)
            if not qa["passed"]:
                held += 1
                await _alert_admin(f"⚠️ Weekly held for review — <b>{t.key}</b>: {_qa_summary(qa)}. "
                                   "Review/release it from /admin/ui.")
                continue
            if await _deliver_weekly(t, report, pdf, preview, week_end):
                sent += 1
                if not preview:
                    from app.db import reports
                    await reports.update_one(
                        {"_id": f"business:{t.key}:{week_end}"}, {"$set": {"delivered": True}})
            else:
                failed += 1
        except Exception as e:  # noqa: BLE001 - one bad recipient must not kill the batch
            failed += 1
            log.warning("[weekly] target %s failed: %s", t.key, e)
            if not preview:
                await _alert_admin(f"⚠️ Weekly generation failed for {t.key}: {e}")

    log.info("[weekly] done: targets=%d sent=%d held=%d failed=%d",
             len(targets), sent, held, failed)
    status = "sent" if sent else ("held" if held else ("failed" if failed else "none"))
    return {"status": status, "edition": "weekly_business", "preview": preview,
            "targets": len(targets), "sent": sent, "held": held, "failed": failed}


async def run_weekly_business(preview: bool = False) -> dict:
    """Public entry point. Wraps the run with the per-(edition, date) lock and PipelineAbort
    handling. Preview skips the lock (it never writes or broadcasts)."""
    if preview:
        try:
            return await _run_weekly_business(preview=True)
        except PipelineAbort as e:
            await _alert_admin(f"⚠️ Weekly PREVIEW aborted: {e}")
            return {"status": "aborted", "reason": str(e), "edition": "weekly_business",
                    "preview": True}

    key = f"weekly_business:{local_today().isoformat()}"
    if not await _acquire_run_lock(key):
        log.warning("[weekly] lock held for %s; skipping", key)
        return {"status": "locked", "edition": "weekly_business", "key": key}
    try:
        return await _run_weekly_business(preview=False)
    except PipelineAbort as e:
        await _alert_admin(f"⚠️ Weekly aborted (not delivered): {e}")
        return {"status": "aborted", "reason": str(e), "edition": "weekly_business"}
    finally:
        await _release_run_lock(key)
