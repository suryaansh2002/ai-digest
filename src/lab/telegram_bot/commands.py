"""Command handlers (python-telegram-bot). No trading logic: they read state, write control flags,
and /flatten (after confirmation) closes everything through the shared paper broker.

Auth is enforced before any handler runs (main.auth_gate), so handlers assume an allowed chat.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from lab import alerts
from lab.config import NY
from lab.telegram_bot import digests as dg
from lab.telegram_bot.monitor import flatten_confirm_valid

HELP = """Commands
/status - running/paused, last & next iteration, LLM headroom, uptime
/positions - open positions, P&L, stop levels
/pnl [today|week|run] - P&L vs SPY
/orders - open orders and today's trades
/decisions [TICKER] - latest decisions
/cost - LLM calls and $ today / month-to-date
/watchlist - active and shadow watchlists
/pause - stop new entries (positions and stops stay)
/resume - clear pause
/flatten - close ALL positions and pause (asks to confirm)
/digest - post-close style digest now"""


def _ops(ctx: ContextTypes.DEFAULT_TYPE) -> dg.Ops:
    return ctx.bot_data["ops"]


async def _reply(update: Update, text: str, **kw) -> None:
    for i in range(0, len(text), 3900):           # Telegram limit is 4096 chars
        await update.effective_message.reply_text(text[i:i + 3900], **kw)


async def _run(fn, *args):
    return await asyncio.to_thread(fn, *args)


def _today() -> str:
    return f"{datetime.now(NY):%Y-%m-%d}"


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply(update, HELP)


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops, now = _ops(ctx), datetime.now(NY)
    tz = ctx.bot_data["cfg"].telegram.operator_tz_display

    def build() -> str:
        from lab.telegram_bot.monitor import next_iteration_time

        it = ops.last_iteration()
        live = ops.journal.last_heartbeat("trader")
        sessions = [x for x in (dg.market_session((now + timedelta(days=i)).date()) for i in range(10)) if x]
        nxt = next_iteration_time(now, sessions)
        next_txt = f"{nxt:%a %d %b} {dg.both_times(nxt, tz)}" if nxt else "unknown"
        running = (ctx.bot_data.get("service_state") or {}).get("child") is not None
        last_txt = "none yet"
        if it:
            when = dg.both_times(it["ts"], tz)
            dry = " (dry run)" if it.get("dry_run") else ""
            if it.get("completed"):
                last_txt = f"{when}: analyzed {it['tickers_analyzed']}, skipped {it['tickers_skipped']}{dry}"
            elif running and it.get("finished_ts") is None:
                done = ops.journal.db.decisions.count_documents({"iteration_id": str(it["_id"])})
                last_txt = f"RUNNING since {when}: {done}/{len(ops.cfg.watchlist)} tickers decided{dry}"
            else:
                last_txt = f"{when}: did not complete (interrupted or failed){dry}"
        live_txt = "never" if live is None else f"{int((now - live).total_seconds() // 60)} min ago"
        uptime = now - ctx.bot_data["started_at"]
        return "\n".join([
            f"State: {'PAUSED' if ops.journal.is_paused() else 'active'}{dg.dry_tag(ops.broker.dry_run)}",
            f"Service heartbeat: {live_txt}",
            f"Last iteration: {last_txt}",
            f"Next iteration: {next_txt}",
            "LLM headroom today:",
            dg.format_headroom(ops.provider_headroom(_today())),
            f"Bot uptime: {str(uptime).split('.')[0]}",
        ])

    await _reply(update, await _run(build))


async def cmd_positions(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops = _ops(ctx)
    text = await _run(lambda: dg.format_positions(ops.positions(), ops.stop_levels()))
    await _reply(update, text)


async def cmd_pnl(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops = _ops(ctx)
    period = (ctx.args[0].lower() if ctx.args else "today")
    if period not in ("today", "week", "run"):
        await _reply(update, "Usage: /pnl [today|week|run]")
        return

    def build() -> str:
        now = datetime.now(NY)
        if period == "today":
            a = ops.account()
            change, change_pct, since = a["day_pnl"], a["day_pct"], None
        elif period == "week":
            change, change_pct = ops.equity_change(7)
            since = (now - timedelta(days=7)).date()
        else:
            change, change_pct = ops.equity_change(None)
            since = ops.cfg.run.window.start
        spy = ops.spy_return(since)
        return f"P&L ({period}): {dg.money(change, True)} ({dg.pct(change_pct)})  |  SPY {dg.pct(spy)}"

    await _reply(update, await _run(build))


async def cmd_orders(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops = _ops(ctx)

    def build() -> str:
        lines = ["Open orders:"]
        for o in ops.open_orders():
            px = f" limit {o['limit']:.2f}" if o["limit"] else (f" stop {o['stop']:.2f}" if o["stop"] else "")
            lines.append(f"  {o['side']} {o['ticker']} x{o['qty']:g} {o['type']}{px}")
        if len(lines) == 1:
            lines.append("  none")
        trades = ops.trades(_today())
        lines.append(f"Today's orders ({len(trades)}):")
        for t in trades:
            lines.append(f"  {t['side']} {t['ticker']} x{t['qty']:g} {t['status']}"
                         + (f" @ {t['avg_fill_price']:.2f}" if t["avg_fill_price"] else ""))
        return "\n".join(lines)

    await _reply(update, await _run(build))


async def cmd_decisions(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops = _ops(ctx)
    ticker = ctx.args[0] if ctx.args else None
    rows = await _run(ops.last_decisions, ticker, 5 if ticker else 10)
    if not rows:
        await _reply(update, "No decisions yet.")
        return
    lines = []
    for r in rows:
        levels = f" entry {r['entry']:.2f} stop {r['sl']:.2f} tp {r['tp']:.2f}" if r["direction"] == "LONG" and r["sl"] else ""
        why = (r["rationale"] or r["raw_output"] or "")[:110].replace("\n", " ")
        when = r["bar_close_ts"].astimezone(NY).strftime("%m-%d %H:%M") if r.get("bar_close_ts") else "?"
        out = r.get("outcome") or {}
        scored = f" | next bar {out['ret']:+.2%} {'right' if out['hit'] else 'wrong'}" if "ret" in out else ""
        lines.append(f"{when} {r['ticker']} {r['direction']}{levels} [{(r.get('model') or '').split('/')[-1]}]{scored}\n  {why}")
    await _reply(update, "\n".join(lines))


async def cmd_cost(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops = _ops(ctx)
    now = datetime.now(NY)

    def build() -> str:
        lines = []
        for label, since in (("Today", f"{now:%Y-%m-%d}"), ("Month to date", f"{now:%Y-%m-01}")):
            usage = ops.llm_usage(since)
            total = sum(v["usd"] or 0 for v in usage.values())
            lines.append(f"{label}: {sum(v['n'] for v in usage.values())} calls, ${total:.2f}")
            for name, v in usage.items():
                lines.append(f"  {name}: {v['n']} calls ({v['errors'] or 0} errors), {v['tin'] or 0:,} in / {v['tout'] or 0:,} out tok, ${v['usd'] or 0:.2f}")
        return "\n".join(lines)

    await _reply(update, await _run(build))


async def cmd_watchlist(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ops = _ops(ctx)
    shadow = await _run(ops.shadow_list)
    await _reply(update, f"Active: {' '.join(ops.cfg.watchlist)}\nShadow: {' '.join(shadow) if shadow else 'not available yet (Phase 8)'}")


async def cmd_pause(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await _run(_ops(ctx).journal.set_control, "paused", "true", f"telegram:{update.effective_chat.id}")
    await _reply(update, "Paused. No new entries from the next iteration; open positions and their stops stay in place.")


async def cmd_resume(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await _run(_ops(ctx).journal.set_control, "paused", "false", f"telegram:{update.effective_chat.id}")
    await _reply(update, "Resumed. Trading continues from the next iteration.")


async def cmd_flatten(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.now(NY)
    if ctx.args and ctx.args[0] == "CONFIRM":
        if flatten_confirm_valid(ctx.chat_data.get("flatten_requested_at"), now):
            await _do_flatten(update, ctx)
        else:
            await _reply(update, "No pending /flatten in the last 60 s. Send /flatten first.")
        return
    ctx.chat_data["flatten_requested_at"] = now
    positions = await _run(_ops(ctx).positions)
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Confirm flatten", callback_data="flatten:confirm"),
                                      InlineKeyboardButton("Cancel", callback_data="flatten:cancel")]])
    await _reply(update, f"Close ALL {len(positions)} position(s), cancel all orders, and pause?\n"
                         f"Confirm within 60 s (button or '/flatten CONFIRM').", reply_markup=keyboard)


async def on_flatten_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if query.data == "flatten:cancel":
        ctx.chat_data.pop("flatten_requested_at", None)
        await query.edit_message_text("Flatten cancelled.")
        return
    if not flatten_confirm_valid(ctx.chat_data.get("flatten_requested_at"), datetime.now(NY)):
        await query.edit_message_text("Confirmation expired. Send /flatten again.")
        return
    await query.edit_message_text("Flattening...")
    await _do_flatten(update, ctx)


async def _do_flatten(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    ctx.chat_data.pop("flatten_requested_at", None)
    ops = _ops(ctx)
    who = f"telegram:{update.effective_chat.id}"
    await _run(ops.journal.set_control, "paused", "true", who)     # pause first so the trader can't re-enter
    try:
        results = await _run(ops.broker.flatten_all)
    except Exception as exc:
        await _run(alerts.raise_alert, ops.journal, "broker_error", f"/flatten failed: {type(exc).__name__}: {exc}"[:300])
        await _reply(update, f"Flatten FAILED: {type(exc).__name__}. Trading is paused. Check Alpaca directly.")
        return
    await _run(ops.journal.enqueue_alert, alerts.WARNING, "flatten", f"Flatten executed by {who}: {len(results)} position(s).")
    lines = [f"Flatten sent for {len(results)} position(s); trading PAUSED (/resume to restart)."]
    lines += [f"  {r['symbol']}: HTTP {r['status']}" for r in results]
    await _reply(update, "\n".join(lines))


async def cmd_digest(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    from lab.telegram_bot.main import build_post_close

    await _reply(update, await _run(build_post_close, ctx.bot_data["ops"], datetime.now(NY).date()))


COMMANDS = {
    "help": cmd_help, "start": cmd_help, "status": cmd_status, "positions": cmd_positions, "pnl": cmd_pnl,
    "orders": cmd_orders, "decisions": cmd_decisions, "cost": cmd_cost, "watchlist": cmd_watchlist,
    "pause": cmd_pause, "resume": cmd_resume, "flatten": cmd_flatten, "digest": cmd_digest,
}
