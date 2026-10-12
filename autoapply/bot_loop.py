"""The persistent bot loop — search, route, write the cover letter, queue for
review, apply approvals, repeat. Adapted from the forked AutoApply's
bot/bot.py (see docs/architecture.md, "A run, step by step").

How it differs from the original:
  - No SocketIO — events are (a) logged, (b) written to Mongo as feed_events
    (autoapply.db.save_feed_event), and (c) for the events that need a human
    decision or are worth flagging, sent as a Telegram message
    (autoapply.telegram), some with inline Approve/Skip/Stop buttons that the
    bridge (autoapply.telegram_bridge) turns into Mongo review decisions.
  - No resume tailoring and no KB-assembly reuse path: the owner's real
    resume PDF is sent as-is, and only the cover letter is written per job
    (autoapply.ai_engine.generate_cover_letter, from the job description).
    See docs/decisions.md, "Base resume as-is".
  - Workday was added 2026-09-28 with sign-in handed to the owner (see
    apply/workday.py). SmartRecruiters has no applier: its apply form sits
    behind DataDome, which served a slider CAPTCHA even to real Chrome after
    three test loads — those jobs are recorded as manual.
  - Concurrency: `run_bot` runs on ONE worker thread for the run's lifetime
    (`start_loop` → `asyncio.to_thread`, driven by autoapply.control's runner
    on the owner's Mac), and reaches back into Mongo through `call_async`, a
    run_coroutine_threadsafe bridge onto the runner's event loop. Do not
    replace this with `asyncio.run()` calls scattered through the loop — that
    breaks the second Mongo call (motor's client binds to the loop it was
    created on).
  - Pause: /autoapply pause|resume (Telegram) writes a Mongo flag
    (autoapply.db.is_paused/set_paused), not in-process state — this loop
    polls that flag and mirrors it onto `BotState`, which is what actually
    blocks the thread (`_wait_while_paused`).
  - The daily limit and active hours are on the owner's local day
    (autoapply.schedule): `_roll_day` rebuilds `applied_today` from Mongo at
    midnight and on start, and `_process_queue` re-reads the count before
    every application, failing closed when Mongo can't be asked.
  - Nothing transient ends the loop: a failed cycle (Mongo blip, Telegram
    timeout, crashed browser) backs off and retries, including the startup
    steps (recovering interrupted applications, launching the browser).
"""
from __future__ import annotations

import asyncio
import logging
import os
import random
import socket
import re
import time
import uuid
from concurrent.futures import TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from autoapply import ai_engine, db as aa_db, dedup, screening, session_store
from autoapply.apply.ashby import AshbyApplier
from autoapply.apply.base import ApplyResult, BaseApplier
from autoapply.apply.greenhouse import GreenhouseApplier
from autoapply.apply.indeed import IndeedApplier
from autoapply.apply.lever import LeverApplier
from autoapply.apply.workday import WorkdayApplier
from autoapply.apply.linkedin import LinkedInApplier, resolve_apply_target
from autoapply.browser import BrowserManager, runs_headless
from autoapply.filter import ScoredJob, detect_ats, score_job
from autoapply.portal_auth import PortalAuthManager
from autoapply.schedule import day_start_utc, in_active_window, local_day, next_window_start
from autoapply.search.base import RawJob
from autoapply.search.indeed import IndeedSearcher
from autoapply.search.linkedin import LinkedInSearcher
from autoapply.state import bot_state as state

logger = logging.getLogger(__name__)

SEARCHERS = {
    "linkedin": LinkedInSearcher,
    "indeed": IndeedSearcher,
}

APPLIERS: dict[str, type[BaseApplier]] = {
    "linkedin": LinkedInApplier,
    "indeed": IndeedApplier,
    "greenhouse": GreenhouseApplier,
    "lever": LeverApplier,
    "ashby": AshbyApplier,
    "workday": WorkdayApplier,
}

LOCAL_DATA_DIR = Path(__file__).resolve().parent.parent / ".autoapply_local"

# Feed events important enough to interrupt the owner on Telegram, vs. ones
# that only go to the feed_events log (FOUND/FILTERED/GENERATING/APPLYING
# would be constant noise at any real volume).
# NEEDS_ANSWERS isn't here: autoapply.screening.request_answers sends its own
# per-question prompts.
NOTIFY_EVENTS = {"REVIEW", "LOGIN_REQUIRED", "APPLIED", "ERROR", "CAPTCHA", "NOTICE", "UNCONFIRMED"}


# Bound on every call_async(...) round trip, so a stalled Mongo/Telegram call
# surfaces as an error instead of silently blocking the worker thread forever
# (`.result()` has no timeout by default). Defensive — NOT the cause of the
# 2026-09-26 "hang", which turned out to be the loop correctly waiting at the
# review gate with nothing in the log saying so (`emit` now logs every step,
# and since 2026-09-28 the loop never waits on a review at all).
CALL_ASYNC_TIMEOUT_SECONDS = 45


class CallAsyncTimeout(Exception):
    """Raised when a call_async(...) round trip exceeds
    CALL_ASYNC_TIMEOUT_SECONDS — surfaces a hang as a clear, loggable error
    instead of silently blocking the worker thread."""


def _call_async_factory(loop: asyncio.AbstractEventLoop):
    def call_async(coro):
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        try:
            return future.result(timeout=CALL_ASYNC_TIMEOUT_SECONDS)
        except FuturesTimeoutError:
            # The coroutine may still complete later on the main loop; we
            # just stop waiting for it here rather than block forever.
            raise CallAsyncTimeout(
                f"call_async timed out after {CALL_ASYNC_TIMEOUT_SECONDS}s "
                f"waiting on {getattr(coro, '__qualname__', coro)!r}"
            )
    return call_async


def _notify_telegram(call_async, event_type: str, kwargs: dict) -> None:
    """Best-effort push through the TO-DO bot (corrected 2026-09-26 — this
    used to go through the digest bot, which was the wrong one; see
    docs/decisions.md's "Planned: AutoApply merge" section). Sent directly to
    `TODO_OWNER_USER_ID` as a chat_id (valid for a private chat — Telegram's
    chat_id equals the user's own user_id there), NOT broadcast to the to-do
    bot's other users. Never raises — a notification failure must not take
    down the bot loop."""
    try:
        from autoapply import telegram as todo_telegram
        from autoapply.config import settings as aa_settings

        owner_chat_id = aa_settings.owner_chat_id
        if not owner_chat_id:
            logger.warning("No owner chat id (AUTOAPPLY_OWNER_CHAT_ID / TODO_OWNER_USER_ID) — "
                           "cannot notify (event=%s)", event_type)
            return

        # Everything interpolated into parse_mode="HTML" must be escaped: a
        # single stray "<" or "&" (common in job titles and cover letters)
        # makes Telegram reject the WHOLE message — see autoapply.telegram.html_escape.
        esc = todo_telegram.html_escape
        job_title = esc(kwargs.get("job_title") or "")
        company = esc(kwargs.get("company") or "")
        message = esc(kwargs.get("message") or "")

        if event_type == "REVIEW":
            token = kwargs.get("review_token") or ""
            apply_url = kwargs.get("apply_url") or ""
            # The resume is the owner's own PDF, sent as-is for every job, so
            # it's named rather than attached to every review.
            resume_path = kwargs.get("resume_path")
            resume_note = f"\nResume: {esc(Path(resume_path).name)}" if resume_path else ""
            if kwargs.get("similar_to"):
                resume_note += f"\n⚠️ Similar to one you already have: {esc(kwargs['similar_to'])}"
            cover = kwargs.get("cover_letter") or ""
            app_id = kwargs.get("application_id")
            def review_text(cover_chars: int) -> str:
                cover_block = (f"\n\n<b>Cover letter:</b>\n{esc(cover[:cover_chars])}"
                               if cover else "\n\n(no cover letter)")
                return (
                    f"<b>Review needed</b> (#{app_id})\n{job_title} at {company}\n"
                    f"Score: {kwargs.get('match_score')} · Applies via: {esc(kwargs.get('apply_via') or '?')}\n"
                    f'<a href="{esc(apply_url)}">Open job posting</a>'
                    f"{resume_note}{cover_block}"
                    f"\n\n<i>The bot keeps searching meanwhile; approved jobs are applied in order. "
                    f"Lost these buttons? /autoapply approve {app_id}</i>"
                )

            # Shorten the RAW cover letter, never the finished HTML: cutting
            # the message (it used to be `[:4000]`) could split an "&amp;" and
            # Telegram then rejects the whole message — the review was left
            # pending with no buttons.
            text = review_text(1500)
            for cover_chars in (1000, 500, 0):
                if len(text) <= 4000:
                    break
                text = review_text(cover_chars)
            kb = {"inline_keyboard": [[
                {"text": "✅ Approve", "callback_data": f"aa_review:approve:{token}"},
                {"text": "⏭ Skip", "callback_data": f"aa_review:skip:{token}"},
                {"text": "🛑 Stop", "callback_data": f"aa_review:stop:{token}"},
            ]]}
            call_async(todo_telegram.send_message(owner_chat_id, text, reply_markup=kb, parse_mode="HTML"))
        elif event_type == "LOGIN_REQUIRED":
            text = (
                f"<b>Login required</b> at {esc(kwargs.get('domain') or '')}\n"
                f"Log in manually in the browser window, then tap Done."
            )
            kb = {"inline_keyboard": [[
                {"text": "✅ I've logged in", "callback_data": "aa_login:done"},
                {"text": "⏭ Skip", "callback_data": "aa_login:skip"},
            ]]}
            call_async(todo_telegram.send_message(owner_chat_id, text, reply_markup=kb, parse_mode="HTML"))
        elif event_type in ("APPLIED", "ERROR", "CAPTCHA", "NOTICE", "UNCONFIRMED"):
            job_part = f"{job_title} @ {company}: " if job_title else ""
            caption = f"<b>AutoApply</b> [{event_type}] {job_part}{message}"
            screenshot = kwargs.get("screenshot")
            if screenshot:
                call_async(todo_telegram.send_photo(owner_chat_id, screenshot, caption=caption))
            else:
                call_async(todo_telegram.send_message(owner_chat_id, caption, parse_mode="HTML"))
    except Exception:
        logger.warning("Telegram notify failed for %s", event_type, exc_info=True)


def _capture_failure_screenshot(page, call_async, platform: str, external_id: str) -> bytes | None:
    """Screenshot the page at the moment an apply attempt failed — the error
    message alone ("submit button not found") gives no way to tell selector
    drift from a slow page from a genuinely changed form. Stored in GridFS
    (autoapply.session_store) for later inspection AND attached directly to
    the Telegram failure notification (see _notify_telegram) so there's no
    extra step to actually look at it. Best-effort: a screenshot failure
    must not itself fail the application-processing flow."""
    try:
        png_bytes = page.screenshot(full_page=False)
    except Exception as e:
        logger.warning("Failed to capture failure screenshot: %s", e)
        return None

    try:
        from autoapply import session_store
        key = f"{platform}_{external_id}_{int(time.time())}.png"
        call_async(session_store.save_blob("apply_screenshots", key, png_bytes))
    except Exception as e:
        logger.warning("Failed to store failure screenshot: %s", e)

    return png_bytes


def _wait_while_paused(call_async) -> None:
    """Block while paused — via Telegram's Mongo flag or the in-process
    review/login gates having left the state paused — checking periodically."""
    while not state.stop_flag:
        if call_async(aa_db.is_paused()):
            if state.status != "paused":
                state.pause()
            time.sleep(2)
            continue
        if state.status == "paused":
            state.resume()
        return


def _interruptible_sleep(seconds: int) -> None:
    for _ in range(seconds):
        if state.stop_flag:
            return
        time.sleep(1)


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _plain_to_html(text: str) -> str:
    escaped = _esc(text)
    paragraphs = escaped.split("\n\n")
    if len(paragraphs) > 1:
        return "\n".join(f"<p>{p.strip()}</p>" for p in paragraphs if p.strip())
    return escaped.replace("\n", "<br>\n")


def _save_job_description(scored: ScoredJob, profile_dir: Path) -> Path | None:
    """Save the job description as a local HTML file (Playwright/appliers
    need real paths; GridFS mirroring for a real Render deploy is Phase 6)."""
    try:
        desc_dir = profile_dir / "job_descriptions"
        desc_dir.mkdir(parents=True, exist_ok=True)

        safe_company = re.sub(r"[^a-zA-Z0-9]+", "-", scored.raw.company).strip("-").lower()
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        base_name = f"{scored.raw.external_id[:8]}_{safe_company}_{date_str}"
        desc_path = desc_dir / f"{base_name}.html"

        html = (
            "<!DOCTYPE html>\n<html lang='en'>\n<head>\n<meta charset='utf-8'>\n"
            f"<title>{_esc(scored.raw.title)} — {_esc(scored.raw.company)}</title>\n"
            "</head>\n<body>\n"
            f"<h1>{_esc(scored.raw.title)}</h1>\n"
            f"<div>{_esc(scored.raw.company)} | {_esc(scored.raw.location or '')} | "
            f"{_esc(scored.raw.salary or '')}</div>\n"
            f"<div>{_plain_to_html(scored.raw.description)}</div>\n"
            f"<hr><p>Source: <a href='{_esc(scored.raw.apply_url)}'>{_esc(scored.raw.apply_url)}</a>"
            f" | Saved {date_str}</p>\n</body>\n</html>"
        )
        desc_path.write_text(html, encoding="utf-8")
        return desc_path
    except Exception as e:
        logger.warning("Failed to save job description: %s", e)
        return None


def _base_resume(config, profile_dir: Path) -> Path | None:
    """The owner's resume PDF, sent as-is with every application: the
    configured path (an absolute path on the Mac), else the copy restored
    into this machine's profile dir — on a cloud instance the configured
    path doesn't exist."""
    for candidate in (config.profile.fallback_resume_path, profile_dir / "base_resume.pdf"):
        if candidate and Path(candidate).exists():
            return Path(candidate)
    return None


class CoverLetterUnavailable(RuntimeError):
    """The cover letter couldn't be written for a reason that has nothing to
    do with the job: the LLM provider answered 429/5xx, the network was down,
    the key was rejected. The job must be left for a later cycle, not queued
    for review with an empty letter (live 2026-10-12: a Groq 429 did that)."""


def _prepare_docs(scored: ScoredJob, config, profile_dir: Path):
    """The documents for one job: the owner's resume PDF as-is, plus a cover
    letter written from the job description (validated — see
    ai_engine.generate_cover_letter).

    Returns (resume_path, cl_path, cover_letter_text). resume_path is None
    only when there is no resume PDF at all; the caller must skip the job
    then, not apply without one. If the cover letter fails validation
    (GenerationRejected), the configured template (possibly empty) is used —
    never an unvalidated generation. Any other failure (a transport error,
    not a verdict on the letter) raises CoverLetterUnavailable so the job is
    retried later instead of going out letterless.
    """
    resume_path = _base_resume(config, profile_dir)
    cl_path = None
    cover_letter_text = ""

    if not config.bot.cover_letter_enabled:
        return resume_path, cl_path, cover_letter_text

    try:
        cl_path = ai_engine.generate_cover_letter(
            job=scored,
            profile=config.profile,
            experience_dir=profile_dir / "experiences",
            output_dir=profile_dir / "cover_letters",
            llm_config=config.llm,
        )
        cover_letter_text = cl_path.read_text(encoding="utf-8")
    except ai_engine.GenerationRejected as e:
        logger.warning("Cover letter rejected for %s: %s", scored.raw.company, e)
        cl_path = None
        cover_letter_text = config.bot.cover_letter_template or ""
    except Exception as e:
        logger.warning("Cover letter generation failed for %s (%s: %s) — leaving the job for a "
                       "later cycle", scored.raw.company, type(e).__name__, e)
        raise CoverLetterUnavailable(f"{type(e).__name__}: {e}") from e

    return resume_path, cl_path, cover_letter_text


def _check_login_wall(page, call_async) -> ApplyResult | None:
    """Detect a login wall at the page's CURRENT url and try stored
    credentials. Returns an ApplyResult (login_required, or auto-login
    failure) if the caller should stop here, or None if clear to proceed."""
    if not PortalAuthManager.detect_login_wall(page):
        return None

    auth_mgr = PortalAuthManager(call_async)
    domain = PortalAuthManager.extract_domain(page.url)
    portal_type = PortalAuthManager.detect_portal_type(page.url)

    logger.info("Login wall detected at %s (domain: %s)", page.url, domain)

    if auth_mgr.get_credential(domain):
        if auth_mgr.try_auto_login(page, domain, portal_type):
            logger.info("Auto-login succeeded for %s", domain)
            return None
        return ApplyResult(
            success=False, login_required=True,
            login_domain=domain, login_portal_type=portal_type,
            error_message=f"Auto-login failed at {domain}",
        )
    return ApplyResult(
        success=False, login_required=True,
        login_domain=domain, login_portal_type=portal_type,
        error_message=f"Login required at {domain} (first visit)",
    )


def _run_applier(platform: str, scored, resume_path, cover_letter_text, config, page,
                 dry_run: bool = False) -> ApplyResult:
    applier_cls = APPLIERS.get(platform)
    if not applier_cls:
        return ApplyResult(
            success=False, manual_required=True,
            error_message=f"No applier for platform: {platform}",
        )
    applier = applier_cls(page, dry_run=dry_run)
    return applier.apply(scored, resume_path, cover_letter_text, config.profile)


def _apply_to_job(scored, resume_path, cover_letter_text, config, page, call_async,
                  platform: str | None = None, dry_run: bool = False):
    """Apply to a job via the appropriate platform applier, with portal-auth
    login-wall detection/auto-login. `platform` is the routing decision made
    before review (_resolve_apply_target); falls back to the URL.

    Indeed sometimes hands off to an external ATS mid-flow (not at the
    initial apply_url) — detect_ats() on that original URL can't see the
    hand-off coming, so IndeedApplier just reports manual_required. Rather
    than give up there (a real gap in the original tool), re-detect the ATS
    from wherever the page actually ended up and retry once with the
    matching applier — checking for a NEW login wall on that domain too,
    since the redirect can land somewhere with its own auth requirements.
    """
    platform = platform or detect_ats(scored.raw.apply_url) or scored.raw.platform

    try:
        page.goto(scored.raw.apply_url, wait_until="domcontentloaded", timeout=30000)
    except Exception as e:
        logger.warning("Navigation failed for %s: %s", scored.raw.apply_url, e)

    login_result = _check_login_wall(page, call_async)
    if login_result:
        return login_result

    result = _run_applier(platform, scored, resume_path, cover_letter_text, config, page, dry_run)

    if (
        platform == "indeed"
        and result.manual_required
        and "external ats" in (result.error_message or "").lower()
    ):
        redirected_platform = detect_ats(page.url)
        if redirected_platform and redirected_platform != "indeed":
            logger.info(
                "Indeed redirected to %s (%s) — retrying with the matching applier",
                redirected_platform, page.url,
            )
            login_result = _check_login_wall(page, call_async)
            if login_result:
                return login_result
            result = _run_applier(redirected_platform, scored, resume_path, cover_letter_text,
                                  config, page, dry_run)

    return result


APPLY_VIA_LABELS = {
    "linkedin": "LinkedIn Easy Apply",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "indeed": "Indeed Apply",
    "workday": "Workday (needs your sign-in per company)",
}

# Why a known ATS without an applier is manual — shown in /autoapply manual.
MANUAL_ATS_REASONS = {
    "smartrecruiters": "SmartRecruiters (bot-protected — apply by hand)",
    "taleo": "Taleo (no applier)",
    "icims": "iCIMS (no applier)",
}


def _classify_external(url: str) -> tuple[str, str, str]:
    """Route an external application URL: a supported ATS gets its applier,
    anything else is manual with the domain as the reason."""
    ats = detect_ats(url)
    if ats in APPLIERS:
        return ats, url, ""
    domain = urlparse(url).hostname or url
    name = MANUAL_ATS_REASONS.get(ats, domain)
    return ats or "external", url, f"external application on {name}"


# Platform marker for an Indeed job whose company-site link is a sign-in
# link: the destination can't be known until the browser is signed in to
# Indeed. Deliberately NOT recorded (so it's re-evaluated after sign-in).
INDEED_SIGNIN_NEEDED = "indeed_signin_needed"


def _is_indeed_host(host: str) -> bool:
    return host == "indeed.com" or host.endswith(".indeed.com")


def _follow_redirect_in_new_tab(page, url: str, timeout_s: float = 20) -> str:
    """Open an indeed.com redirect link (Indeed's "Apply on company site") in
    a new tab — what clicking it does — and return where it ends up. The
    shared page stays on the search results."""
    tab = page.context.new_page()
    try:
        tab.goto(url, wait_until="domcontentloaded", timeout=30000)
        deadline = time.time() + timeout_s
        while _is_indeed_host(urlparse(tab.url).hostname or "") and time.time() < deadline:
            time.sleep(1)
        return tab.url
    finally:
        try:
            tab.close()
        except Exception:
            pass


def _resolve_indeed_target(page, url: str) -> tuple[str, str, str]:
    """The Indeed searcher stores the detail pane's apply link as apply_url
    (see autoapply/search/indeed.py); decide from it who can submit."""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if host == "smartapply.indeed.com":
        return "indeed", url, ""  # "Apply now" — Indeed's own apply flow
    if not _is_indeed_host(host):
        return _classify_external(url)
    if host == "secure.indeed.com" and "/auth" in parsed.path:
        return (INDEED_SIGNIN_NEEDED, url,
                "the bot's browser isn't signed in to Indeed, so 'Apply on company site' "
                "can't be followed")
    if parsed.path.startswith("/viewjob"):
        return "unknown", url, "no apply button on the Indeed listing (closed posting?)"

    try:
        final = _follow_redirect_in_new_tab(page, url)
    except Exception as e:
        logger.warning("Following Indeed apply link %s failed: %s", url, e)
        return "external", url, "Indeed's company-site link couldn't be followed"
    time.sleep(random.uniform(3, 8))
    if _is_indeed_host(urlparse(final).hostname or ""):
        return "external", final, "Indeed's company-site link didn't leave indeed.com"
    return _classify_external(final)


def _resolve_apply_target(page, scored) -> tuple[str, str, str]:
    """Work out, BEFORE generating documents or asking for review, which
    applier would actually submit this job. Returns (platform, url, reason);
    `platform not in APPLIERS` means the bot can't submit it at all, with
    `reason` saying why. LinkedIn needs a page visit (its apply_url is always
    a linkedin.com page, whatever LinkedIn hands off to); Indeed's apply_url
    is the detail pane's apply link, followed in a new tab when it's a
    company-site redirect; anything else is decided from the URL."""
    if scored.raw.platform == "indeed":
        return _resolve_indeed_target(page, scored.raw.apply_url)
    if scored.raw.platform != "linkedin":
        url = scored.raw.apply_url
        return detect_ats(url) or scored.raw.platform, url, ""

    kind, url = resolve_apply_target(page, scored.raw.apply_url)
    time.sleep(random.uniform(4, 10))  # a job-page view, paced like the searches
    if kind in ("easy_apply", "login_required"):
        return "linkedin", url, ""
    if kind == "closed":
        return "closed", url, "the posting is closed (no longer accepting applications)"
    if kind == "external":
        return _classify_external(url)
    if kind == "external_unresolved":
        return "external", url, "external application with no followable link"
    return "unknown", url, "no Easy Apply or company-website apply control found (closed posting?)"


def _searchable_platforms(config) -> list[str]:
    """Enabled platforms that have a searcher. Indeed is included even when
    the bot runs headless: it gets a visible window of its own (_headless_for)."""
    return [p for p in config.bot.enabled_platforms if p in SEARCHERS]


def _headless_for(config, platform: str | None) -> bool:
    """Browser mode for one platform's search/apply. Indeed blocks every
    headless browser, on search and on the application form (verified
    2026-10-02), so it always gets a visible window; everything else follows
    the headless setting (owner's choice 2026-10-02: LinkedIn headless,
    Indeed-only window)."""
    if platform == "indeed":
        return False
    return runs_headless(config)


def _page_in_mode(browser, page, headless: bool):
    """A live page in the requested mode, switching the browser if needed."""
    if browser.headless != headless:
        browser.use_mode(headless)
        page = None
    return _healthy_page(browser, page)


def _record_manual(call_async, scored, url: str, reason: str, status: str = "manual_required") -> None:
    """Record a job the bot can't submit as manual_required (with the real
    application link), so it dedups next cycle and can be applied to by hand.
    No cover letter is written for these — no LLM spend for a submission
    the bot won't make. The description is kept so /autoapply letter <id>
    can write one on demand."""
    try:
        call_async(aa_db.save_application(
            external_id=scored.raw.external_id,
            platform=scored.raw.platform,
            job_title=scored.raw.title,
            company=scored.raw.company,
            location=scored.raw.location,
            salary=scored.raw.salary,
            apply_url=url,
            match_score=scored.score,
            resume_path=None,
            cover_letter_path=None,
            cover_letter_text=None,
            status=status,
            error_message=f"Apply manually: {reason}" if status == "manual_required" else reason,
            extra={"description": scored.raw.description},
        ))
    except Exception as e:
        logger.warning("Failed to record manual job %s: %s", scored.raw.external_id, e)


def _queue_application(call_async, scored, *, status, target_platform, apply_via,
                       resume_path, cl_path, cover_letter_text, description_path,
                       review_token=None) -> int | None:
    """Record an application in the review queue: "pending_review"
    (awaiting the owner's tap) or, in full_auto, straight to "approved"."""
    try:
        extra = {
            "review_token": review_token,
            "target_platform": target_platform,
            "apply_via": apply_via,
            "description": scored.raw.description,
        }
        if status == "approved":
            extra["reviewed_at"] = datetime.now(timezone.utc)
        app_id = call_async(aa_db.save_application(
            external_id=scored.raw.external_id,
            platform=scored.raw.platform,
            job_title=scored.raw.title,
            company=scored.raw.company,
            location=scored.raw.location,
            salary=scored.raw.salary,
            apply_url=scored.raw.apply_url,
            match_score=scored.score,
            resume_path=str(resume_path) if resume_path else None,
            cover_letter_path=str(cl_path) if cl_path else None,
            cover_letter_text=cover_letter_text,
            status=status,
            error_message=None,
            description_path=str(description_path) if description_path else None,
            extra=extra,
        ))
        if app_id and resume_path and Path(resume_path).exists():
            # A cloud disk can be wiped between review and approval (restart,
            # redeploy): keep the exact PDF this review was made with in
            # Mongo too (see _resume_for).
            try:
                call_async(session_store.save_tailored_resume(app_id, Path(resume_path).read_bytes()))
            except Exception as e:
                logger.warning("Couldn't store resume for #%s in Mongo: %s", app_id, e)
        return app_id
    except Exception as e:
        logger.error("Failed to queue application %s: %s", scored.raw.external_id, e)
        return None


_task: asyncio.Task | None = None


def is_running() -> bool:
    return _task is not None and not _task.done()


async def start_loop(overrides: dict | None = None) -> bool:
    """Start the bot loop as a background task on THIS event loop, running
    `run_bot` on a worker thread. Returns False if already running. Not
    auto-started at app boot — an explicit `/autoapply start` in Telegram is
    required, since even "review" mode means real applications can go out
    once each one is approved."""
    global _task
    if is_running():
        return False
    loop = asyncio.get_running_loop()
    _task = asyncio.create_task(asyncio.to_thread(run_bot, loop, overrides=overrides))
    _task.add_done_callback(_log_task_failure)
    return True


def _log_task_failure(task: asyncio.Task) -> None:
    """A crash before run_bot's own try/except (e.g. no db connection) used
    to vanish as an unretrieved task exception — the loop just never ran."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error("AutoApply bot loop died: %r", exc, exc_info=exc)


async def stop_loop() -> bool:
    """Signal the loop to stop and wait for its worker thread to exit.
    Returns False if it wasn't running."""
    global _task
    if not is_running():
        return False
    state.stop()
    assert _task is not None
    await _task
    return True


LOGIN_WAIT_SECONDS = 15 * 60   # how long a login gate waits before giving up
IDLE_SLICE_SECONDS = 60        # idle sleep granularity (wakes early on notify_work)

# Outcomes of _handle_found_job that tell the search loop to stop this cycle.
QUEUE_FULL = "queue_full"
RUN_CAP_REACHED = "run_cap_reached"
QUEUED = "queued"
# Neither recorded nor skipped for the run: the job comes back next cycle
# (the LLM provider was unreachable — see CoverLetterUnavailable).
RETRY_LATER = "retry_later"


def _roll_day(config, call_async) -> None:
    """New local day -> fresh counters, with applied_today rebuilt from Mongo
    (so neither midnight nor a restart resets the daily limit early)."""
    tz = config.bot.timezone
    today = local_day(tz)
    if state.day == today:
        return
    try:
        applied = call_async(aa_db.count_applied_since(day_start_utc(tz)))
    except Exception as e:
        logger.warning("Couldn't count today's applications (%s) — assuming 0", e)
        applied = 0
    if state.roll_day(today, applied):
        logger.info("New day %s (%s): %d application(s) already submitted today",
                    today, tz, applied)


def _in_window(config) -> bool:
    return in_active_window(config.bot.schedule, config.bot.timezone)


def _wait_until_active(config, call_async) -> None:
    """Outside the configured active hours: do nothing (no searching, no
    applying — approvals stay queued) until the window opens or we're stopped."""
    opens = next_window_start(config.bot.schedule, config.bot.timezone)
    logger.info("Outside active hours — sleeping until %s", opens.isoformat() if opens else "?")
    try:
        call_async(aa_db.write_heartbeat(
            status="outside_active_hours", applications_today=state.applied_today,
        ))
    except Exception as e:
        logger.warning("Failed to write heartbeat: %s", e)
    state.set_status("outside_active_hours")
    while not state.stop_flag and not _in_window(config):
        state.wait_for_work(IDLE_SLICE_SECONDS)
    state.set_status("running")


def _status_for(result: ApplyResult) -> str:
    if result.success:
        return "applied"
    if result.submit_clicked:
        return "unconfirmed"  # clicked Submit, no confirmation: a human must check
    if result.closed:
        return "closed"
    if result.needs_answers:
        return "needs_answers"
    if result.login_required:
        return "login_required"
    if result.manual_required:
        return "manual_required"
    return "error"


def _resume_for(app, call_async) -> Path | None:
    """The approved application's resume PDF — restored from Mongo if this
    machine's copy is gone. None means no resume: appliers then refuse."""
    path = Path(app.resume_path) if app.resume_path else None
    if path is not None and path.exists():
        return path
    try:
        data = call_async(session_store.load_tailored_resume(app.id))
    except Exception as e:
        logger.warning("Couldn't load resume for #%s from Mongo: %s", app.id, e)
        data = None
    if not data:
        return None
    restored = LOCAL_DATA_DIR / "profile" / "resumes" / f"restored_{app.id}.pdf"
    restored.parent.mkdir(parents=True, exist_ok=True)
    restored.write_bytes(data)
    return restored


LINKEDIN_SESSION_MESSAGE = (
    "🔑 LinkedIn session expired — the bot can't sign in by itself on the server (no "
    "browser window there). On your Mac, run:\n"
    "python scripts/login.py linkedin\n"
    "Sign in; the window closes by itself and the session uploads. Then send "
    "/autoapply stop and /autoapply start. Approved LinkedIn jobs wait in the queue "
    "until then; searching continues."
)


def _check_linkedin_session(page, emit) -> bool:
    """Is the browser signed in to LinkedIn? One feed visit. Applying via
    LinkedIn waits (stays queued) while this is False."""
    try:
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=30000)
        time.sleep(2)
        url = page.url.lower()
        ok = not any(marker in url for marker in ("/login", "authwall", "/signup", "checkpoint", "uas/"))
    except Exception as e:
        logger.warning("LinkedIn session check failed to load (%s) — assuming OK", e)
        return state.linkedin_session_ok is not False
    if not ok and state.linkedin_session_ok is not False:
        emit("NOTICE", platform="linkedin", message=LINKEDIN_SESSION_MESSAGE)
    if ok and state.linkedin_session_ok is False:
        emit("NOTICE", platform="linkedin", message="✅ LinkedIn session is valid again — applying resumes.")
    state.linkedin_session_ok = ok
    return ok


def _apply_queued(app, config, page, call_async, emit, headless: bool | None = None) -> None:
    """Apply one approved application from the queue and record the outcome.
    `headless` is the mode of `page`'s browser (default: the setting)."""
    if headless is None:
        headless = runs_headless(config)
    raw = RawJob(
        title=app.job_title, company=app.company, location=app.location or "",
        salary=app.salary, description=app.description or "", apply_url=app.apply_url,
        platform=app.platform, external_id=app.external_id, posted_at=None,
    )
    scored = ScoredJob(id=str(app.id), raw=raw, score=app.match_score,
                       pass_filter=True, skip_reason=None)
    resume_path = _resume_for(app, call_async)
    cover_letter_text = app.cover_letter_text or ""
    platform = app.target_platform or detect_ats(app.apply_url) or app.platform
    job = dict(job_title=raw.title, company=raw.company, platform=raw.platform)
    # Answers given in Telegram since the loop started count now.
    try:
        config.profile.screening_answers = call_async(aa_db.get_screening_answers())
    except Exception as e:
        logger.warning("Couldn't reload screening answers: %s", e)

    emit("APPLYING", **job, message=f"Applying via {APPLY_VIA_LABELS.get(platform, platform)}...")
    result = _apply_to_job(scored, resume_path, cover_letter_text, config, page, call_async,
                           platform=platform)

    if result.login_required and headless:
        domain = result.login_domain or "unknown"
        if "linkedin" in domain or platform == "linkedin":
            if state.linkedin_session_ok is not False:
                emit("NOTICE", platform="linkedin", message=LINKEDIN_SESSION_MESSAGE)
            state.linkedin_session_ok = False
            result.error_message = (f"LinkedIn session expired — after re-uploading it, "
                                    f"/autoapply retry {app.id}")
        else:
            result.error_message = (f"Sign-in needed at {domain}, which needs a visible browser "
                                    f"(run in watch mode), then /autoapply retry {app.id}")
    elif result.login_required:
        domain = result.login_domain or "unknown"
        emit("LOGIN_REQUIRED", **job, domain=domain,
             portal_type=result.login_portal_type or "generic",
             message=f"Login required at {domain}")
        state.begin_login_gate(domain, result.login_portal_type or "generic", raw.apply_url)
        decision = state.wait_for_login(timeout=LOGIN_WAIT_SECONDS)
        if decision == "done":
            result = _apply_to_job(scored, resume_path, cover_letter_text, config, page,
                                   call_async, platform=platform)
        elif decision != "stop":
            result.error_message = (f"Login at {domain} not completed ({decision}) — sign in, "
                                    f"then /autoapply retry {app.id}")

    status = _status_for(result)
    if status in aa_db.SUBMITTED_STATUSES:
        # Submit was clicked (applied, or unconfirmed): count it toward the
        # day's limit BEFORE the write, so a Mongo failure here can't hand
        # out an extra application.
        state.increment_applied()
    _finish_with_retry(call_async, app.id, status, result.error_message)

    if status == "applied":
        emit("APPLIED", **job, message=f"Applied to {raw.title} at {raw.company} (#{app.id})")
        return
    state.increment_errors()
    shot = None
    if status in ("unconfirmed", "error") or result.captcha_detected:
        shot = _capture_failure_screenshot(page, call_async, raw.platform, raw.external_id)
    if status == "unconfirmed":
        emit("UNCONFIRMED", **job, screenshot=shot,
             message=f"{result.error_message} (#{app.id}) — NOT retried automatically")
    elif status == "needs_answers":
        emit("NEEDS_ANSWERS", **job,
             message=f"#{app.id} needs answers: {'; '.join(q['text'] for q in result.needs_answers)}")
        screening.request_answers(call_async, app.id, f"{raw.title} @ {raw.company}",
                                  result.needs_answers)
    elif status == "closed":
        emit("NOTICE", **job, message=f"Not applied (#{app.id}): the posting has closed.")
    elif result.captcha_detected:
        emit("CAPTCHA", **job, screenshot=shot, message=f"CAPTCHA at {raw.company} (#{app.id})")
    elif status == "manual_required":
        emit("MANUAL", **job, message=f"{result.error_message} (#{app.id}) — see /autoapply manual")
    else:
        emit("ERROR", **job, screenshot=shot,
             message=f"{result.error_message or 'Application failed'} (#{app.id})")


# Recording an outcome after a real Submit must not depend on one Mongo
# round trip (live 2026-10-12: "No primary available for writes" right after
# a submission left the doc `applying`, lost the count and the notice).
FINISH_ATTEMPTS = 3
FINISH_RETRY_SECONDS = 3


def _finish_with_retry(call_async, app_id: int, status: str, error_message: str | None) -> bool:
    """finish_application with a short, bounded retry (it's idempotent).
    Returns whether it was persisted; a final failure is logged loudly, and
    the caller carries on (the count is already in memory, the notice still
    goes out, and recover_interrupted marks the doc next cycle)."""
    for attempt in range(1, FINISH_ATTEMPTS + 1):
        try:
            call_async(aa_db.finish_application(app_id, status, error_message))
            return True
        except Exception as e:
            if attempt < FINISH_ATTEMPTS:
                logger.warning("Couldn't record #%s as %s (attempt %d/%d: %s) — retrying in %ds",
                               app_id, status, attempt, FINISH_ATTEMPTS, e, FINISH_RETRY_SECONDS)
                _interruptible_sleep(FINISH_RETRY_SECONDS)
            else:
                logger.error("Couldn't record #%s as %s after %d attempts (%s) — the doc stays "
                             "'applying' until the next cycle marks it unconfirmed; check it by hand",
                             app_id, status, FINISH_ATTEMPTS, e)
    return False


REVERIFY_PER_CYCLE = 3
REVERIFY_MAX_AGE_DAYS = 7


def _reverify_unconfirmed(page, call_async, emit) -> int:
    """Read-only: re-check recent `unconfirmed` LinkedIn applications on their
    job page, and mark the ones LinkedIn shows as submitted `applied`. Three
    real submissions (#38, #41, #59) were left unconfirmed by a slow page and
    needed checking by hand. Never resubmits anything. Returns how many were
    confirmed."""
    from autoapply.apply.linkedin import LinkedInApplier
    try:
        apps = call_async(aa_db.get_unconfirmed(platform="linkedin", max_age_days=REVERIFY_MAX_AGE_DAYS,
                                                limit=REVERIFY_PER_CYCLE))
    except Exception as e:
        logger.warning("Couldn't list unconfirmed applications: %s", e)
        return 0
    confirmed = 0
    for app in apps:
        if state.stop_flag:
            break
        if not LinkedInApplier(page, dry_run=True).confirm_on_job_page(app.apply_url, attempts=1):
            continue
        call_async(aa_db.mark_unconfirmed_applied(
            app.id, "Verified later on the LinkedIn job page (Application status)"))
        confirmed += 1
        emit("APPLIED", job_title=app.job_title, company=app.company, platform=app.platform,
             message=f"Confirmed after all: applied to {app.job_title} at {app.company} (#{app.id}) — "
                     "LinkedIn's job page shows it as submitted")
    return confirmed


def _unappliable_targets(config, headless: bool | None = None) -> list[str]:
    """Target platforms whose approved applications must WAIT (not fail) in a
    browser of this mode: LinkedIn while its session is expired; Indeed in a
    headless browser (it's applied in its own window instead) or while it's
    backing off after a challenge page."""
    if headless is None:
        headless = runs_headless(config)
    out = ["linkedin"] if state.linkedin_session_ok is False else []
    if headless or _indeed_backing_off():
        out.append("indeed")
    return out


# After a challenge page, Indeed isn't contacted for this long: hitting it
# again every cycle is what escalates a flag on the IP (2026-10-02: a headless
# "Blocked" hit was followed by "Verify you are human" for headed Chrome).
INDEED_CHALLENGE_BACKOFF_SECONDS = 6 * 3600


def _indeed_backing_off() -> bool:
    return time.monotonic() < state.indeed_backoff_until


def _after_indeed_challenge(emit) -> None:
    state.indeed_backoff_until = time.monotonic() + INDEED_CHALLENGE_BACKOFF_SECONDS
    hours = INDEED_CHALLENGE_BACKOFF_SECONDS // 3600
    emit("NOTICE_ONCE", platform="indeed", message=(
        f"⚠️ Indeed is showing a \"Verify you are human\" check to the bot's browser. The bot "
        f"doesn't solve those: it's leaving Indeed alone for {hours}h (searches and Indeed "
        f"applications wait); LinkedIn carries on. To clear it now, on the Mac: "
        f"python scripts/login.py indeed --verify, and tick the box yourself."))


def _process_queue(config, page, call_async, emit, headless: bool | None = None,
                   renew_lock=lambda: None) -> int:
    """Apply every approved application the day's limit and schedule allow,
    that `page` can apply (`headless`: its browser's mode, default the
    setting — Indeed ones wait for the Indeed window). Returns how many were
    attempted. `renew_lock` keeps the loop lease alive: applying a queue can
    outlast its 10-minute TTL."""
    if headless is None:
        headless = runs_headless(config)
    attempted = 0
    limit_logged = False
    while not state.stop_flag:
        renew_lock()
        if call_async(aa_db.is_paused()):
            break
        _roll_day(config, call_async)
        if not _in_window(config):
            break
        try:  # live: /autoapply set per_day N takes effect within a minute
            live_limit = call_async(aa_db.get_daily_limit())
            if live_limit:
                config.bot.max_applications_per_day = live_limit
        except Exception as e:
            logger.debug("Couldn't refresh the daily limit: %s", e)
        # The count comes from Mongo before EVERY application (another
        # process, an earlier run today), never only from memory; and if
        # Mongo can't say, the limit is treated as reached (fail closed).
        try:
            state.sync_applied(call_async(aa_db.count_applied_since(day_start_utc(config.bot.timezone))))
        except Exception as e:
            logger.warning("Couldn't count today's applications (%s) — treating the daily limit as "
                           "reached until Mongo answers", e)
            break
        if state.applied_today >= config.bot.max_applications_per_day:
            waiting = call_async(aa_db.count_status("approved"))
            if waiting and not limit_logged:
                logger.info("Daily limit (%d) reached — approved applications wait for tomorrow",
                            config.bot.max_applications_per_day)
                # Once per day per limit: the owner had only "it'll be applied
                # shortly" while #46 sat queued behind the limit (2026-10-02).
                emit("NOTICE_ONCE", message=(
                    f"⏸ Daily limit reached ({config.bot.max_applications_per_day}/day, "
                    f"{state.day}) — approved applications wait until tomorrow "
                    f"(00:00 {config.bot.timezone}). To apply more today: "
                    f"/autoapply set per_day <number> (takes effect within a minute)."))
            limit_logged = True
            break
        exclude = _unappliable_targets(config, headless)
        if attempted:
            # Sleep BEFORE claiming: a stop (or a kill) during the gap must
            # leave the next application `approved`, not `applying` (live
            # 2026-10-12: a restart mid-gap turned a never-attempted
            # application into a non-retryable `unconfirmed`).
            if not call_async(aa_db.count_appliable(exclude_targets=exclude or None)):
                break
            _interruptible_sleep(config.bot.delay_between_applications_seconds)
            if state.stop_flag:
                break
        app = call_async(aa_db.claim_next_approved(exclude_targets=exclude or None))
        if app is None:
            break
        attempted += 1
        try:
            _apply_queued(app, config, page, call_async, emit, headless=headless)
        except Exception as e:
            logger.exception("Applying #%s crashed", app.id)
            # It may have got as far as submitting — never silently re-queue.
            _finish_with_retry(call_async, app.id, "unconfirmed",
                               f"Crashed while applying ({e}) — check whether it was submitted")
            emit("ERROR", job_title=app.job_title, company=app.company, platform=app.platform,
                 message=f"Crashed while applying (#{app.id}): {e}")
    return attempted


def _handle_found_job(raw_job, config, page, call_async, emit, profile_dir) -> str | None:
    """Score, route, write the cover letter and queue one search result.
    Never blocks on the owner. Returns QUEUE_FULL when the pending-review cap
    is hit."""
    state.increment_found()
    job = dict(job_title=raw_job.title, company=raw_job.company, platform=raw_job.platform)
    already = call_async(aa_db.exists(raw_job.external_id, raw_job.platform))
    scored = score_job(raw_job, config, already_applied=already)
    emit("FOUND", **job, message=f"Found: {raw_job.title} at {raw_job.company}")
    if not scored.pass_filter:
        emit("FILTERED", **job, message=f"Filtered: {scored.skip_reason}")
        return SKIPPED_FOR_RUN

    reviewing = config.bot.apply_mode in ("review", "watch")
    run_cap = getattr(config.bot, "max_reviews_per_run", None)
    if run_cap is not None and state.queued_this_run >= run_cap:
        return RUN_CAP_REACHED
    if reviewing and call_async(aa_db.count_status("pending_review")) >= config.bot.max_pending_reviews:
        return QUEUE_FULL  # checked BEFORE routing: that costs a page visit

    # The same role on another platform (or posted twice): see autoapply/dedup.py.
    similar_note = None
    try:
        earlier, similarity = dedup.best_match(
            raw_job.company, raw_job.title,
            call_async(aa_db.get_active_at_company(raw_job.company, dedup.ACTIVE_STATUSES)))
    except Exception as e:
        logger.debug("Duplicate check failed: %s", e)
        earlier, similarity = None, 0.0
    if earlier is not None and similarity >= dedup.DUPLICATE_AT:
        _record_manual(call_async, scored, raw_job.apply_url,
                       f"duplicate of #{earlier.id} ({earlier.platform}: {earlier.job_title}, {earlier.status})",
                       status="duplicate")
        emit("FILTERED", **job, message=f"Duplicate of #{earlier.id} ({earlier.platform}) — skipped")
        return None
    if earlier is not None and similarity >= dedup.SIMILAR_AT:
        similar_note = (f"#{earlier.id} “{earlier.job_title}” via {earlier.platform} "
                        f"({earlier.status}, {(earlier.applied_at or '')[:10]})")

    target_platform, target_url, manual_reason = _resolve_apply_target(page, scored)
    if target_platform == INDEED_SIGNIN_NEEDED:
        emit("NOTICE_ONCE", platform="indeed",
             message="Indeed isn't signed in in the bot's browser, so jobs with 'Apply on "
                     "company site' can't be routed and are left for a later cycle. Run "
                     "scripts/login.py indeed to fix this.")
        return SKIPPED_FOR_RUN
    if target_platform == "closed":
        _record_manual(call_async, scored, target_url, manual_reason, status="closed")
        emit("FILTERED", **job, message=f"Closed posting: {raw_job.title} at {raw_job.company}")
        return None
    if target_platform in APPLIERS and target_platform not in config.bot.auto_apply_platforms:
        # An applier exists but auto-apply is limited (2026-10-01: LinkedIn and
        # Indeed only for now) — record it for applying by hand.
        manual_reason = (f"external application on {APPLY_VIA_LABELS.get(target_platform, target_platform)}"
                         f" — auto-apply is limited to {', '.join(config.bot.auto_apply_platforms)} for now")
        target_platform = "external"
    if target_platform not in APPLIERS:
        _record_manual(call_async, scored, target_url, manual_reason)
        emit("MANUAL", **job, message=f"Can't auto-apply ({manual_reason}) — recorded for "
                                      f"manual application: {target_url}")
        return None
    raw_job.apply_url = target_url  # what _apply_to_job dispatches on
    apply_via = APPLY_VIA_LABELS.get(target_platform, target_platform)

    desc_path = _save_job_description(scored, profile_dir)
    emit("GENERATING", **job, message="Writing the cover letter...")
    try:
        resume_path, cl_path, cover_letter_text = _prepare_docs(scored, config, profile_dir)
    except CoverLetterUnavailable as e:
        # Not recorded and not skipped: the searcher finds it again next
        # cycle, when the LLM provider is hopefully back.
        emit("JOB_ERROR", **job, message=f"Cover letter unavailable ({e}) — left for a later cycle")
        return RETRY_LATER
    if resume_path is None:
        emit("ERROR", **job, message="No resume PDF (run scripts/seed_profile.py) — "
                                     "skipped, nothing sent")
        return SKIPPED_FOR_RUN  # don't re-generate (and re-alert) every cycle

    token = uuid.uuid4().hex[:12] if reviewing else None
    app_id = _queue_application(
        call_async, scored, status="pending_review" if reviewing else "approved",
        target_platform=target_platform, apply_via=apply_via, resume_path=resume_path,
        cl_path=cl_path, cover_letter_text=cover_letter_text, description_path=desc_path,
        review_token=token,
    )
    if app_id is None:
        return None
    state.increment_queued()
    if reviewing:
        emit("REVIEW", **job, review_token=token, application_id=app_id,
             match_score=scored.score, cover_letter=cover_letter_text,
             apply_url=raw_job.apply_url, resume_path=str(resume_path),
             apply_via=apply_via, similar_to=similar_note,
             message=f"Review: {raw_job.title} at {raw_job.company} (score {scored.score})")
    return QUEUED


def _idle_until_next_cycle(config, browser, call_async, emit, renew_lock=lambda: None) -> None:
    """Between search cycles: sleep, but wake to apply approvals as they
    arrive (the bridge calls state.notify_work() on every Approve).

    The browser is CLOSED while idle and only relaunched to apply something:
    on a 512MB instance shared with the digest and to-do bots, an idle Chrome
    is the difference between fitting and an out-of-memory kill of all three."""
    try:
        browser.close()
    except Exception:
        pass
    deadline = time.monotonic() + config.bot.search_interval_seconds
    while not state.stop_flag:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        state.wait_for_work(min(IDLE_SLICE_SECONDS, remaining))
        if state.stop_flag:
            return
        renew_lock()
        _wait_while_paused(call_async)
        # Indeed approvals need the visible window (which can apply the rest
        # too); otherwise the normal mode. Nothing to apply: no browser at all.
        if "indeed" not in _unappliable_targets(config, headless=False) and \
                call_async(aa_db.count_approved_for("indeed")):
            headless = False
        elif call_async(aa_db.count_appliable(
                exclude_targets=_unappliable_targets(config, runs_headless(config)) or None)):
            headless = runs_headless(config)
        else:
            continue
        page = _page_in_mode(browser, None, headless)
        try:
            _process_queue(config, page, call_async, emit, headless=headless, renew_lock=renew_lock)
        finally:
            browser.close()


CYCLE_BACKOFF_SECONDS = [30, 60, 120, 300]  # after 1, 2, 3, 4+ failed cycles in a row
SKIPPED_FOR_RUN = "skipped_for_run"  # not recorded; don't look at it again this run

# Keys a /autoapply start can override for ONE run (not saved).
RUN_OVERRIDE_KEYS = {"max_reviews_per_run", "enabled_platforms"}


def _healthy_page(browser, page):
    """The browser page, relaunching Chrome if it has died (OOM, crash, a
    closed window). Before 2026-10-02 the page was created once, so a dead
    browser made every later search and apply fail until a manual restart."""
    try:
        if page is not None and not page.is_closed():
            page.evaluate("1")
            return page
    except Exception as e:
        logger.warning("Browser page unusable (%s) — relaunching", e)
    try:
        browser.close()
    except Exception:
        pass
    return browser.get_page()


def _apply_overrides(config, overrides: dict | None) -> None:
    for key, value in (overrides or {}).items():
        if key in RUN_OVERRIDE_KEYS and value is not None:
            setattr(config.bot, key, value)


def _searched(searcher, config, page, is_seen, emit):
    """searcher.search(), plus the Indeed back-off once it hit a challenge."""
    yield from searcher.search(config.search_criteria, page=page, is_seen=is_seen)
    if getattr(searcher, "challenged", False):
        _after_indeed_challenge(emit)


def _run_cycle(config, searchers, browser, page, call_async, emit, profile_dir, is_seen,
               skip_for_run, renew_lock=lambda: None):
    """One search cycle across every enabled platform, each in its browser
    mode (_headless_for: Indeed in a visible window). A failure on one job is
    logged and skipped — it doesn't abandon the platform's search. Returns
    the page left open."""
    page = _page_in_mode(browser, page, runs_headless(config))
    _process_queue(config, page, call_async, emit, headless=browser.headless, renew_lock=renew_lock)
    run_cap = config.bot.max_reviews_per_run
    if run_cap is not None and state.queued_this_run >= run_cap:
        return _apply_waiting_indeed(config, browser, page, call_async, emit, renew_lock)
    for searcher in searchers:
        if state.stop_flag:
            return page
        platform = getattr(searcher, "platform", None)
        if platform == "indeed" and _indeed_backing_off():
            continue
        page = _page_in_mode(browser, page, _headless_for(config, platform))
        for raw_job in _searched(searcher, config, page, is_seen, emit):
            if state.stop_flag:
                return page
            _wait_while_paused(call_async)
            if state.stop_flag or not _in_window(config):
                return page
            try:
                outcome = _handle_found_job(raw_job, config, page, call_async, emit, profile_dir)
            except Exception as e:
                logger.exception("Skipping %s after an error", raw_job.external_id)
                skip_for_run.add(raw_job.external_id)
                state.increment_errors()
                emit("JOB_ERROR", job_title=raw_job.title, company=raw_job.company,
                     platform=raw_job.platform, message=f"Skipped after an error: {e}")
                if page.is_closed():
                    raise  # browser gone: let run_bot relaunch it
                continue
            if outcome == SKIPPED_FOR_RUN:
                skip_for_run.add(raw_job.external_id)
            _process_queue(config, page, call_async, emit, headless=browser.headless,
                           renew_lock=renew_lock)
            if outcome == QUEUE_FULL:
                emit("NOTICE_ONCE", message=(
                    f"{config.bot.max_pending_reviews} reviews are waiting in Telegram — not "
                    "queueing more until you answer some (/autoapply pending lists them)."))
                break
            if run_cap is not None and state.queued_this_run >= run_cap:
                emit("NOTICE_ONCE", message=(
                    f"Run cap reached: {state.queued_this_run} job(s) queued this run — no "
                    "more searching. Approvals are still applied; /autoapply stop when done."))
                return _apply_waiting_indeed(config, browser, page, call_async, emit, renew_lock)
    return _apply_waiting_indeed(config, browser, page, call_async, emit, renew_lock)


def _apply_waiting_indeed(config, browser, page, call_async, emit, renew_lock=lambda: None):
    """Approved Indeed applications left over (approved while the cycle was
    headless, or no Indeed search ran): apply them in the Indeed window now
    rather than at the next cycle. Returns the page left open."""
    if state.stop_flag or not browser.headless or "indeed" in _unappliable_targets(config, False):
        return page
    if not call_async(aa_db.count_approved_for("indeed")):
        return page
    page = _page_in_mode(browser, page, False)
    _process_queue(config, page, call_async, emit, headless=False, renew_lock=renew_lock)
    return page


def _recover_interrupted(call_async, emit) -> None:
    """Any application left `applying` (a kill mid-apply, or a Mongo write
    that failed right after a Submit) becomes `unconfirmed`. Run at the
    start of every cycle, not only on loop start, so a lost write is caught
    within the run."""
    interrupted = call_async(aa_db.recover_interrupted())
    if interrupted:
        emit("NOTICE", message=f"{interrupted} application(s) were interrupted mid-apply and are "
                               "marked 'unconfirmed' — check them by hand.")


def run_bot(loop: asyncio.AbstractEventLoop, profile_dir: Path = LOCAL_DATA_DIR / "profile",
            overrides: dict | None = None) -> None:
    """Main bot loop — one run, on a worker thread (`start_loop`, driven by
    autoapply.control's runner on the owner's Mac).

    Never blocks on a review (2026-09-28): each job is queued in
    Mongo as pending_review and the loop moves on; approved ones are applied
    between search results and while idle (see _process_queue).

    Never dies on a transient error (2026-10-02): a failed cycle (Mongo
    blip, Telegram timeout, crashed browser) backs off and retries; only
    Stop ends the loop. Since 2026-10-12 that covers the startup steps too
    (recovering interrupted applications, the first browser launch): a DNS
    blip in the first seconds used to end the run, and the runner then
    marked it stopped. `overrides` (from /autoapply start N) change this
    run's settings without saving them."""
    call_async = _call_async_factory(loop)
    notified_once: set[str] = set()

    def emit(event_type: str, **kwargs):
        # NOTICE_ONCE: a NOTICE sent at most once per run (per message).
        if event_type == "NOTICE_ONCE":
            if kwargs.get("message") in notified_once:
                return
            notified_once.add(kwargs.get("message"))
            event_type = "NOTICE"
        # Every step goes to the server log too, not just Mongo/Telegram.
        logger.info("[%s] %s", event_type, kwargs.get("message") or "")
        try:
            call_async(aa_db.save_feed_event(
                event_type=event_type,
                job_title=kwargs.get("job_title"),
                company=kwargs.get("company"),
                platform=kwargs.get("platform"),
                message=kwargs.get("message"),
            ))
        except Exception as e:
            logger.warning("Failed to save feed event: %s", e)
        if event_type in NOTIFY_EVENTS:
            _notify_telegram(call_async, event_type, kwargs)

    try:
        config = call_async(aa_db.load_config())
    except Exception as e:
        logger.error("autoapply: couldn't load config (%s) — bot loop not starting", e)
        _notify_telegram(call_async, "ERROR", {"message": f"Bot loop didn't start: {e}"})
        return
    if config is None:
        logger.error("autoapply: no AppConfig in Mongo — bot loop not starting")
        return
    _apply_overrides(config, overrides)

    # Jobs filtered out (wrong location, blacklisted, low score…) aren't
    # recorded, so remember them for this run — the searcher then skips them
    # without fetching their page again every cycle.
    skip_for_run: set[str] = set()

    def is_seen(external_id: str) -> bool:
        if external_id in skip_for_run:
            return True
        platform = external_id.split("-", 1)[0]
        return bool(call_async(aa_db.exists(external_id, platform)))

    # One loop at a time across machines (the Mac and Render share this db).
    lock_owner = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
    try:
        holder = call_async(aa_db.acquire_loop_lock(lock_owner))
    except Exception as e:
        logger.error("Couldn't take the loop lock (%s) — not starting", e)
        return
    if holder is not None:
        until = holder.get("expires_at")
        _notify_telegram(call_async, "NOTICE", {"message": (
            f"Not starting: another AutoApply loop is already running ({holder.get('owner')}"
            f"{f', lease until {until:%H:%M} UTC' if until else ''}). Stop that one first.")})
        logger.warning("Loop lock held by %s — not starting", holder.get("owner"))
        return
    last_renew = [time.monotonic()]

    def renew_lock() -> None:
        if time.monotonic() - last_renew[0] < 60:
            return
        last_renew[0] = time.monotonic()
        try:
            if call_async(aa_db.acquire_loop_lock(lock_owner)) is not None:
                logger.error("Lost the loop lock to another instance — stopping")
                state.stop()
        except Exception as e:
            logger.warning("Couldn't renew the loop lock: %s", e)

    browser = None
    page = None
    state.start()
    state.reset_daily()
    try:
        # A fresh cloud disk has none of the owner's files or browser session:
        # restore them from Mongo (uploaded by the seed / login scripts).
        try:
            restored = call_async(session_store.restore_profile_files(profile_dir))
            if restored:
                logger.info("Restored profile files from Mongo: %s", ", ".join(restored))
        except Exception as e:
            logger.warning("Couldn't restore profile files: %s", e)
        try:
            seed_cookies = call_async(session_store.load_session_cookies()) or []
        except Exception as e:
            logger.warning("Couldn't load the saved browser session: %s", e)
            seed_cookies = []

        # Nothing here touches Mongo or launches the browser: both happen
        # inside the retrying loop below.
        browser = BrowserManager(config, profile_dir=profile_dir / "browser_profile",
                                 seed_cookies=seed_cookies)

        platforms = _searchable_platforms(config)
        enabled_searchers = [SEARCHERS[p]() for p in platforms]
        if not enabled_searchers:
            logger.warning("No enabled search platforms configured")
            emit("NOTICE", message="No platform can be searched with these settings — not starting.")
            return
        emit("NOTICE", message=(
            "Started: " + ", ".join(
                f"{p} ({'headless' if _headless_for(config, p) else 'visible window'})" for p in platforms)
            + f", {config.bot.max_applications_per_day}/day"
            + (f", {config.bot.max_reviews_per_run} job(s) this run"
               if config.bot.max_reviews_per_run is not None else "")))

        failures = 0
        while not state.stop_flag:
            try:
                _wait_while_paused(call_async)
                if state.stop_flag:
                    break
                _roll_day(config, call_async)
                if not _in_window(config):
                    _wait_until_active(config, call_async)
                    continue
                renew_lock()
                _recover_interrupted(call_async, emit)
                page = _page_in_mode(browser, page, runs_headless(config))
                call_async(aa_db.write_heartbeat(status="running", applications_today=state.applied_today))
                if "linkedin" in config.bot.auto_apply_platforms:
                    if _check_linkedin_session(page, emit):
                        _reverify_unconfirmed(page, call_async, emit)
                page = _run_cycle(config, enabled_searchers, browser, page, call_async, emit,
                                  profile_dir, is_seen, skip_for_run, renew_lock)
                if state.stop_flag:
                    break
                logger.info("Search cycle complete. Next in %ds (approvals are applied meanwhile).",
                            config.bot.search_interval_seconds)
                call_async(aa_db.write_heartbeat(
                    status="idle", applications_today=state.applied_today,
                    jobs_found=state.jobs_found_today, errors=state.errors_today,
                ))
                _idle_until_next_cycle(config, browser, call_async, emit, renew_lock)
                page = None  # closed while idle; relaunched next cycle
                failures = 0
            except Exception as e:
                failures += 1
                state.increment_errors()
                delay = CYCLE_BACKOFF_SECONDS[min(failures, len(CYCLE_BACKOFF_SECONDS)) - 1]
                logger.exception("Cycle failed (%d in a row) — retrying in %ds", failures, delay)
                if failures in (1, 5):  # don't flood Telegram during an outage
                    emit("ERROR", message=f"Cycle failed ({e}); retrying in {delay}s — the bot keeps running.")
                state.wait_for_work(delay)
                try:
                    page = _healthy_page(browser, page)
                except Exception:
                    logger.exception("Couldn't relaunch the browser — will retry next cycle")

    except Exception as exc:
        logger.exception("Bot crashed")
        state.increment_errors()
        emit("ERROR", message=f"Bot crashed: {exc}")
    finally:
        if browser:
            browser.close()
        state.stop()
        try:
            call_async(aa_db.write_heartbeat(status="stopped", applications_today=state.applied_today))
        except Exception:
            pass
        try:
            call_async(aa_db.release_loop_lock(lock_owner))
        except Exception:
            pass
        logger.info("Bot loop exited")
