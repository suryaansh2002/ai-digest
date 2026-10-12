"""The AutoApply job runner for the owner's Mac (2026-10-02).

Runs the job-application loop HERE while Telegram (the to-do bot) runs on
Render: it polls the shared Mongo control doc (autoapply/control.py) and
starts/stops the loop on `/autoapply start|stop`, relays approvals and
answers as wake-ups, and reports "online" for `/autoapply status`.

Normally started by launchd (scripts/install_runner.py) at login
and restarted if it crashes. To run it by hand instead:

    .venv/bin/python scripts/runner.py [--telegram [--delete-webhook]]

--telegram also serves the Telegram side here, by long polling
(autoapply/telegram_poll.py): the whole bot on this machine, with no webhook
host. Leave it off when another host (a webhook) serves the bot.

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

import argparse  # noqa: E402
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


async def _main(telegram: bool, delete_webhook: bool) -> None:
    from autoapply import control, db as aa_db

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    # Mongo down at startup (DNS, wifi): wait with back-off rather than
    # crash and let launchd restart us every 30s.
    if not await control.connect_with_retry(stop):
        return
    tasks = [asyncio.create_task(control.run_runner(stop), name="runner")]
    if telegram:
        from autoapply import telegram_poll
        tasks.append(asyncio.create_task(
            telegram_poll.poll_forever(stop, delete_webhook=delete_webhook), name="telegram"))
    try:
        # The runner keeps going if Telegram polling can't start (e.g. the
        # bot has a webhook): the error is logged, and commands from another
        # host still work.
        for done in asyncio.as_completed(tasks):
            try:
                await done
            except Exception:
                logging.getLogger("runner").exception("A runner task failed")
    finally:
        stop.set()
        await aa_db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--telegram", action="store_true",
                        help="also serve Telegram here by long polling (no webhook host)")
    parser.add_argument("--delete-webhook", action="store_true",
                        help="with --telegram: remove the bot's webhook first")
    args = parser.parse_args()
    _setup_logging()
    asyncio.run(_main(args.telegram, args.delete_webhook))
