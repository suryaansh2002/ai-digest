"""Run only the Telegram side of AutoApply, by long polling (no public URL).

    .venv/bin/python scripts/telegram_poll.py [--delete-webhook]

Usually you don't need this: `scripts/runner.py --telegram` (what
`scripts/install_runner.py --telegram` installs) polls inside the runner.
This is for running the Telegram side on its own, e.g. on another always-on
machine. See autoapply/telegram_poll.py and docs/setup.md.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
os.chdir(REPO)              # .env is read from the working directory
sys.path.insert(0, str(REPO))

import argparse  # noqa: E402
import asyncio  # noqa: E402
import logging  # noqa: E402
import signal  # noqa: E402


async def _main(delete_webhook: bool) -> None:
    from autoapply import db as aa_db, telegram_poll

    await aa_db.connect()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    try:
        await telegram_poll.poll_forever(stop, delete_webhook=delete_webhook)
    except telegram_poll.WebhookSetError as e:
        sys.exit(str(e))
    finally:
        await aa_db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delete-webhook", action="store_true",
                        help="remove the bot's webhook first (only if nothing else serves this bot)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its URLs contain the bot token
    asyncio.run(_main(args.delete_webhook))
