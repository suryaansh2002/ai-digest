"""The /autoapply Telegram command set: commands, the review / login /
screening-answer buttons, and typed answers (replies to question prompts).

A host Telegram bot wires these in (in ai-digest: the to-do bot, see its
todo_bot/main.py): `handle_command(chat_id, user_id, args)` for
"/autoapply ...", `handle_callback(user_id, data)` for button taps (returns
True when `data` was ours: aa_review:/aa_login:/aa_q:), and
`handle_reply(chat_id, user_id, reply_to_message_id, text)` for a reply to a
screening-question prompt (returns False otherwise, so the host handles the
message as usual).

Owner-only, strictly: the host bot may be open to anyone, but these commands
start/stop a job-application bot and approve real submissions, so every entry
point checks `settings.is_owner(user_id)` (AUTOAPPLY_OWNER_CHAT_ID /
TODO_OWNER_USER_ID). Unset means nobody — it fails closed.

The loop itself runs elsewhere (the Mac runner — autoapply/control.py):
start/stop/wake-ups go through the Mongo control doc, never an in-process
loop on the Telegram host.
"""
from __future__ import annotations

import logging
import re

from autoapply import telegram
from autoapply.config import settings

logger = logging.getLogger(__name__)


USAGE = ("Usage: /autoapply [status|start [N] [linkedin|indeed]|stop|pause|resume|pending|"
         "approve &lt;id&gt;|skip &lt;id&gt;|manual|done &lt;id&gt;|letter &lt;id&gt;|retry &lt;id&gt;|"
         "answer k=v|answers|config|set]\n"
         "• start 5 — queue at most 5 jobs this run (start 5 linkedin: LinkedIn only)\n"
         "• config — current settings · set — change one (send /autoapply set for the list)\n"
         "• pending — reviews waiting for you\n"
         "• manual — jobs to apply to by hand (with links, score and location)\n"
         "• done &lt;id&gt; — you applied to a manual-list job by hand\n"
         "• letter &lt;id&gt; — write a cover letter for a manual-list job\n"
         "• retry &lt;id&gt; — re-queue a login_required/error/needs_answers application\n"
         "• answer &lt;keyword&gt;=&lt;answer&gt; — a screening answer, used whenever a "
         "question contains the keyword (answer &lt;keyword&gt;= removes it)\n"
         "• answers — list saved answers")
LIST_LIMIT = 15


async def _when_applied() -> str:
    """'it'll be applied shortly' — unless today's limit is already used up."""
    from autoapply import db as aa_db
    from autoapply.schedule import day_start_utc
    try:
        cfg = await aa_db.load_config()
        tz = cfg.bot.timezone if cfg else "Asia/Singapore"
        limit = cfg.bot.max_applications_per_day if cfg else 0
        done = await aa_db.count_applied_since(day_start_utc(tz))
        if limit and done >= limit:
            return (f"but today's limit is used up ({done}/{limit}), so it'll be applied after "
                    f"00:00 {tz}. To apply it today: /autoapply set per_day {done + 1} or more.")
    except Exception:
        pass
    return "it'll be applied shortly."


async def _wake() -> None:
    """Something to apply now: wake a loop in THIS process (local dev) and the
    remote runner on the Mac (autoapply.control) — Render never runs it."""
    from autoapply import control
    from autoapply.state import bot_state
    bot_state.notify_work()
    await control.wake()


def _local_time(ts, tz: str) -> str:
    """A stored UTC timestamp (naive datetime or ISO string) as the owner's
    local time, e.g. "2 Oct 18:26 Singapore time" or "2 Oct 11:26 BST"."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        local = ts.astimezone(ZoneInfo(tz))
        abbr = local.strftime("%Z")
        # Some zones have no letters abbreviation (Asia/Singapore is "+08").
        zone = abbr if abbr.isalpha() else tz.split("/")[-1].replace("_", " ") + " time"
        return f"{local:%-d %b %H:%M} {zone}"
    except Exception:
        return f"{ts} UTC"


def _job_line(app) -> str:
    esc = telegram.html_escape
    return f"#{app.id} {esc(app.job_title)} @ {esc(app.company)}"


def _app_id(arg: str) -> int | None:
    """"12" or "#12" -> 12; anything else -> None."""
    try:
        return int(arg.strip().lstrip("#"))
    except ValueError:
        return None


async def _send_pending(chat_id: int) -> None:
    """List waiting reviews — each RE-SENT with its Approve/Skip buttons, so
    a review whose original prompt never arrived can still be answered."""
    from autoapply import db as aa_db
    esc = telegram.html_escape
    apps = await aa_db.get_all_applications(status="pending_review", limit=LIST_LIMIT)
    approved = await aa_db.count_status("approved")
    if not apps:
        await telegram.send_message(chat_id, f"No reviews waiting. Approved and queued: {approved}.")
        return
    await telegram.send_message(
        chat_id, f"<b>{len(apps)} review(s) waiting</b> · approved and queued: {approved}",
        parse_mode="HTML")
    for a in apps:
        text = (f"{_job_line(a)} · via {esc(a.apply_via or '?')}\n"
                f'<a href="{esc(a.apply_url)}">Open job posting</a>')
        kb = {"inline_keyboard": [[
            {"text": "✅ Approve", "callback_data": f"aa_review:approve:{a.review_token}"},
            {"text": "⏭ Skip", "callback_data": f"aa_review:skip:{a.review_token}"},
        ]]} if a.review_token else None
        await telegram.send_message(chat_id, text, reply_markup=kb, parse_mode="HTML")


async def _decide_by_id(chat_id: int, decision: str, arg: str) -> None:
    from autoapply import db as aa_db
    from autoapply.state import bot_state
    try:
        app_id = int(arg.strip().lstrip("#"))
    except ValueError:
        await telegram.send_message(chat_id, f"Usage: /autoapply {decision} &lt;id&gt;", parse_mode="HTML")
        return
    app = await aa_db.decide_review_by_id(app_id, decision)
    if app is None:
        await telegram.send_message(chat_id, f"#{app_id} isn't waiting for review.")
        return
    if decision == "approve":
        await _wake()
        await telegram.send_message(chat_id, f"✅ Approved {_job_line(app)} — queued.", parse_mode="HTML")
    else:
        await telegram.send_message(chat_id, f"⏭ Skipped {_job_line(app)}.", parse_mode="HTML")


async def _send_manual(chat_id: int) -> None:
    from autoapply import db as aa_db
    esc = telegram.html_escape
    apps = await aa_db.get_all_applications(status="manual_required", limit=LIST_LIMIT)
    if not apps:
        await telegram.send_message(chat_id, "Nothing waiting for a manual application.")
        return
    lines = [f"<b>Apply by hand</b> — newest {len(apps)} "
             "(done &lt;id&gt; once applied · letter &lt;id&gt; for a cover letter):"]
    for a in apps:
        reason = (a.error_message or "").removeprefix("Apply manually: ")
        lines.append(f'• #{a.id} <a href="{esc(a.apply_url)}">{esc(a.job_title)} @ {esc(a.company)}</a>'
                     f" · score {a.match_score} · {esc(a.location or 'location ?')}"
                     f"\n  <i>{esc(reason)[:90]}</i>")
    await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")


async def _done(chat_id: int, arg: str) -> None:
    """/autoapply done <id>: the owner applied by hand to a manual-list job."""
    from autoapply import db as aa_db
    app_id = _app_id(arg)
    if app_id is None:
        await telegram.send_message(chat_id, "Usage: /autoapply done &lt;id&gt;", parse_mode="HTML")
        return
    app = await aa_db.mark_applied_manually(app_id)
    if app is None:
        await telegram.send_message(
            chat_id, f"#{app_id} isn't on the manual list (only manual_required applications can be "
                     "marked done).")
        return
    await telegram.send_message(
        chat_id, f"✅ Marked {_job_line(app)} as applied by hand — similar roles there are flagged "
                 "as duplicates from now on.", parse_mode="HTML")


LETTER_CHUNK = 3500  # Telegram's message limit is 4096 characters


async def _letter(chat_id: int, arg: str) -> None:
    """/autoapply letter <id>: write a cover letter on demand for a manual-
    list job, from its stored description and grounded in the resume like
    every other letter (ai_engine.generate_cover_letter)."""
    import asyncio
    from autoapply import ai_engine, db as aa_db, session_store
    from autoapply.bot_loop import LOCAL_DATA_DIR
    from autoapply.filter import ScoredJob
    from autoapply.search.base import RawJob
    esc = telegram.html_escape
    app_id = _app_id(arg)
    if app_id is None:
        await telegram.send_message(chat_id, "Usage: /autoapply letter &lt;id&gt;", parse_mode="HTML")
        return
    app = await aa_db.get_application(app_id)
    if app is None or app.status not in ("manual_required", "applied_manually"):
        await telegram.send_message(chat_id, f"#{app_id} isn't on the manual list (/autoapply manual).")
        return
    if not (app.description or "").strip():
        await telegram.send_message(
            chat_id, f"#{app_id} has no stored job description (it was recorded before descriptions "
                     "were kept), so a letter can't be written for it.")
        return
    cfg = await aa_db.load_config()
    if cfg is None:
        await telegram.send_message(chat_id, "No AutoApply config yet — run the seed script.")
        return
    profile_dir = LOCAL_DATA_DIR / "profile"
    try:  # the resume text, on a host that never ran the seed
        await session_store.restore_profile_files(profile_dir)
    except Exception as e:
        logger.warning("Couldn't restore profile files for the letter: %s", e)
    await telegram.send_message(chat_id, f"✍️ Writing a cover letter for {_job_line(app)} — about a minute.",
                                parse_mode="HTML")
    raw = RawJob(title=app.job_title, company=app.company, location=app.location or "",
                 salary=app.salary, description=app.description, apply_url=app.apply_url,
                 platform=app.platform, external_id=app.external_id, posted_at=None)
    scored = ScoredJob(id=str(app.id), raw=raw, score=app.match_score, pass_filter=True, skip_reason=None)
    try:
        # Synchronous `requests` calls (two LLM round trips): off the event
        # loop, the way bot_loop runs its own work on a worker thread.
        path = await asyncio.to_thread(
            ai_engine.generate_cover_letter, job=scored, profile=cfg.profile,
            experience_dir=profile_dir / "experiences", output_dir=profile_dir / "cover_letters",
            llm_config=cfg.llm)
    except ai_engine.GenerationRejected as e:
        await telegram.send_message(chat_id, f"⚠️ No letter for #{app.id}: {esc(str(e))}", parse_mode="HTML")
        return
    except Exception as e:
        await telegram.send_message(
            chat_id, f"⚠️ Couldn't write the letter for #{app.id} ({esc(type(e).__name__)}: {esc(str(e))}). "
                     "Try again in a few minutes.", parse_mode="HTML")
        return
    text = path.read_text(encoding="utf-8")
    await aa_db.set_cover_letter(app.id, text, str(path))
    body = esc(text)
    header = (f"<b>Cover letter</b> for {_job_line(app)}\n"
              f'<a href="{esc(app.apply_url)}">Open job posting</a>\n\n')
    await telegram.send_message(chat_id, header + body[:LETTER_CHUNK], parse_mode="HTML")
    for start in range(LETTER_CHUNK, len(body), LETTER_CHUNK):
        await telegram.send_message(chat_id, body[start:start + LETTER_CHUNK], parse_mode="HTML")


async def _retry(chat_id: int, arg: str) -> None:
    from autoapply import db as aa_db
    from autoapply.state import bot_state
    try:
        app_id = int(arg.strip().lstrip("#"))
    except ValueError:
        await telegram.send_message(chat_id, "Usage: /autoapply retry &lt;id&gt;", parse_mode="HTML")
        return
    app = await aa_db.requeue_application(app_id)
    if app is None:
        await telegram.send_message(
            chat_id, f"#{app_id} can't be retried — only login_required/error/needs_answers "
                     "applications can (an 'unconfirmed' one may already have been submitted).")
        return
    await _wake()
    await telegram.send_message(chat_id, f"🔁 Re-queued {_job_line(app)}.", parse_mode="HTML")


async def _answer(chat_id: int, arg: str) -> None:
    from autoapply import db as aa_db
    esc = telegram.html_escape
    key, sep, value = arg.partition("=")
    key = key.strip().lower()
    if not sep or not key:
        await telegram.send_message(
            chat_id, "Usage: /autoapply answer &lt;keyword&gt;=&lt;answer&gt;, e.g. "
                     "<code>/autoapply answer sponsorship=No</code>", parse_mode="HTML")
        return
    if "." in key or key.startswith("$"):
        await telegram.send_message(chat_id, "Keywords can't contain '.' or start with '$'.")
        return
    answers = await aa_db.set_screening_answer(key, value.strip() or None)
    verb = f"Saved: {esc(key)} = {esc(value.strip())}" if value.strip() else f"Removed: {esc(key)}"
    await telegram.send_message(chat_id, f"✅ {verb}\n{len(answers)} answer(s) on file.", parse_mode="HTML")


async def _send_answers(chat_id: int) -> None:
    from autoapply import db as aa_db
    esc = telegram.html_escape
    answers = await aa_db.get_screening_answers()
    if not answers:
        await telegram.send_message(chat_id, "No screening answers saved yet.")
        return
    lines = ["<b>Screening answers</b> (keyword → answer):"]
    lines += [f"• {esc(k)} → {esc(str(v))}" for k, v in sorted(answers.items())]
    await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")


SEARCH_PLATFORMS = ("linkedin", "indeed")
SET_HELP = (
    "<b>/autoapply set</b> &lt;setting&gt; &lt;value&gt; — saved, used from the next start:\n"
    "• titles AI Engineer, ML Engineer\n"
    "• locations Singapore, Remote\n"
    "• posted day|week|month|any — LinkedIn: only jobs posted in the last day/week/month\n"
    "• easy_apply_only on|off — LinkedIn: only Easy Apply postings (on by default)\n"
    "• platforms linkedin[, indeed]\n"
    "• per_day 5 — max applications submitted per day\n"
    "• min_score 50\n"
    "• pending_cap 10 — max reviews waiting before it stops queueing more\n"
    "• headless on|off\n"
    "• schedule 09:00-21:00 | off\n"
    "• blacklist add|remove &lt;company&gt;"
)


def _parse_start(rest: str) -> tuple[dict, str | None]:
    """`start [N] [linkedin|indeed]` -> (run overrides, error)."""
    overrides: dict = {}
    for token in rest.replace(",", " ").split():
        t = token.lower()
        if t.isdigit() and 0 < int(t) <= 50:
            overrides["max_reviews_per_run"] = int(t)
        elif t in SEARCH_PLATFORMS:
            overrides.setdefault("enabled_platforms", []).append(t)
        else:
            return {}, (f"Didn't understand “{telegram.html_escape(token)}”. Usage: "
                        "/autoapply start [number of jobs, 1-50] [linkedin|indeed]")
    return overrides, None


async def _send_config(chat_id: int) -> None:
    from autoapply import db as aa_db
    esc = telegram.html_escape
    c = await aa_db.load_config()
    if c is None:
        await telegram.send_message(chat_id, "No AutoApply config yet — run the seed script.")
        return
    b, sc = c.bot, c.search_criteria
    headless = b.headless and b.apply_mode != "watch"
    sched = (f"{b.schedule.start_time}-{b.schedule.end_time} ({', '.join(b.schedule.days_of_week)})"
             if b.schedule.enabled else "off (runs any time)")
    lines = [
        "<b>AutoApply settings</b>",
        f"Titles: {esc(', '.join(sc.job_titles))}",
        f"Locations: {esc(', '.join(sc.locations))}",
        f"LinkedIn posted within: {_POSTED_LABELS.get(sc.posted_within, sc.posted_within)} · "
        f"Easy Apply only: {'on' if getattr(sc, 'easy_apply_only', True) else 'off'}",
        f"Platforms: {', '.join(b.enabled_platforms)} · may submit via: {', '.join(b.auto_apply_platforms)}",
        f"Mode: {b.apply_mode} · {'headless' if headless else 'visible window'}"
        + (" (Indeed gets its own visible window)" if headless and "indeed" in b.enabled_platforms else ""),
        f"Per day: {b.max_applications_per_day} · min score: {b.min_match_score} · "
        f"pending cap: {b.max_pending_reviews}",
        f"Schedule: {sched} · timezone {b.timezone}",
        f"Blacklist: {esc(', '.join(c.company_blacklist)) or '—'}",
        "",
        "Run: /autoapply start [N] [linkedin|indeed] · change: /autoapply set (see /autoapply set)",
    ]
    await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")


_POSTED_LABELS = {"day": "last 24 hours", "week": "last week", "month": "last month", "any": "any time"}
_POSTED_ALIASES = {
    **{k: k for k in _POSTED_LABELS},
    "24h": "day", "1d": "day", "today": "day",
    "7d": "week", "1w": "week",
    "30d": "month", "1m": "month",
    "off": "any", "all": "any", "none": "any",
}


def _apply_setting(c, key: str, value: str) -> str:
    """Change one setting on the AppConfig `c`; returns a confirmation, or
    raises ValueError with a message for the owner."""
    import re
    items = [v.strip() for v in value.split(",") if v.strip()]
    b = c.bot
    if key == "titles":
        if not items:
            raise ValueError("Give at least one title.")
        c.search_criteria.job_titles = items
        return f"Titles: {', '.join(items)}"
    if key == "locations":
        if not items:
            raise ValueError("Give at least one location.")
        c.search_criteria.locations = items
        return f"Locations: {', '.join(items)}"
    if key == "posted":
        choice = _POSTED_ALIASES.get(value.strip().lower())
        if choice is None:
            raise ValueError("posted day | week | month | any")
        c.search_criteria.posted_within = choice
        return f"LinkedIn posted within: {_POSTED_LABELS[choice]}"
    if key in ("easy_apply_only", "easy_apply"):
        if value.lower() not in ("on", "off"):
            raise ValueError("easy_apply_only on|off")
        c.search_criteria.easy_apply_only = value.lower() == "on"
        return f"LinkedIn Easy Apply only: {value.lower()}"
    if key == "platforms":
        bad = [p for p in items if p.lower() not in SEARCH_PLATFORMS]
        if not items or bad:
            raise ValueError("Platforms are linkedin and/or indeed.")
        b.enabled_platforms = [p.lower() for p in items]
        return f"Platforms: {', '.join(b.enabled_platforms)}"
    if key in ("per_day", "min_score", "pending_cap"):
        limits = {"per_day": (1, 50), "min_score": (0, 100), "pending_cap": (1, 50)}[key]
        if not value.strip().isdigit() or not limits[0] <= int(value) <= limits[1]:
            raise ValueError(f"{key} must be a number from {limits[0]} to {limits[1]}.")
        attr = {"per_day": "max_applications_per_day", "min_score": "min_match_score",
                "pending_cap": "max_pending_reviews"}[key]
        setattr(b, attr, int(value))
        return f"{key}: {int(value)}"
    if key == "headless":
        if value.lower() not in ("on", "off"):
            raise ValueError("headless on|off")
        b.headless = value.lower() == "on"
        if b.headless and b.apply_mode == "watch":
            b.apply_mode = "review"  # watch always shows the window
        return f"headless: {value.lower()}"
    if key == "schedule":
        if value.lower() == "off":
            b.schedule.enabled = False
            return "schedule: off (runs any time)"
        m = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*", value)
        if not m:
            raise ValueError("schedule 09:00-21:00, or schedule off")
        b.schedule.enabled, b.schedule.start_time, b.schedule.end_time = True, m.group(1), m.group(2)
        return f"schedule: {m.group(1)}-{m.group(2)} ({', '.join(b.schedule.days_of_week)})"
    if key == "blacklist":
        op, _, name = value.partition(" ")
        name = name.strip()
        if op.lower() not in ("add", "remove") or not name:
            raise ValueError("blacklist add &lt;company&gt; | blacklist remove &lt;company&gt;")
        if op.lower() == "add":
            if name.lower() not in (x.lower() for x in c.company_blacklist):
                c.company_blacklist.append(name)
        else:
            c.company_blacklist = [x for x in c.company_blacklist if x.lower() != name.lower()]
        return f"Blacklist: {', '.join(c.company_blacklist) or '—'}"
    raise ValueError(f"Unknown setting “{key}”.")


async def _set(chat_id: int, rest: str) -> None:
    from autoapply import bot_loop as aa_loop
    from autoapply import db as aa_db
    key, _, value = rest.strip().partition(" ")
    if not key or not value.strip():
        await telegram.send_message(chat_id, SET_HELP, parse_mode="HTML")
        return
    c = await aa_db.load_config()
    if c is None:
        await telegram.send_message(chat_id, "No AutoApply config yet — run the seed script.")
        return
    try:
        done = _apply_setting(c, key.lower(), value.strip())
    except ValueError as e:
        await telegram.send_message(chat_id, f"⚠️ {e}", parse_mode="HTML")
        return
    await aa_db.save_config(c)
    from autoapply import control
    runner = await control.runner_status()
    note = ""
    if aa_loop.is_running() or (runner.get("online") and runner.get("loop_running")):
        # The loop reads its config once per run; only the daily limit is
        # re-read live (bot_loop._process_queue).
        note = (" Takes effect within a minute." if key.lower() == "per_day" else
                " Takes effect at the next /autoapply start (only per_day applies to a running loop).")
    await telegram.send_message(chat_id, f"✅ {telegram.html_escape(done)}.{note}")


async def handle_command(chat_id: int, user_id: int, arg: str) -> None:
    """`/autoapply [status|start|stop|pause|resume|pending|approve|skip|manual|
    done|letter|retry|answer|answers|config|set]` (see USAGE)."""
    if not settings.is_owner(user_id):
        await telegram.send_message(chat_id, "Unknown command. Try /help.")
        return

    from autoapply import bot_loop as aa_loop
    from autoapply import control
    from autoapply import db as aa_db

    action, _, rest = (arg or "status").strip().partition(" ")
    action = action.lower()
    try:
        if action == "start":
            overrides, problem = _parse_start(rest)
            if problem:
                await telegram.send_message(chat_id, problem)
                return
            runner = await control.runner_status()
            if runner.get("online") and runner.get("loop_running"):
                await telegram.send_message(chat_id, "Already running — /autoapply stop first to change the run.")
                return
            await control.request_start(overrides or None)
            parts = []
            if "max_reviews_per_run" in overrides:
                parts.append(f"up to {overrides['max_reviews_per_run']} job(s)")
            if "enabled_platforms" in overrides:
                parts.append(" + ".join(overrides["enabled_platforms"]))
            where = ("Starting on your Mac" if runner.get("online") else
                     "⚠️ Your Mac's runner is OFFLINE — it'll start as soon as the Mac is awake "
                     "and the runner is up")
            await telegram.send_message(
                chat_id, f"▶️ {where}" + (f" — {', '.join(parts)} this run" if parts else "")
                + ". Reviews will arrive here; /autoapply status anytime.")
            return
        if action == "config":
            await _send_config(chat_id)
            return
        if action == "set":
            await _set(chat_id, rest)
            return
        if action == "stop":
            await control.request_stop()
            if aa_loop.is_running():  # a loop in this process (local dev)
                await aa_loop.stop_loop()
            await telegram.send_message(
                chat_id, "🛑 Stopping AutoApply (within a few seconds). Pending reviews are kept.")
            return
        if action == "pause":
            await aa_db.set_paused(True)
            await telegram.send_message(
                chat_id, "⏸️ AutoApply paused — it will skip applying until /autoapply resume.",
            )
            return
        if action == "resume":
            await aa_db.set_paused(False)
            await _wake()
            await telegram.send_message(chat_id, "▶️ AutoApply resumed.")
            return
        if action == "pending":
            await _send_pending(chat_id)
            return
        if action == "manual":
            await _send_manual(chat_id)
            return
        if action == "done":
            await _done(chat_id, rest)
            return
        if action == "letter":
            await _letter(chat_id, rest)
            return
        if action == "retry":
            await _retry(chat_id, rest)
            return
        if action == "answer":
            await _answer(chat_id, rest)
            return
        if action in ("approve", "skip"):
            await _decide_by_id(chat_id, action, rest)
            return
        if action == "answers":
            await _send_answers(chat_id)
            return
        if action not in ("status", ""):
            await telegram.send_message(chat_id, USAGE, parse_mode="HTML")
            return

        paused = await aa_db.is_paused()
        heartbeat = await aa_db.get_heartbeat()
        summary = await aa_db.get_analytics_summary()
        runner = await control.runner_status()
        loop_status = runner.get("state") or {"applied_today": 0, "awaiting_login": False,
                                               "login_context": None}
        running = bool(runner.get("online") and runner.get("loop_running"))
        pending = await aa_db.count_status("pending_review")
        approved = await aa_db.count_status("approved")
        # From Mongo, for the owner's local day — the runner's in-memory
        # counter is 0 whenever the loop is stopped (it showed "applied
        # today: 0" right after 5 real applications that day).
        from autoapply.schedule import day_start_utc
        cfg = await aa_db.load_config()
        tz = cfg.bot.timezone if cfg else "Asia/Singapore"
        applied_today = await aa_db.count_applied_since(day_start_utc(tz))
        per_day = cfg.bot.max_applications_per_day if cfg else "?"
        if runner.get("online"):
            runner_line = f"Mac runner: 🟢 online ({telegram.html_escape(str(runner.get('host', '?')))})"
        else:
            seen = runner.get("last_seen")
            runner_line = ("Mac runner: 🔴 offline"
                           + (f" — last seen {seen:%Y-%m-%d %H:%M} UTC" if seen else "")
                           + ". Runs need the Mac awake with the runner up.")
        lines = [
            f"<b>AutoApply</b> — loop {'running' if running else 'stopped'}"
            + (", ⏸️ paused" if paused else ""),
            runner_line,
            f"Applications: {summary['total']} total",
        ]
        if summary.get("by_status"):
            by_status = ", ".join(f"{k}: {v}" for k, v in summary["by_status"].items())
            lines.append(f"By status: {by_status}")
        limit_note = (" (limit reached — approved ones apply after midnight)"
                      if isinstance(per_day, int) and per_day and applied_today >= per_day else "")
        lines.append(f"Reviews waiting: {pending} · approved, queued: {approved} "
                     f"· applied today: {applied_today}/{per_day}{limit_note}")
        if loop_status["awaiting_login"]:
            ctx = loop_status["login_context"] or {}
            lines.append(f"⏳ Waiting on manual login at {ctx.get('domain', '?')}.")
        # The loop's last tick — NOT the runner's heartbeat (that's the
        # "online" line above). Shown as the last run, in the owner's zone.
        if heartbeat and heartbeat.get("ts"):
            lines.append(f"Last run: {_local_time(heartbeat['ts'], tz)} ({heartbeat.get('status', '?')})")
        else:
            lines.append("Last run: none yet — run /autoapply start.")
        await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")
    except Exception:
        logger.exception("/autoapply command failed")
        await telegram.send_message(chat_id, "AutoApply isn't reachable right now (Mongo connection issue?).")


async def _save_answer_and_requeue(chat_id: int, question: dict, answer: str) -> None:
    """Store the owner's answer under the exact question, then re-queue any
    application that now has every answer it was waiting for."""
    from autoapply import db as aa_db
    from autoapply.state import bot_state
    esc = telegram.html_escape
    await aa_db.save_screening_answer(question["key"], answer, question=question["text"])
    await telegram.send_message(
        chat_id, f"✅ Saved: <i>{esc(question['text'])}</i> → <b>{esc(answer)}</b>", parse_mode="HTML")
    requeued = await aa_db.requeue_answered_applications()
    if requeued:
        await _wake()
        names = ", ".join(_job_line(a) for a in requeued)
        await telegram.send_message(chat_id, f"▶️ All answers in — re-queued {names}.", parse_mode="HTML")


async def handle_reply(chat_id: int, user_id: int, reply_to_message_id: int, text: str) -> bool:
    """A typed answer: the owner REPLIED to a screening-question prompt.
    Returns False when the reply isn't to one of our prompts, so the to-do
    bot handles the message as usual."""
    if not settings.is_owner(user_id) or not reply_to_message_id:
        return False
    from autoapply import db as aa_db
    from autoapply.screening import valid_answer
    try:
        question = await aa_db.get_question_by_prompt(reply_to_message_id)
    except Exception:
        # autoapply's db unavailable — never swallow the owner's to-do message.
        logger.warning("Screening-question lookup failed; treating as a to-do message", exc_info=True)
        return False
    if question is None:
        return False
    answer = (text or "").strip()
    options = question.get("options") or []
    if question.get("kind") in ("choice", "select") and options:
        # accept any capitalisation, but store the form's own spelling
        answer = next((o for o in options if o.lower() == answer.lower()), answer)
    elif question.get("kind") == "multi" and options:
        parts = [p.strip() for p in re.split(r"[;,]", answer) if p.strip()]
        spelled = [next((o for o in options if o.lower() == p.lower()), p) for p in parts]
        whole = next((o for o in options if o.lower() == answer.lower()), None)
        answer = whole or ", ".join(spelled)
    problem = valid_answer(question.get("kind") or "text", answer, options)
    if problem:
        await telegram.send_message(chat_id, f"⚠️ {problem} Reply to the question again.")
        return True
    await _save_answer_and_requeue(chat_id, question, answer)
    return True


async def handle_callback(user_id: int, data: str) -> bool:
    """Review / login / screening-answer button taps. Returns True if `data`
    was one of ours (so the caller knows not to fall through to its own
    routing)."""
    if not (data.startswith("aa_review:") or data.startswith("aa_login:") or data.startswith("aa_q:")):
        return False
    if not settings.is_owner(user_id):
        return True  # ours, but silently ignored for a non-owner

    from autoapply import db as aa_db
    from autoapply.state import bot_state

    if data.startswith("aa_q:"):
        # "aa_q:<question id>:<option index>" — a tapped answer option.
        _, qid, index = (data.split(":") + ["", ""])[:3]
        question = await aa_db.get_screening_question(qid)
        options = (question or {}).get("options") or []
        if question is None or not index.isdigit() or int(index) >= len(options):
            await telegram.send_message(user_id, "That question is no longer active.")
            return True
        await _save_answer_and_requeue(user_id, question, options[int(index)])
        return True

    if data.startswith("aa_review:"):
        # "aa_review:<action>:<token>" — the token names ONE queued review
        # (autoapply.db.decide_review). Token-less buttons from before
        # 2026-09-26, and taps on already-decided reviews, change nothing.
        _, action, *rest = data.split(":")
        token = rest[0] if rest else None
        if action == "stop":
            # Stopping is safe from any prompt, stale or not. Queued reviews
            # stay in Mongo and can still be answered after a restart.
            from autoapply import control
            bot_state.stop()
            await control.request_stop()
            await telegram.send_message(user_id, "🛑 Stopping AutoApply. Pending reviews are kept.")
            return True
        if action in ("approve", "skip"):
            app = await aa_db.decide_review(token, action)
            if app is None:
                await telegram.send_message(
                    user_id,
                    "That review prompt is no longer active — nothing was approved or skipped.",
                )
            elif action == "approve":
                await _wake()
                await telegram.send_message(
                    user_id, f"✅ Approved {_job_line(app)} — queued; {await _when_applied()}",
                    parse_mode="HTML")
            else:
                await telegram.send_message(user_id, f"⏭ Skipped {_job_line(app)}.", parse_mode="HTML")
        return True

    if data in ("aa_login:done", "aa_login:skip"):
        from autoapply import control
        decision = data.split(":", 1)[1]
        bot_state.set_login_decision(decision)       # a loop in this process
        await control.login_decision(decision)       # the Mac runner's loop
    return True
