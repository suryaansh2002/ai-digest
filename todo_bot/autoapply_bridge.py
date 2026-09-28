"""Wires the /autoapply command + review/login-gate callback buttons into
THIS bot (the to-do bot) rather than the digest bot — corrected 2026-09-26;
autoapply's Telegram integration originally lived in app/bot/telegram.py, but
that's the wrong bot for this owner's workflow. See CLAUDE.md's "Planned:
AutoApply merge" section for the full history.

Owner-only, strictly — unlike the rest of this bot (open to anyone who finds
it, no allowlist; see todo_bot/config.py's Settings.is_owner docstring), the
autoapply commands/buttons can pause/resume/start/stop a job-application bot
and approve real submissions, so every entry point here checks
`settings.is_owner(user_id)` before doing anything. `TODO_OWNER_USER_ID` MUST
be set for this to do anything at all — with it unset (0), `is_owner()` is
False for everyone and these commands quietly no-op as "Unknown command."

Notifications (review/login gates, applied/error/captcha) go to
`settings.owner_user_id` as a chat_id — valid because in Telegram, a
private chat's `chat_id` equals the user's own `user_id`.
"""
from __future__ import annotations

import logging

from todo_bot import telegram
from todo_bot.config import settings

logger = logging.getLogger(__name__)


USAGE = ("Usage: /autoapply [status|start|stop|pause|resume|pending|manual|retry &lt;id&gt;|"
         "answer k=v|answers]\n"
         "• pending — reviews waiting for you\n"
         "• manual — jobs to apply to by hand (with links)\n"
         "• retry &lt;id&gt; — re-queue a login_required/error/needs_answers application\n"
         "• answer &lt;keyword&gt;=&lt;answer&gt; — a screening answer, used whenever a "
         "question contains the keyword (answer &lt;keyword&gt;= removes it)\n"
         "• answers — list saved answers")
LIST_LIMIT = 15


def _job_line(app) -> str:
    esc = telegram.html_escape
    return f"#{app.id} {esc(app.job_title)} @ {esc(app.company)}"


async def _send_pending(chat_id: int) -> None:
    from autoapply import db as aa_db
    apps = await aa_db.get_all_applications(status="pending_review", limit=LIST_LIMIT)
    approved = await aa_db.count_status("approved")
    if not apps:
        await telegram.send_message(chat_id, f"No reviews waiting. Approved and queued: {approved}.")
        return
    lines = [f"<b>{len(apps)} review(s) waiting</b> (buttons are on each review message):"]
    lines += [f"{_job_line(a)} · via {telegram.html_escape(a.apply_via or '?')}" for a in apps]
    lines.append(f"\nApproved and queued to apply: {approved}")
    await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")


async def _send_manual(chat_id: int) -> None:
    from autoapply import db as aa_db
    esc = telegram.html_escape
    apps = await aa_db.get_all_applications(status="manual_required", limit=LIST_LIMIT)
    if not apps:
        await telegram.send_message(chat_id, "Nothing waiting for a manual application.")
        return
    lines = [f"<b>Apply by hand</b> — newest {len(apps)}:"]
    for a in apps:
        reason = (a.error_message or "").removeprefix("Apply manually: ")
        lines.append(f'• <a href="{esc(a.apply_url)}">{esc(a.job_title)} @ {esc(a.company)}</a>'
                     f"\n  <i>{esc(reason)[:90]}</i>")
    await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")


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
    bot_state.notify_work()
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
    config = await aa_db.load_config()
    answers = (config.profile.screening_answers if config else {}) or {}
    if not answers:
        await telegram.send_message(chat_id, "No screening answers saved yet.")
        return
    lines = ["<b>Screening answers</b> (keyword → answer):"]
    lines += [f"• {esc(k)} → {esc(str(v))}" for k, v in sorted(answers.items())]
    await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")


async def handle_command(chat_id: int, user_id: int, arg: str) -> None:
    """`/autoapply [status|start|stop|pause|resume|pending|manual|retry <id>]`."""
    if not settings.is_owner(user_id):
        await telegram.send_message(chat_id, "Unknown command. Try /help.")
        return

    from autoapply import bot_loop as aa_loop
    from autoapply import db as aa_db
    from autoapply.state import bot_state

    action, _, rest = (arg or "status").strip().partition(" ")
    action = action.lower()
    try:
        if action == "start":
            started = await aa_loop.start_loop()
            await telegram.send_message(
                chat_id, "▶️ AutoApply bot loop started." if started else "Already running.",
            )
            return
        if action == "stop":
            stopped = await aa_loop.stop_loop()
            await telegram.send_message(
                chat_id, "🛑 AutoApply bot loop stopped." if stopped else "Not running.",
            )
            return
        if action == "pause":
            await aa_db.set_paused(True)
            await telegram.send_message(
                chat_id, "⏸️ AutoApply paused — it will skip applying until /autoapply resume.",
            )
            return
        if action == "resume":
            await aa_db.set_paused(False)
            bot_state.notify_work()
            await telegram.send_message(chat_id, "▶️ AutoApply resumed.")
            return
        if action == "pending":
            await _send_pending(chat_id)
            return
        if action == "manual":
            await _send_manual(chat_id)
            return
        if action == "retry":
            await _retry(chat_id, rest)
            return
        if action == "answer":
            await _answer(chat_id, rest)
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
        loop_status = bot_state.get_status_dict()
        pending = await aa_db.count_status("pending_review")
        approved = await aa_db.count_status("approved")
        lines = [
            f"<b>AutoApply</b> — loop {'running' if aa_loop.is_running() else 'stopped'}"
            + (", ⏸️ paused" if paused else ""),
            f"Applications: {summary['total']} total",
        ]
        if summary.get("by_status"):
            by_status = ", ".join(f"{k}: {v}" for k, v in summary["by_status"].items())
            lines.append(f"By status: {by_status}")
        lines.append(f"Reviews waiting: {pending} · approved, queued: {approved} "
                     f"· applied today: {loop_status['applied_today']}")
        if loop_status["awaiting_login"]:
            ctx = loop_status["login_context"] or {}
            lines.append(f"⏳ Waiting on manual login at {ctx.get('domain', '?')}.")
        if heartbeat:
            lines.append(f"Last heartbeat: {heartbeat.get('ts')} ({heartbeat.get('status', '?')})")
        else:
            lines.append("Last heartbeat: none yet — run /autoapply start.")
        await telegram.send_message(chat_id, "\n".join(lines), parse_mode="HTML")
    except Exception:
        logger.exception("/autoapply command failed")
        await telegram.send_message(chat_id, "AutoApply isn't reachable right now (Mongo connection issue?).")


async def handle_callback(user_id: int, data: str) -> bool:
    """Review / login button taps. Returns True if `data` was one of ours (so
    the caller knows not to fall through to its own routing)."""
    if not (data.startswith("aa_review:") or data.startswith("aa_login:")):
        return False
    if not settings.is_owner(user_id):
        return True  # ours, but silently ignored for a non-owner

    from autoapply import db as aa_db
    from autoapply.state import bot_state

    if data.startswith("aa_review:"):
        # "aa_review:<action>:<token>" — the token names ONE queued review
        # (autoapply.db.decide_review). Token-less buttons from before
        # 2026-09-26, and taps on already-decided reviews, change nothing.
        _, action, *rest = data.split(":")
        token = rest[0] if rest else None
        if action == "stop":
            # Stopping is safe from any prompt, stale or not. Queued reviews
            # stay in Mongo and can still be answered after a restart.
            bot_state.stop()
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
                bot_state.notify_work()
                await telegram.send_message(
                    user_id, f"✅ Approved {_job_line(app)} — queued; it'll be applied shortly.",
                    parse_mode="HTML")
            else:
                await telegram.send_message(user_id, f"⏭ Skipped {_job_line(app)}.", parse_mode="HTML")
        return True

    if data == "aa_login:done":
        bot_state.set_login_decision("done")
    elif data == "aa_login:skip":
        bot_state.set_login_decision("skip")
    return True
