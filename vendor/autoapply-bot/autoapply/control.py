"""Remote control: the job loop runs on the owner's Mac, Telegram runs on
Render (2026-10-02).

Why the split: measured in a 512MB container, headless Chromium was
OOM-killed during a LinkedIn Easy Apply even with images/fonts/media blocked
— and on Render that would take the digest and to-do bots down with it.
LinkedIn also trusts the owner's home IP far more than a datacenter's, and
Indeed only works with a visible browser. So:

- **Render** (the web service) handles `/autoapply` in the to-do bot. It
  never runs the loop: commands are written to the `control` doc here
  (`request_start` / `request_stop` / `wake` / `login_decision`).
- **The Mac** runs `scripts/runner.py` (kept alive by launchd),
  which calls `run_runner()`: it polls the control doc every few seconds,
  starts/stops `bot_loop` accordingly, relays wake-ups and login decisions to
  the in-process `bot_state`, and publishes a `runner` heartbeat doc that
  `/autoapply status` reads to say whether the Mac is online.

Everything else already went through Mongo (review decisions, answers,
pause, settings), and the loop sends its own Telegram messages from
wherever it runs. The loop lock (db.acquire_loop_lock) still guarantees one
loop at a time.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from autoapply import db as aa_db

logger = logging.getLogger(__name__)

CONTROL_ID = "loop_control"
RUNNER_ID = "runner"
POLL_SECONDS = 3
RUNNER_STALE_AFTER = timedelta(seconds=45)  # no heartbeat this long = offline
# Only ONE runner acts on the control doc at a time (e.g. the launchd one and
# a hand-started one): a second runner stands by until the lease lapses.
RUNNER_LOCK_ID = "runner"
RUNNER_LOCK_TTL = timedelta(seconds=30)
# Mongo unreachable at startup (DNS, wifi, Atlas): wait it out instead of
# crashing. launchd would otherwise restart the runner every 30s
# (ThrottleInterval) and the log filled with the same traceback.
CONNECT_BACKOFF_SECONDS = (30, 60, 120, 300)  # after 1, 2, 3, 4+ failures; 5 min cap


def _col(name: str):
    return aa_db.get_db()[name]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt):
    """Mongo hands back naive UTC datetimes."""
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


# ---------------------------------------------------------------------------
# Called by the Telegram bridge (Render)
# ---------------------------------------------------------------------------

async def request_start(overrides: dict | None) -> int:
    """Ask the runner to start a run. Returns the new run number."""
    doc = await _col("control").find_one_and_update(
        {"_id": CONTROL_ID},
        {"$set": {"desired": "running", "overrides": overrides or {}, "requested_at": _now()},
         "$inc": {"run_seq": 1}},
        upsert=True, return_document=True,
    )
    return doc["run_seq"]


async def request_stop() -> None:
    await _col("control").update_one(
        {"_id": CONTROL_ID}, {"$set": {"desired": "stopped", "requested_at": _now()}}, upsert=True)


async def wake() -> None:
    """Something to apply (an approval, a retry, a completed answer set)."""
    await _col("control").update_one({"_id": CONTROL_ID}, {"$inc": {"wake_seq": 1}}, upsert=True)


async def login_decision(decision: str) -> None:
    await _col("control").update_one(
        {"_id": CONTROL_ID},
        {"$set": {"login_decision": decision}, "$inc": {"login_seq": 1}}, upsert=True)


async def get_control() -> dict:
    return await _col("control").find_one({"_id": CONTROL_ID}) or {}


async def runner_status() -> dict:
    """{"online": bool, "loop_running": bool, "host": str, "last_seen": dt,
    "state": {...bot_state...}} — what the Mac runner last reported."""
    doc = await _col("control").find_one({"_id": RUNNER_ID}) or {}
    last = _aware(doc.get("last_seen"))
    doc["online"] = bool(last and _now() - last < RUNNER_STALE_AFTER)
    return doc


# ---------------------------------------------------------------------------
# The runner (the Mac)
# ---------------------------------------------------------------------------

class _KeepAwake:
    """macOS: hold `caffeinate -i` (no idle sleep) only while a run is
    active, so the Mac can still sleep normally when the bot isn't running.
    Closing the lid still sleeps it — runs pause until it wakes."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None

    def on(self) -> None:
        if self._proc is None and sys.platform == "darwin":
            try:
                self._proc = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
            except Exception as e:
                logger.warning("caffeinate unavailable: %s", e)

    def off(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            self._proc = None


async def connect_with_retry(stop: asyncio.Event | None = None) -> bool:
    """aa_db.connect(), retried with back-off until it works or `stop` is
    set. Returns False only when stopped first."""
    stop = stop or asyncio.Event()
    failures = 0
    while not stop.is_set():
        try:
            await aa_db.connect()
            if failures:
                logger.info("Mongo reachable after %d failed attempt(s)", failures)
            return True
        except Exception as e:
            failures += 1
            delay = CONNECT_BACKOFF_SECONDS[min(failures, len(CONNECT_BACKOFF_SECONDS)) - 1]
            logger.warning("Mongo connect failed (%s: %s) — retrying in %ss",
                           type(e).__name__, e, delay, exc_info=failures == 1)
            await aa_db.close()  # drop the half-made client so connect() tries again
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
    return False


async def run_runner(stop: asyncio.Event | None = None) -> None:
    """Poll the control doc and drive bot_loop on THIS machine until `stop`."""
    from autoapply import bot_loop
    from autoapply.state import bot_state

    stop = stop or asyncio.Event()
    host = f"{socket.gethostname()}:{os.getpid()}"
    keep_awake = _KeepAwake()
    # Sequence numbers are taken from the FIRST successful poll (inside the
    # retrying loop, so a Mongo blip at startup can't end the runner): a
    # wake/login decision issued before this runner existed isn't replayed,
    # but a desired "running" IS resumed (e.g. the Mac rebooted mid-run).
    seen_run = None
    seen_wake = seen_login = None
    logger.info("AutoApply runner up on %s (polling every %ss)", host, POLL_SECONDS)
    standby_logged = False
    poll_failures = 0

    while not stop.is_set():
        try:
            holder = await aa_db.acquire_lock(RUNNER_LOCK_ID, host, RUNNER_LOCK_TTL)
            if holder is not None:
                if not standby_logged:
                    logger.info("Another runner is active (%s) — standing by", holder.get("owner"))
                    standby_logged = True
                try:
                    await asyncio.wait_for(stop.wait(), timeout=max(POLL_SECONDS, 1))
                except asyncio.TimeoutError:
                    pass
                continue
            if standby_logged:
                logger.info("Runner lease acquired — now active")
                standby_logged = False
            ctl = await get_control()
            if seen_wake is None:
                seen_wake, seen_login = ctl.get("wake_seq", 0), ctl.get("login_seq", 0)
            desired = ctl.get("desired", "stopped")
            run_seq = ctl.get("run_seq", 0)
            running = bot_loop.is_running()

            if desired == "running" and not running and seen_run != run_seq:
                seen_run = run_seq
                overrides = ctl.get("overrides") or None
                logger.info("Starting run #%s %s", run_seq, overrides or "")
                if await bot_loop.start_loop(overrides):
                    keep_awake.on()
            elif desired == "running" and not running and seen_run == run_seq:
                # The run ended by itself (lock held elsewhere, no config, a
                # crash it reported) — don't restart it in a tight loop.
                await _col("control").update_one(
                    {"_id": CONTROL_ID, "run_seq": run_seq, "desired": "running"},
                    {"$set": {"desired": "stopped", "stopped_reason": "loop exited"}})
                keep_awake.off()
            elif desired == "stopped" and running:
                logger.info("Stop requested")
                await bot_loop.stop_loop()
                keep_awake.off()
            elif not running:
                keep_awake.off()

            if ctl.get("wake_seq", 0) != seen_wake:
                seen_wake = ctl.get("wake_seq", 0)
                bot_state.notify_work()
            if ctl.get("login_seq", 0) != seen_login:
                seen_login = ctl.get("login_seq", 0)
                if ctl.get("login_decision"):
                    bot_state.set_login_decision(ctl["login_decision"])

            await _col("control").update_one(
                {"_id": RUNNER_ID},
                {"$set": {"host": host, "last_seen": _now(), "loop_running": bot_loop.is_running(),
                          "state": bot_state.get_status_dict()}},
                upsert=True,
            )
            if poll_failures:
                logger.info("Runner poll recovered after %d failure(s)", poll_failures)
                poll_failures = 0
        except Exception as e:
            # The full traceback once per outage, then one line per poll
            # (a Mongo/DNS flap used to fill the log with identical dumps).
            poll_failures += 1
            if poll_failures == 1:
                logger.warning("Runner poll failed — retrying", exc_info=True)
            else:
                logger.warning("Runner poll failed (%d in a row: %s: %s) — retrying",
                               poll_failures, type(e).__name__, e)
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
        except asyncio.TimeoutError:
            pass

    if bot_loop.is_running():
        await bot_loop.stop_loop()
    keep_awake.off()
    if await aa_db.acquire_lock(RUNNER_LOCK_ID, host, RUNNER_LOCK_TTL) is None:  # only if ours
        await _col("control").update_one({"_id": RUNNER_ID},
                                         {"$set": {"last_seen": None, "loop_running": False}})
        await aa_db.release_lock(RUNNER_LOCK_ID, host)
    logger.info("AutoApply runner stopped")
