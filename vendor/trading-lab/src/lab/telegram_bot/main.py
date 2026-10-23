"""Telegram ops bot wiring: allowlist gate, handlers, alert sender, monitor + digests.

The lifecycle (webhook vs polling, scheduler, iteration child) is owned by lab.service; this module
only registers handlers and provides the job callbacks. No trading logic beyond /flatten.
"""

from __future__ import annotations

import logging
from datetime import date, datetime

from telegram import Update
from telegram.ext import Application, ApplicationHandlerStop, CallbackQueryHandler, CommandHandler, ContextTypes, TypeHandler

from lab import alerts
from lab.config import NY
from lab.telegram_bot import commands
from lab.telegram_bot import digests as dg
from lab.telegram_bot.auth import is_allowed
from lab.telegram_bot.monitor import due_digests, heartbeat_problem

log = logging.getLogger("lab.bot")
SEVERITY_PREFIX = {"critical": "CRITICAL", "warning": "WARNING", "info": "INFO"}

# httpx logs full request URLs at INFO, and Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


# ------------------------------------------------------------------------------------------ digests
def build_pre_open(ops: dg.Ops, session) -> str:
    positions = ops.positions()
    tickers = list(ops.cfg.watchlist) + [p["ticker"] for p in positions]
    try:      # optional section: never let it block the digest
        earnings = dg.format_earnings(ops.upcoming_earnings(session.day, tickers), int(getattr(ops.cfg.risk, "earnings_block_sessions", 2)))
    except Exception as exc:
        earnings = f"  unavailable ({type(exc).__name__})"
    return dg.format_pre_open(
        session=session, acct=ops.account(), positions=positions, watchlist=list(ops.cfg.watchlist), earnings=earnings,
        shadow=ops.shadow_list(), headroom=ops.provider_headroom(f"{session.day}"), paused=ops.journal.is_paused(),
        dry_run=ops.broker.dry_run, operator_tz=ops.cfg.telegram.operator_tz_display,
    )


def build_post_close(ops: dg.Ops, day: date) -> str:
    now = datetime.now(NY)
    session = dg.market_session(day) or dg.Session(day, now, now.replace(hour=16, minute=0))
    d = f"{day}"
    hit_today, hit_all = ops.hit_rates(d)
    return dg.format_post_close(
        session=session, acct=ops.account(), spy_today=ops.spy_return(None), run=ops.equity_change(None),
        spy_run=ops.spy_return(ops.cfg.run.window.start), trades=ops.trades(d), positions=ops.positions(),
        breakdown=ops.decision_breakdown(d), usage_today=ops.llm_usage(d), usage_mtd=ops.llm_usage(f"{day:%Y-%m-01}"),
        alerts=ops.alerts_today(d), dry_run=ops.broker.dry_run, hit_today=hit_today, hit_all=hit_all,
    )


# ------------------------------------------------------------------------------------------ handlers / jobs
async def auth_gate(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if is_allowed(chat.id if chat else None, ctx.bot_data["allowed"]):
        return
    user = update.effective_user
    who = f"chat_id={chat.id if chat else None} user=@{getattr(user, 'username', None)} id={getattr(user, 'id', None)}"
    log.warning("Ignored update from non-allowlisted %s", who)
    await commands._run(alerts.raise_alert, ctx.bot_data["ops"].journal, "unauthorized",
                        f"Ignored a message from a non-allowlisted chat ({who}).", alerts.WARNING)
    raise ApplicationHandlerStop


async def send_alerts(ctx: ContextTypes.DEFAULT_TYPE) -> None:
    journal = ctx.bot_data["ops"].journal
    owner = ctx.bot_data.get("instance_id", "bot")
    for _ in range(20):                       # bounded per tick
        a = await commands._run(journal.claim_pending_alert, owner)
        if a is None:
            return
        text = f"{SEVERITY_PREFIX.get(a['severity'], a['severity'].upper())} [{a['type']}]\n{a['message']}"
        try:
            for chat_id in ctx.bot_data["allowed"]:
                await ctx.bot.send_message(chat_id, text[:4000])
            await commands._run(journal.mark_alert_sent, a["_id"])
        except Exception as exc:  # release the claim; retried next tick
            log.warning("alert send failed: %s", type(exc).__name__)
            await commands._run(journal.release_alert, a["_id"])
            return


async def monitor(ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops: dg.Ops = ctx.bot_data["ops"]
    now = datetime.now(NY)
    state = ctx.bot_data.get("service_state") or {}

    def check() -> list[str]:
        ops.journal.heartbeat("trader")      # the service process is alive (the pinger covers its death)
        session = dg.market_session(now.date())
        last = ops.journal.last_ran_iteration()
        problem = heartbeat_problem(now, session, now, last.get("finished_ts") if last else None,
                                    running=state.get("child") is not None, started_at=state.get("started_at"))
        if problem:
            alerts.raise_alert(ops.journal, "heartbeat_missing", problem)
        tg = ops.cfg.telegram.digests
        sent = {k for k in (f"pre:{now.date()}", f"post:{now.date()}") if ops.journal.control(f"digest_sent:{k}")}
        return due_digests(now, session, sent, pre_minutes=tg.pre_open_minutes_before, post_minutes=tg.post_close_minutes_after)

    for key in await commands._run(check):
        try:
            if key.startswith("pre"):
                text = await commands._run(build_pre_open, ops, dg.market_session(now.date()))
            else:
                text = await commands._run(build_post_close, ops, now.date())
            for chat_id in ctx.bot_data["allowed"]:
                await ctx.bot.send_message(chat_id, text[:4000])
            await commands._run(ops.journal.set_control, f"digest_sent:{key}", now.isoformat(timespec="seconds"), "bot")
        except Exception as exc:
            log.warning("digest %s failed: %s: %s", key, type(exc).__name__, exc)


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("handler error: %s: %s", type(ctx.error).__name__, ctx.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text(f"Error: {type(ctx.error).__name__}. Details in the service log.")


def register(app: Application, ops: dg.Ops, allowed: frozenset[int]) -> None:
    app.bot_data.update(ops=ops, cfg=ops.cfg, allowed=allowed, started_at=datetime.now(NY))
    app.add_handler(TypeHandler(Update, auth_gate), group=-1)
    for name, fn in commands.COMMANDS.items():
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(CallbackQueryHandler(commands.on_flatten_button, pattern=r"^flatten:"))
    app.add_error_handler(on_error)
