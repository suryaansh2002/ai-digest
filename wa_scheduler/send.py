"""Sender child: ``python -m wa_scheduler.send [--keepalive]``.

Started by main.py's poll loop when a message is due (or the keepalive is stale). Restores the
session from Mongo, connects, sends everything due, saves the session back, exits. Runs in its
own process so the Go runtime's memory and any FFI crash never reach the shared server.

Exit codes: 0 ok / nothing to do, 1 session problem, 2 crashed.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

from wa_scheduler import store
from wa_scheduler.config import settings
from wa_scheduler.notify import notify

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("wa-scheduler")

CONNECT_TIMEOUT = 60
SEND_TIMEOUT = 60


def _who(doc: dict) -> str:
    return f"{doc['label']} (+{doc['to']})" if doc.get("label") else f"+{doc['to']}"


def _preview(text: str) -> str:
    return text if len(text) <= 120 else text[:117] + "..."


def _fail_all_due(reason: str) -> int:
    n = 0
    while doc := store.claim_next_due():
        store.mark_failed(doc["_id"], reason)
        n += 1
    return n


async def _send_one(session, doc: dict) -> None:
    client = session.client
    # Resolve through WhatsApp rather than building a JID by hand: it catches numbers that
    # aren't on WhatsApp (which would otherwise "send" into the void) and normalizes the JID.
    [res] = await asyncio.wait_for(client.is_on_whatsapp("+" + doc["to"]), SEND_TIMEOUT)
    if not res.IsIn:
        raise RuntimeError(f"+{doc['to']} is not on WhatsApp")
    resp = await asyncio.wait_for(client.send_message(res.JID, doc["text"]), SEND_TIMEOUT)
    store.mark_sent(doc["_id"], resp.ID)
    log.info("[wa] sent %s to %s (wa id %s)", doc["_id"], doc["to"], resp.ID)
    notify(f"✅ WhatsApp sent to {_who(doc)}:\n{_preview(doc['text'])}")


async def run(keepalive: bool) -> int:
    from wa_scheduler.client import Session, snapshot  # loads the Go runtime: child only

    if not keepalive and not store.has_due():
        return 0
    owner = f"{socket.gethostname()}:{os.getpid()}"
    if not store.acquire_sender_lock(owner, timedelta(seconds=settings.child_timeout_seconds + 60)):
        log.info("[wa] another sender holds the lock; leaving it to them")
        return 0
    try:
        workdir = Path(tempfile.mkdtemp(prefix="wa-"))
        db_path = workdir / store.SESSION_FILENAME
        if not store.load_session(db_path):
            n = _fail_all_due("WhatsApp is not paired")
            if n:
                notify(f"❌ {n} WhatsApp message(s) not sent: no paired session. "
                       f"Run `python -m wa_scheduler.pair` (APP_ENV={settings.app_env}).")
            return 1

        session = Session(db_path)
        await session.connect()
        outcome = await session.wait_ready(CONNECT_TIMEOUT)
        if outcome in ("logged_out", "unpaired"):
            reason = session.logout_reason or "the stored session is no longer valid"
            store.update_session_state(logged_out=True, logged_out_at=store.utcnow(), logout_reason=reason)
            n = _fail_all_due(f"WhatsApp session dead: {reason}")
            notify(f"❌ WhatsApp linked device is gone ({reason}). {n} due message(s) failed. "
                   f"Re-pair with `python -m wa_scheduler.pair --force`.")
            await session.disconnect()
            return 1
        if outcome == "timeout":
            st = store.session_state()
            failures = st.get("connect_failures", 0) + 1
            store.update_session_state(connect_failures=failures)
            if failures in (1, 10):  # don't page every 30s poll; due messages stay pending
                notify(f"⚠️ WhatsApp didn't connect within {CONNECT_TIMEOUT}s "
                       f"(attempt {failures}); will keep retrying until messages go stale.")
            await session.disconnect()
            return 1

        store.update_session_state(last_connected_at=store.utcnow(), logged_out=False, connect_failures=0)
        try:
            while doc := store.claim_next_due():
                try:
                    await _send_one(session, doc)
                except Exception as e:
                    log.exception("[wa] send failed for %s", doc["_id"])
                    store.mark_failed(doc["_id"], f"{type(e).__name__}: {e}")
                    notify(f"❌ WhatsApp to {_who(doc)} FAILED: {type(e).__name__}: {e}\n"
                           f"{_preview(doc['text'])}")
            # Let delivery receipts and Signal session updates land in the store before
            # snapshotting it — the next run starts from this copy.
            await asyncio.sleep(5)
        finally:
            await session.disconnect()
            store.save_session(snapshot(db_path, workdir / "upload.db"))
        return 0
    finally:
        store.release_sender_lock(owner)


def main() -> None:
    keepalive = "--keepalive" in sys.argv[1:]
    try:
        code = asyncio.run(run(keepalive))
    except Exception:
        log.exception("[wa] sender crashed")
        code = 2
    sys.stdout.flush()
    sys.stderr.flush()
    # os._exit, not sys.exit: whatsmeow's Go threads can keep interpreter shutdown waiting.
    os._exit(code)


if __name__ == "__main__":
    main()
