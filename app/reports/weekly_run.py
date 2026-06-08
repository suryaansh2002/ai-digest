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

from app.bot import telegram
from app.config import local_today, settings
from app.mailer import send_email
from app.digest.pipeline import PipelineAbort, _acquire_run_lock, _alert_admin, _release_run_lock
from app.reports.weekly import (
    WEEKLY_LOOKBACK_DAYS,
    collect_week_business,
    collect_week_tech,
    generate_weekly,
    persist_report,
    render_weekly_combined_pdf,
    render_weekly_email_cover,
    render_weekly_pdf,
    render_weekly_telegram_html,
    repair_grounding,
)
from app.reports.weekly_qa import judge_report

# Editions a weekly can cover, rendered Deep Tech first in the combined PDF.
WEEKLY_EDITIONS = ("tech", "business")
_EDITION_LABEL = {"tech": "Deep Tech", "business": "AI for Professionals"}
# Fallback tech profile for the admin/preview run when the admin has no tech profile of their own.
DEFAULT_TECH_PROFILE = {"role": "ml_engineer",
                        "subfields": ["llms_nlp", "agents", "inference_systems"], "depth": "deep"}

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
    profiles: dict                # edition -> that edition's questionnaire profile
    editions: list                # editions to deliver for this recipient (subset of WEEKLY_EDITIONS)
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


async def _admin_profiles() -> dict:
    """The admin's own per-edition profiles for the trial/preview run — their real business/tech
    profiles if signed up, else a representative business synthetic + the default tech profile, so
    the preview is realistic and exercises BOTH editions (and thus the combined PDF)."""
    from app.users.accounts import get_account_by_email
    from app.reports.profiles import SYNTHETIC_BUSINESS_PROFILES

    profiles = {"business": SYNTHETIC_BUSINESS_PROFILES["founder_strategic"],
                "tech": DEFAULT_TECH_PROFILE}
    email = _bare_email(settings.email_from)
    if email:
        acct = await get_account_by_email(email)
        own = (acct or {}).get("profile") or {}
        for ed in WEEKLY_EDITIONS:
            if own.get(ed):
                profiles[ed] = own[ed]
    return profiles


async def _weekly_targets(preview: bool) -> list[WeeklyTarget]:
    """Who receives this run, and which editions each gets. Preview / trial → admin only (both
    editions, for full QA coverage). Non-preview → every entitled account, delivering the editions
    they're subscribed to AND have a profile for (entitlement via accounts.is_entitled — the live
    billing toggle + comp + disabled)."""
    admin_chat = _admin_chat_id()
    admin_email = _bare_email(settings.email_from)

    if preview:
        return [WeeklyTarget("admin_preview", await _admin_profiles(), list(WEEKLY_EDITIONS),
                             email=admin_email, chat_id=admin_chat)]

    from app.users.accounts import is_entitled
    from app.db import accounts
    targets: list[WeeklyTarget] = []
    seen_chats: set[int] = set()
    async for a in accounts.find({"status": "active", "editions": {"$in": list(WEEKLY_EDITIONS)}}):
        if not is_entitled(a):   # canonical rule: runtime billing toggle + comp + disabled
            continue
        prof_map = a.get("profile") or {}
        eds = [e for e in WEEKLY_EDITIONS if e in (a.get("editions") or []) and prof_map.get(e)]
        if not eds:
            continue
        chat_id = a["_id"]
        targets.append(WeeklyTarget(a.get("email") or str(chat_id),
                                    {e: prof_map[e] for e in eds}, eds,
                                    email=a.get("email"), chat_id=chat_id))
        seen_chats.add(chat_id)
    # Admin also receives it during the trial (ongoing QA), unless already entitled above.
    if admin_chat and admin_chat not in seen_chats:
        targets.append(WeeklyTarget("admin", await _admin_profiles(), list(WEEKLY_EDITIONS),
                                    email=admin_email, chat_id=admin_chat))
    return targets


async def _generate_one(t: WeeklyTarget, edition: str, items: list[dict],
                        week_start: str, week_end: str, preview: bool) -> tuple:
    """Generate ONE edition's report for a target: synthesize → QA → (regenerate once on a QA hold,
    keep the better) → render its single-edition PDF → persist (non-preview). Returns
    (report, qa, pdf)."""
    profile = t.profiles[edition]
    report = await generate_weekly(profile, items, profile_key=t.key, edition=edition)
    qa = await judge_report(report)
    if not qa["passed"]:
        # 1) Targeted self-repair: if grounding flagged specific unsupported claims, ask the model to
        #    remove/fix ONLY those (cheaper + higher-yield than a blind rewrite).
        unsup = (qa.get("grounding") or {}).get("unsupported") or []
        if unsup:
            log.info("[weekly] %s/%s QA fail; self-repairing %d flagged claim(s)",
                     t.key, edition, len(unsup))
            rep_r = await repair_grounding(report, unsup)
            qa_r = await judge_report(rep_r)
            if qa_r["passed"]:
                report, qa = rep_r, qa_r
        # 2) Still failing → one fresh regenerate as a last resort before holding.
        if not qa["passed"]:
            log.info("[weekly] %s/%s still failing; regenerating once", t.key, edition)
            report2 = await generate_weekly(profile, items, profile_key=t.key, edition=edition)
            qa2 = await judge_report(report2)
            if qa2["passed"]:
                report, qa = report2, qa2
    try:
        pdf = render_weekly_pdf(report)
    except Exception as e:  # noqa: BLE001 - render needs system libs
        pdf = None
        log.warning("[weekly] PDF render unavailable for %s/%s: %s", t.key, edition, e)
    if not preview:
        await persist_report(report, week_start=week_start, week_end=week_end, recipient=t.key,
                             edition=edition, qa=qa, pdf=pdf,
                             recipient_chat_id=t.chat_id, recipient_email=t.email)
    return report, qa, pdf


async def _deliver(t: WeeklyTarget, *, pdf: bytes | None, filename: str, caption: str,
                   subject: str, cover_html: str, fallback_html: str) -> bool:
    """Deliver one artifact (single-edition or combined PDF) to a target's Telegram (document, or
    HTML fallback when WeasyPrint libs are missing) and email (cover + PDF attachment). True if any
    channel succeeded."""
    ok = False
    if t.chat_id:
        if pdf:
            if await telegram.send_document(pdf, filename, caption=caption, chat_id=t.chat_id):
                ok = True
        elif await telegram.send_long(fallback_html, chat_id=t.chat_id):
            ok = True
    if t.email:
        if pdf:
            if await send_email(t.email, subject, cover_html,
                                attachments=[(filename, pdf, "pdf")]):
                ok = True
        else:
            log.warning("[weekly] no PDF for %s; skipping email (needs the attachment)", t.key)
    return ok


async def _run_weekly_business(preview: bool) -> dict:
    # Collect each edition's week ONCE; reused across all recipients of that edition.
    pools = {"tech": await collect_week_tech(), "business": await collect_week_business()}
    log.info("[weekly] collected items: tech=%d business=%d (preview=%s)",
             len(pools["tech"]), len(pools["business"]), preview)
    if not any(pools.values()):
        if not preview:
            await _alert_admin("⚠️ Weekly: 0 items for the week in either edition; nothing generated.")
        return {"status": "no_items", "edition": "weekly", "preview": preview}

    targets = await _weekly_targets(preview)
    week_end = local_today().isoformat()
    week_start = (local_today() - timedelta(days=WEEKLY_LOOKBACK_DAYS)).isoformat()
    week_end_h = local_today().strftime("%b %d, %Y")
    tag = "🧪 TEST — " if preview else ""
    sent = held = failed = 0

    for t in targets:
        try:
            eds = [e for e in t.editions if pools.get(e)]   # only editions with items this week
            if not eds:
                continue
            results = {e: await _generate_one(t, e, pools[e], week_start, week_end, preview)
                       for e in eds}

            # Deliver the editions that PASS QA; hold only the ones that fail (a both-subscriber
            # still gets their good section if the other one holds — a partial beats nothing). The
            # held edition is persisted (above) + alerted for review.
            passing = [e for e in eds if results[e][1]["passed"]]
            failing = [e for e in eds if e not in passing]
            for e in failing:
                await _alert_admin(f"⚠️ Weekly held for review — <b>{t.key}</b> "
                                   f"({_EDITION_LABEL[e]}): {_qa_summary(results[e][1])}. "
                                   "Review/release it from /admin/ui.")
            if failing:
                held += 1
            if not passing:
                continue

            reports = [results[e][0] for e in passing]
            if len(passing) > 1:   # both editions passed → one combined PDF
                try:
                    pdf = render_weekly_combined_pdf(reports)
                except Exception as e:  # noqa: BLE001
                    pdf = None
                    log.warning("[weekly] combined PDF render unavailable for %s: %s", t.key, e)
                biz = next((r for r in reports if r.edition == "business"), reports[0])
                cover = render_weekly_email_cover(
                    biz, kicker="Deep Tech + AI for Professionals · Weekly", label="")
                fallback = "\n\n".join(render_weekly_telegram_html(r) for r in reports)
            else:                  # one edition (single-track, or the only one that passed)
                _, _, pdf = results[passing[0]]
                rep = reports[0]
                cover = render_weekly_email_cover(rep)
                fallback = render_weekly_telegram_html(rep)

            if await _deliver(t, pdf=pdf,
                              filename=f"Personalised AI Weekly Brief ({local_today().strftime('%d-%m')}).pdf",
                              caption=f"{tag}Your weekly AI briefing — {week_end_h}",
                              subject=f"{tag}Your Week in AI — {week_end_h}",
                              cover_html=cover, fallback_html=fallback):
                sent += 1
                if not preview:
                    from app.db import reports as reports_coll
                    for e in passing:
                        await reports_coll.update_one(
                            {"_id": f"{e}:{t.key}:{week_end}"}, {"$set": {"delivered": True}})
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
