"""Always-on trading service: designed to be co-hosted inside ai-digest's FastAPI app on Render.

    from lab import service as trading
    app.mount("/trading", trading.app)          # webhook + health routes
    await trading.start()  /  await trading.stop()   # from the host's lifespan

What runs here (light: no pandas, no LLM stack):
  - Telegram ops bot: webhook mode (TRADING_PUBLIC_URL set) or long polling (local runs)
  - hourly iteration at :31 ET on trading days, each one a child process `python -m lab.iteration`
    (heavy stack + memory live and die with the child; an OOM kills the child, not the host)
  - monitor (60 s): service heartbeat, stalled-iteration alerts, pre-open / post-close digests
  - alert sender (15 s): drains the journal's alerts collection to the operator chat
  - GET /health: 503 when trading is unhealthy during market hours, so the host's uptime pinger can
    alert if this whole process dies (an in-process monitor can't report its own death)
Startup failures raise; the host must catch them so ai-digest keeps running without trading.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import socket
import sys
import uuid
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from lab import alerts
from lab.config import NY, dry_run, load_config, load_env, require_env

log = logging.getLogger("lab.service")

MOUNT_PATH = os.environ.get("TRADING_MOUNT_PATH", "/trading")
WEBHOOK_ROUTE = "/telegram/webhook"
ITERATION_TIMEOUT_S = 55 * 60
CATCH_UP_IF_OLDER_THAN = timedelta(minutes=50)
CHILD_ENV = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
             "MALLOC_ARENA_MAX": "2", "MPLBACKEND": "Agg", "PYTHONUNBUFFERED": "1"}

# Unique per process: Render runs old + new instances side by side during a deploy.
INSTANCE_ID = f"{os.environ.get('RENDER_INSTANCE_ID') or socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
ITERATION_LOCK = "iteration"
QH_NOISE = ("Using precomputed", "No precomputed")

app = FastAPI(title="trading-lab")
_state: dict[str, Any] = {"ptb": None, "ops": None, "child": None, "mode": None, "started_at": None, "stopping": False}


# ------------------------------------------------------------------------------------------ routes
@app.post(WEBHOOK_ROUTE)
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    from telegram import Update

    secret = os.environ.get("TRADING_TELEGRAM_WEBHOOK_SECRET", "")
    if not secret or not hmac.compare_digest(x_telegram_bot_api_secret_token or "", secret):
        raise HTTPException(status_code=403)
    ptb = _state["ptb"]
    if ptb is None:
        raise HTTPException(status_code=503, detail="trading bot not started")
    await ptb.update_queue.put(Update.de_json(await request.json(), ptb.bot))
    return {"ok": True}


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    ops = _state["ops"]
    if ops is None:
        return JSONResponse({"status": "not_started"}, status_code=503)
    status, code = await asyncio.to_thread(_health_status, ops)
    return JSONResponse(status, status_code=code)


def _health_status(ops) -> tuple[dict, int]:
    from lab.journal import peak_rss_mb
    from lab.telegram_bot import digests as dg
    from lab.telegram_bot.monitor import heartbeat_problem

    now = datetime.now(NY)
    last = ops.journal.last_ran_iteration()
    finished = last.get("finished_ts") if last else None
    problem = heartbeat_problem(now, dg.market_session(now.date()), now, finished,
                                running=_state["child"] is not None, started_at=_state["started_at"])
    body = {"status": "degraded" if problem else "ok", "problem": problem, "paused": ops.journal.is_paused(),
            "dry_run": ops.broker.dry_run, "iteration_running": _state["child"] is not None, "service_rss_mb": peak_rss_mb(),
            "last_completed_iteration": finished.isoformat() if finished else None, "mode": _state["mode"]}
    return body, (503 if problem else 200)


# ------------------------------------------------------------------------------------------ iteration child
async def run_iteration_child(reason: str) -> int | None:
    """Spawn one iteration; returns its exit code (None if skipped because one is already running)."""
    ops = _state["ops"]
    if _state["child"] is not None:
        alerts.raise_alert(ops.journal, "iteration_overrun", "Previous iteration still running; skipped this slot.", alerts.WARNING)
        return None
    if not await asyncio.to_thread(ops.journal.acquire_lock, ITERATION_LOCK, INSTANCE_ID, ITERATION_TIMEOUT_S + 120):
        log.info("iteration lock held by another instance (deploy overlap?); skipping (%s)", reason)
        return None
    src_dir = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, **CHILD_ENV, "PYTHONPATH": os.pathsep.join(p for p in (src_dir, os.environ.get("PYTHONPATH", "")) if p)}
    log.info("starting iteration child (%s)", reason)
    proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "lab.iteration", env=env,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    _state["child"] = proc
    tail: deque[str] = deque(maxlen=15)

    async def pump():
        async for raw in proc.stdout:
            line = raw.decode(errors="replace").rstrip()
            if not line.startswith(QH_NOISE):
                tail.append(line)
            log.info("[iteration] %s", line)

    timed_out = False
    try:
        await asyncio.wait_for(asyncio.gather(pump(), proc.wait()), timeout=ITERATION_TIMEOUT_S)
    except asyncio.TimeoutError:
        timed_out = True
        proc.kill()
        await proc.wait()
        alerts.raise_alert(ops.journal, "iteration_failed", f"Iteration killed after {ITERATION_TIMEOUT_S // 60} min timeout.")
    finally:
        _state["child"] = None
        await asyncio.to_thread(ops.journal.release_lock, ITERATION_LOCK, INSTANCE_ID)
    code = proc.returncode
    if _state["stopping"] and code in (-15, -9):
        log.info("iteration child stopped by shutdown (deploy/restart); the next instance catches up")
        return code
    if code not in (0, None) and not timed_out:
        why = "killed by SIGKILL (likely out of memory)" if code == -9 else f"exit code {code}"
        alerts.raise_alert(ops.journal, "iteration_failed", f"Iteration child failed: {why}.\n" + "\n".join(list(tail)[-6:]))
    return code


async def iteration_job(context) -> None:
    from lab.telegram_bot import digests as dg

    now = datetime.now(NY)
    session = await asyncio.to_thread(dg.market_session, now.date())
    if not session or not (session.open <= now < session.close):
        return
    await run_iteration_child("scheduled")


async def preflight_job(context) -> None:
    """After a (re)start with the market closed, import the child's heavy stack once. A rebuild that drops a
    dependency (2026-11-02: python-dateutil 4.0 no longer pulled in `six` for mplfinance) otherwise surfaces only
    when the next round crashes. Skipped in session: a live round would hit the same error, and memory is tight."""
    from lab.telegram_bot import digests as dg

    ops, now = _state["ops"], datetime.now(NY)
    session = await asyncio.to_thread(dg.market_session, now.date())
    if (session and session.open - timedelta(minutes=5) <= now < session.close) or _state["child"] is not None:
        return
    src_dir = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, **CHILD_ENV, "PYTHONPATH": os.pathsep.join(p for p in (src_dir, os.environ.get("PYTHONPATH", "")) if p)}
    proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "lab.iteration", "--check", env=env,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=180)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        out = b"timed out after 180 s"
    if proc.returncode != 0:
        tail = "\n".join(out.decode(errors="replace").strip().splitlines()[-6:])
        alerts.raise_alert(ops.journal, "preflight_failed", f"The iteration child cannot start (exit {proc.returncode}); "
                           f"rounds will fail until fixed.\n{tail}")
    else:
        log.info("preflight ok: iteration child imports load")


async def earnings_job(context) -> None:
    """Prefetch today's earnings calendar so the 09:31 child and the pre-open digest find it cached."""
    from lab.earnings import CACHE_ID, EarningsCalendar

    ops = _state["ops"]
    try:
        _cal, problem = await asyncio.to_thread(EarningsCalendar.load, ops.journal.db, datetime.now(NY).date())
        doc = await asyncio.to_thread(ops.journal.db.cache.find_one, {"_id": CACHE_ID}, {"source": 1, "errors": 1, "fetched_day": 1})
        log.info("earnings calendar: %s", problem or f"ok ({doc})")
    except Exception as exc:
        log.warning("earnings prefetch failed: %s: %s", type(exc).__name__, exc)


async def catch_up_job(context) -> None:
    """After a restart mid-session (e.g. a Render deploy), run now instead of waiting for the next :31."""
    from lab.telegram_bot import digests as dg

    ops, now = _state["ops"], datetime.now(NY)
    session = await asyncio.to_thread(dg.market_session, now.date())
    if not session or not (session.open + timedelta(minutes=1) <= now < session.close - timedelta(minutes=5)):
        return
    # Only COMPLETED iterations count: one cut off by the restart that started us must not suppress the catch-up.
    last = await asyncio.to_thread(ops.journal.db.iterations.find_one, {"completed": True}, sort=[("ts", -1)])
    if (last is None or now - last["ts"] > CATCH_UP_IF_OLDER_THAN) and _state["child"] is None:
        await run_iteration_child("catch-up after start")


# ------------------------------------------------------------------------------------------ lifecycle
async def start() -> None:
    """Start the bot, scheduler and monitors. Raises on misconfiguration (host should catch + continue)."""
    from apscheduler.triggers.cron import CronTrigger
    from telegram.ext import Application

    from lab.alpaca_rest import AlpacaPaperRest, ServiceBroker
    from lab.journal import Journal
    from lab.telegram_bot import digests as dg
    from lab.telegram_bot import main as bot
    from lab.telegram_bot.auth import allowed_chat_ids

    if _state["ptb"] is not None:
        return
    _state["started_at"] = datetime.now(NY)
    _state["stopping"] = False
    load_env()
    cfg = load_config()
    token = require_env("TRADING_TELEGRAM_BOT_TOKEN")
    allowed = allowed_chat_ids()
    if not allowed:
        raise RuntimeError("TRADING_TELEGRAM_ALLOWED_CHAT_IDS is empty: refusing to start a bot that answers nobody.")
    rest = AlpacaPaperRest()                     # paper base URL is a constant; require_paper_env inside
    journal = await asyncio.to_thread(Journal.from_env)
    broker = ServiceBroker(rest, dry_run=dry_run())
    ops = dg.Ops(cfg, journal, broker)
    dg.set_calendar_client(rest)

    public_url = os.environ.get("TRADING_PUBLIC_URL", "").strip().rstrip("/")
    builder = Application.builder().token(token)
    if public_url:
        builder = builder.updater(None)
    ptb = builder.build()
    bot.register(ptb, ops, allowed)
    ptb.bot_data["service_state"] = _state      # lets the monitor see "iteration running" / start time
    ptb.bot_data["instance_id"] = INSTANCE_ID   # alert claims
    jq = ptb.job_queue
    jq.run_repeating(bot.send_alerts, interval=15, first=5, name="trading_alerts")
    jq.run_repeating(bot.monitor, interval=60, first=10, name="trading_monitor")
    jq.run_custom(iteration_job, job_kwargs={"trigger": CronTrigger(day_of_week="mon-fri", hour="9-15", minute=31, timezone=NY),
                                             "max_instances": 1, "coalesce": True, "misfire_grace_time": 300},
                  name="trading_iteration")
    jq.run_custom(earnings_job, job_kwargs={"trigger": CronTrigger(day_of_week="mon-fri", hour=8, minute=0, timezone=NY),
                                            "coalesce": True, "misfire_grace_time": 3600}, name="trading_earnings")
    jq.run_once(earnings_job, when=90, name="trading_earnings_start")
    jq.run_once(preflight_job, when=30, name="trading_preflight")
    # Retried for 10 min: right after a deploy the old instance may still hold the iteration lock.
    jq.run_repeating(catch_up_job, interval=120, first=60, last=660, name="trading_catch_up")

    await ptb.initialize()
    if public_url:
        secret = require_env("TRADING_TELEGRAM_WEBHOOK_SECRET")
        await ptb.bot.set_webhook(f"{public_url}{MOUNT_PATH}{WEBHOOK_ROUTE}", secret_token=secret,
                                  allowed_updates=["message", "callback_query"])
        _state["mode"] = "webhook"
    else:
        info = await ptb.bot.get_webhook_info()
        if info.url and os.environ.get("TRADING_ALLOW_WEBHOOK_TAKEOVER", "") != "1":
            await ptb.shutdown()
            raise RuntimeError("A webhook is registered for this bot (production?). Refusing to long-poll and steal it; "
                               "set TRADING_ALLOW_WEBHOOK_TAKEOVER=1 to override.")
        _state["mode"] = "polling"
    await ptb.start()
    if not public_url:
        await ptb.updater.start_polling(allowed_updates=["message", "callback_query"], drop_pending_updates=True)
    _state.update(ptb=ptb, ops=ops)
    alerts.raise_alert(journal, "trader_started",
                       f"Trading service started ({_state['mode']}, {'DRY RUN' if broker.dry_run else 'PAPER ORDERS'}).", alerts.INFO)
    log.info("trading service started: mode=%s dry_run=%s db=%s", _state["mode"], broker.dry_run, journal.db.name)


async def stop() -> None:
    _state["stopping"] = True
    child, ptb = _state.get("child"), _state.get("ptb")
    if child is not None and child.returncode is None:
        child.terminate()
        try:
            await asyncio.wait_for(child.wait(), timeout=20)
        except asyncio.TimeoutError:
            child.kill()
    if ptb is not None:
        try:
            if ptb.updater and ptb.updater.running:
                await ptb.updater.stop()
            await ptb.stop()
            await ptb.shutdown()
        except Exception:
            log.warning("trading bot shutdown failed", exc_info=True)
    ops = _state.get("ops")
    if ops is not None:
        try:
            await asyncio.to_thread(ops.journal.release_lock, ITERATION_LOCK, INSTANCE_ID)
        except Exception:
            pass
    _state.update(ptb=None, ops=None, child=None)
