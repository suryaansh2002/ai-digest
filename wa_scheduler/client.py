"""The neonize (whatsmeow) side, shared by send.py and pair.py. Import ONLY from child
processes / local scripts — never from main.py: it loads a Go runtime into the process."""
from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from neonize.aioze.client import NewAClient
from neonize.events import ConnectedEv, LoggedOutEv, PairStatusEv, StreamReplacedEv
from neonize.proto.waCompanionReg.WAWebProtobufsCompanionReg_pb2 import DeviceProps

# What the phone shows under Settings > Linked devices. requireFullSync=False: we never read
# chats, so don't pull the account's message history onto the server.
DEVICE_PROPS = DeviceProps(os="Scheduler", platformType=DeviceProps.DESKTOP, requireFullSync=False)


class Session:
    """A client plus the events the callers wait on."""

    def __init__(self, db_path: Path):
        self.client = NewAClient(str(db_path), props=DEVICE_PROPS)
        self.connected = asyncio.Event()
        self.logged_out = asyncio.Event()
        self.paired = asyncio.Event()
        self.qr_seen = asyncio.Event()
        self.qr_data: bytes | None = None
        self.on_qr = None  # pair.py re-renders on each rotation
        self.pair_error: str | None = None
        self.logout_reason: str = ""

        @self.client.event(ConnectedEv)
        async def _on_connected(_c, _ev):
            self.connected.set()

        @self.client.event(LoggedOutEv)
        async def _on_logged_out(_c, ev):
            self.logout_reason = f"logged out (reason={ev.Reason})"
            self.logged_out.set()

        @self.client.event(StreamReplacedEv)
        async def _on_replaced(_c, _ev):
            self.logout_reason = "another connection replaced this one"
            self.logged_out.set()

        @self.client.event(PairStatusEv)
        async def _on_pair(_c, ev):
            if ev.Error:
                self.pair_error = ev.Error
            self.paired.set()

        @self.client.event.qr
        async def _on_qr(_c, data: bytes):
            # A QR is only ever offered when the store holds NO valid login.
            self.qr_data = data
            self.qr_seen.set()
            if self.on_qr:
                self.on_qr(data)

    async def connect(self) -> None:
        await self.client.connect()

    async def wait_ready(self, timeout: float) -> str:
        """'connected' | 'logged_out' | 'unpaired' | 'timeout'."""
        waits = {
            "connected": asyncio.create_task(self.connected.wait()),
            "logged_out": asyncio.create_task(self.logged_out.wait()),
            "unpaired": asyncio.create_task(self.qr_seen.wait()),
        }
        done, pending = await asyncio.wait(waits.values(), timeout=timeout,
                                           return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        for name, task in waits.items():
            if task in done:
                return name
        return "timeout"

    async def disconnect(self) -> None:
        try:
            await asyncio.wait_for(self.client.disconnect(), 15)
        except Exception:
            pass


def snapshot(db_path: Path, dest: Path) -> Path:
    """Consistent copy of the live SQLite store (folds in any WAL) for upload."""
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest
