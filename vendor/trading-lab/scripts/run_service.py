"""Run the trading service locally (the same code ai-digest hosts on Render), standalone.

Long-polls Telegram (no TRADING_PUBLIC_URL locally), schedules the hourly iteration child at :31 ET on
trading days, and serves /trading/health. Refuses to long-poll if a production webhook is registered.

Usage:
    python scripts/run_service.py [--port 8001]
    python -m lab.iteration --dry-run        # one iteration right now, always dry-run (any time of day)
"""

from __future__ import annotations

import argparse
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def main() -> int:
    import uvicorn
    from fastapi import FastAPI

    from lab import service

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(_app):
        await service.start()
        try:
            yield
        finally:
            await service.stop()

    host = FastAPI(lifespan=lifespan)
    host.mount(service.MOUNT_PATH, service.app)
    uvicorn.run(host, host="127.0.0.1", port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
