"""Link the owner's WhatsApp as a companion device and store the session in Mongo.

    .venv/bin/python -m wa_scheduler.pair                      # QR: scan it in WhatsApp
    .venv/bin/python -m wa_scheduler.pair --phone 6591234567   # 8-char code instead of a QR
    APP_ENV=prod .venv/bin/python -m wa_scheduler.pair ...     # the session PRODUCTION uses

On the phone: WhatsApp > Settings > Linked devices > Link a device (for --phone, choose
"Link with phone number instead"). Run locally; the server only ever restores the result.
Refuses to replace an existing session unless --force (which also unlinks nothing on the phone —
remove the old "Scheduler" entry there by hand).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import tempfile
from pathlib import Path

import segno

from wa_scheduler import store
from wa_scheduler.config import settings

SYNC_SECONDS = 20


async def run(args) -> int:
    from wa_scheduler.client import Session, snapshot

    print(f"APP_ENV={settings.app_env} -> database {settings.mongo_db!r}")
    if store.session_exists() and not args.force:
        print("A session is already stored here. Use --force to replace it.")
        return 1

    workdir = Path(tempfile.mkdtemp(prefix="wa-pair-"))
    db_path = workdir / store.SESSION_FILENAME
    session = Session(db_path)
    png = Path(args.qr_png)

    def show_qr(data: bytes) -> None:
        if args.phone:
            return
        segno.make_qr(data).save(str(png), scale=8, border=4)
        segno.make_qr(data).terminal(compact=True)
        print(f"\nScan from Linked devices > Link a device. Also saved to {png} "
              "(refreshed every ~20s).\n", flush=True)

    session.on_qr = show_qr
    await session.connect()
    await asyncio.wait_for(session.qr_seen.wait(), 60)

    if args.phone:
        from neonize.utils.enum import ClientName, ClientType
        # Explicit browser: neonize otherwise derives it from DeviceProps.platformType, and
        # WhatsApp answers a non-browser type (DESKTOP) with a bare 400 bad-request.
        code = await asyncio.wait_for(session.client.PairPhone(
            args.phone.lstrip("+"), show_push_notification=True,
            client_type=ClientType.CHROME, client_name=ClientName.LINUX), 30)
        print(f"\nPairing code: {code}\n(Linked devices > Link a device > Link with phone number)\n",
              flush=True)

    await asyncio.wait_for(session.paired.wait(), 240)
    if session.pair_error:
        print(f"Pairing failed: {session.pair_error}")
        return 1
    # qr_seen fired before pairing (it's what told us the socket was ready); clear it or
    # wait_ready reads it as "unpaired" and the fresh login is thrown away (2026-10-20).
    session.qr_seen.clear()
    if (await session.wait_ready(60)) != "connected":
        print("Paired but never connected; not saving.")
        return 1
    print(f"Paired. Letting the initial sync settle for {SYNC_SECONDS}s...")
    await asyncio.sleep(SYNC_SECONDS)
    me = None
    try:
        me = (await session.client.get_me()).JID.User
    except Exception:
        pass
    await session.disconnect()

    if args.force:
        store.delete_session()
    store.save_session(snapshot(db_path, workdir / "upload.db"))
    store.update_session_state(paired_at=store.utcnow(), last_connected_at=store.utcnow(),
                               logged_out=False, connect_failures=0, account=me)
    print(f"Session saved to {settings.mongo_db}.session (account {me or 'unknown'}).")
    return 0


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--phone", help="your number with country code; prints a pairing code instead of a QR")
    p.add_argument("--force", action="store_true", help="replace an existing stored session")
    p.add_argument("--qr-png", default=os.path.join(tempfile.gettempdir(), "wa_pair_qr.png"))
    code = asyncio.run(run(p.parse_args()))
    os._exit(code)


if __name__ == "__main__":
    main()
