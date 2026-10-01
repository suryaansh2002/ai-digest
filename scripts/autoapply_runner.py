"""The AutoApply job runner for the owner's Mac (2026-10-02).

Runs the job-application loop HERE while Telegram (the to-do bot) runs on
Render: it polls the shared Mongo control doc (autoapply/control.py) and
starts/stops the loop on `/autoapply start|stop`, relays approvals and
answers as wake-ups, and reports "online" for `/autoapply status`.

Normally started by launchd (scripts/install_autoapply_runner.py) at login
and restarted if it crashes. To run it by hand instead:

    .venv/bin/python scripts/autoapply_runner.py

Logs: .autoapply_local/runner.log (rotated).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Before ANY project import: app/ and todo_bot/ read ".env" relative to the
# working directory, and launchd starts us somewhere else.
os.chdir(REPO)
sys.path.insert(0, str(REPO))

import asyncio  # noqa: E402
import logging  # noqa: E402
import signal  # noqa: E402
from logging.handlers import RotatingFileHandler  # noqa: E402

LOG_FILE = REPO / ".autoapply_local" / "runner.log"


def _setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    file_handler = RotatingFileHandler(LOG_FILE, maxBytes=5_000_000, backupCount=3)
    file_handler.setFormatter(fmt)
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers = [file_handler, stream]
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its URLs contain the bot token


async def _main() -> None:
    from autoapply import control, db as aa_db

    await aa_db.connect()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    try:
        await control.run_runner(stop)
    finally:
        await aa_db.close()


if __name__ == "__main__":
    _setup_logging()
    asyncio.run(_main())
