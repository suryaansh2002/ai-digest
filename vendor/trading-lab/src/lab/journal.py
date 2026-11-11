"""Append-only journal in MongoDB, shared by the trader (hourly child process) and the ops bot.

Lives in its own database on the Atlas cluster ai-digest already uses: `trading_lab` in production,
`trading_lab_dev` by default everywhere else (mirrors ai-digest's APP_ENV isolation), so a local run
can never write production state. Every document carries `ts` (tz-aware, America/New_York) and `day`
(NY trading date, "YYYY-MM-DD") so daily digests are simple equality queries.

Bar windows are embedded in their decision document (45 rows, a few KB), so any decision can be
replayed; chart PNGs are not stored because QuantHarness renders them deterministically from bars.
"""

from __future__ import annotations

import os
from dataclasses import asdict
from datetime import datetime
from typing import Any

from datetime import timedelta

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from lab.config import NY

DEFAULT_DB = "trading_lab_dev"
FINAL_ORDER_STATUSES = ["filled", "canceled", "expired", "rejected", "replaced", "done_for_day", "dry_run", "error", "already_flat"]


def now_ny() -> datetime:
    return datetime.now(NY)


def _day(ts: datetime) -> str:
    return f"{ts.astimezone(NY):%Y-%m-%d}"


def _id(doc_id: Any) -> str:
    return str(doc_id)


def connect(uri: str | None = None, db_name: str | None = None) -> Database:
    uri = uri or os.environ.get("TRADING_MONGO_URL", "").strip()
    if not uri:
        raise RuntimeError("TRADING_MONGO_URL is not set (see .env.example)")
    client = MongoClient(uri, tz_aware=True, tzinfo=NY, serverSelectionTimeoutMS=15000, appname="trading-lab")
    return client[db_name or os.environ.get("TRADING_MONGO_DB", "").strip() or DEFAULT_DB]


def peak_rss_mb() -> float:
    """This process's peak resident memory (Render's 512 MB limit kills the child with SIGKILL, leaving no trace)."""
    import resource
    import sys

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss      # KB on Linux, bytes on macOS
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


def release_memory() -> None:
    """Collect garbage and hand freed heap back to the OS (glibc); the child lives under a 512 MB container limit."""
    import ctypes
    import gc

    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass                                # not glibc (macOS dev machines): nothing to trim


class Journal:
    def __init__(self, db: Database):
        self.db = db
        self._ensure_indexes()

    @classmethod
    def from_env(cls) -> "Journal":
        return cls(connect())

    def _ensure_indexes(self) -> None:
        d = self.db
        d.decisions.create_index([("ticker", ASCENDING), ("ts", DESCENDING)])
        d.decisions.create_index([("day", ASCENDING)])
        d.intents.create_index([("day", ASCENDING)])
        d.orders.create_index([("alpaca_order_id", ASCENDING)])
        d.orders.create_index([("day", ASCENDING), ("ticker", ASCENDING)])
        d.llm_calls.create_index([("day", ASCENDING), ("provider", ASCENDING)])
        d.skips.create_index([("day", ASCENDING)])
        d.alerts.create_index([("sent_ts", ASCENDING)])
        d.alerts.create_index([("type", ASCENDING), ("ts", DESCENDING)])
        d.equity.create_index([("ts", DESCENDING)])

    def _insert(self, collection: str, **doc) -> str:
        ts = doc.setdefault("ts", now_ny())
        doc.setdefault("day", _day(ts))
        return _id(self.db[collection].insert_one(doc).inserted_id)

    # ------------------------------------------------------------ heartbeat / control
    def heartbeat(self, process: str) -> None:
        self.db.heartbeat.update_one({"_id": process}, {"$set": {"ts": now_ny()}}, upsert=True)

    def last_heartbeat(self, process: str) -> datetime | None:
        doc = self.db.heartbeat.find_one({"_id": process})
        return doc["ts"] if doc else None

    def control(self, key: str, default: str | None = None) -> str | None:
        doc = self.db.control.find_one({"_id": key})
        return doc["value"] if doc else default

    def is_paused(self) -> bool:
        return (self.control("paused", "false") or "false").lower() == "true"

    def set_control(self, key: str, value: str, by: str) -> None:
        self.db.control.update_one({"_id": key}, {"$set": {"value": value, "updated_ts": now_ny(), "updated_by": by}}, upsert=True)

    # ------------------------------------------------------------ iterations / skips
    def start_iteration(self, dry_run: bool) -> str:
        return self._insert("iterations", dry_run=dry_run, completed=False, tickers_analyzed=0, tickers_skipped=0)

    def finish_iteration(self, iteration_id: str, *, analyzed: int, skipped: int, duration_s: float, completed: bool, note: str = "") -> None:
        from bson import ObjectId

        self.db.iterations.update_one({"_id": ObjectId(iteration_id)}, {"$set": {
            "tickers_analyzed": analyzed, "tickers_skipped": skipped, "duration_s": round(duration_s, 1),
            "completed": completed, "note": note, "finished_ts": now_ny(), "peak_rss_mb": peak_rss_mb()}})

    def note_memory(self, iteration_id: str) -> None:
        """Record the child's peak memory so far; a round killed for memory still shows how far it got."""
        from bson import ObjectId

        self.db.iterations.update_one({"_id": ObjectId(iteration_id)}, {"$max": {"peak_rss_mb": peak_rss_mb()}})

    def last_ran_iteration(self) -> dict | None:
        """Last iteration that finished having analyzed at least one ticker (complete or cut by its deadline)."""
        return self.db.iterations.find_one({"finished_ts": {"$ne": None}, "tickers_analyzed": {"$gt": 0}},
                                         sort=[("ts", -1), ("_id", -1)])

    def last_iteration(self) -> dict | None:
        return self.db.iterations.find_one(sort=[("ts", DESCENDING)])

    def skip(self, iteration_id: str | None, ticker: str, reason: str) -> None:
        self._insert("skips", iteration_id=iteration_id, ticker=ticker, reason=reason)

    # ------------------------------------------------------------ decisions / intents / orders
    def record_decision(self, iteration_id: str | None, d: Any, *, latency_s: float, bars: Any = None) -> str:
        bar_rows = None
        if bars is not None and len(bars):
            bar_rows = [
                {"t": ts, "o": float(r["open"]), "h": float(r["high"]), "l": float(r["low"]), "c": float(r["close"]),
                 "v": float(r["volume"]), "end": r["bar_end"].to_pydatetime() if hasattr(r["bar_end"], "to_pydatetime") else r["bar_end"]}
                for ts, r in zip((t.to_pydatetime() for t in bars.index), bars.to_dict("records"))
            ]
        return self._insert(
            "decisions", iteration_id=iteration_id, ticker=d.ticker, bar_close_ts=d.ts, direction=d.direction,
            entry=d.entry, tp=d.take_profit, sl=d.stop_loss, rr=d.risk_reward, rationale=d.rationale, model=d.model,
            raw_output=d.raw, parse_ok=bool(d.parse_ok), reports=d.reports, latency_s=round(latency_s, 1), bars=bar_rows,
        )

    def unscored_decisions(self, ticker: str, before: datetime, lookback_days: int = 10) -> list[dict]:
        """LONG/SHORT calls on `ticker` whose bar closed before `before` and have no outcome yet."""
        return list(self.db.decisions.find(
            {"ticker": ticker, "direction": {"$in": ["LONG", "SHORT"]}, "outcome": None,
             "bar_close_ts": {"$lt": before, "$gte": before - timedelta(days=lookback_days)}},
            {"bar_close_ts": 1, "direction": 1}))

    def set_decision_outcome(self, decision_id: Any, outcome: dict) -> None:
        self.db.decisions.update_one({"_id": decision_id}, {"$set": {"outcome": outcome}})

    def hit_rate(self, day: str | None = None) -> dict[str, tuple[int, int]]:
        """{direction: (right, scored)} for scored calls (one day, or everything in the journal)."""
        match = {"outcome.hit": {"$ne": None}, **({"day": day} if day else {})}
        rows = self.db.decisions.aggregate([
            {"$match": match},
            {"$group": {"_id": "$direction", "n": {"$sum": 1}, "hit": {"$sum": {"$cond": ["$outcome.hit", 1, 0]}}}},
        ])
        return {r["_id"]: (r["hit"], r["n"]) for r in rows}

    def llm_spend(self, since_day: str) -> float:
        rows = list(self.db.llm_calls.aggregate([{"$match": {"day": {"$gte": since_day}}},
                                                 {"$group": {"_id": None, "usd": {"$sum": "$usd"}}}]))
        return float(rows[0]["usd"] or 0) if rows else 0.0

    def record_llm_calls(self, decision_id: str | None, records: list) -> None:
        docs = []
        for r in records:
            docs.append({"decision_id": decision_id, "ts": r.ts, "day": _day(r.ts), "provider": r.provider, "model": r.model,
                         "in_tok": r.in_tok, "out_tok": r.out_tok, "images": r.images, "usd": r.usd,
                         "latency_ms": r.latency_ms, "status": r.status, "error": r.error, "tool_calls": r.tool_calls})
        if docs:
            self.db.llm_calls.insert_many(docs)

    def record_intent(self, decision_id: str | None, i: Any) -> str:
        return self._insert(
            "intents", decision_id=decision_id, ticker=i.ticker, action=i.action, qty=i.qty, entry=i.entry, stop=i.stop,
            take_profit=i.take_profit, reason=i.reason, guard_results=[asdict(g) for g in i.guard_results],
            final_action=i.final_action,
        )

    def record_order(self, intent_id: str | None, **fields) -> str:
        return self._insert("orders", intent_id=intent_id, **fields)

    def update_order(self, alpaca_order_id: str, **fields) -> None:
        self.db.orders.update_one({"alpaca_order_id": alpaca_order_id}, {"$set": fields})

    def open_journal_orders(self) -> list[dict]:
        return list(self.db.orders.find({"alpaca_order_id": {"$ne": None}, "status": {"$nin": FINAL_ORDER_STATUSES}}))

    def orders_today(self, day: str) -> dict[str, int]:
        rows = self.db.orders.aggregate([
            {"$match": {"day": day, "status": {"$nin": ["error", "already_flat"]}}},
            {"$group": {"_id": "$ticker", "n": {"$sum": 1}}},
        ])
        return {r["_id"]: r["n"] for r in rows}

    # ------------------------------------------------------------ equity / alerts
    def record_equity(self, *, equity: float, cash: float, gross_exposure: float, positions: dict) -> None:
        self._insert("equity", equity=equity, cash=cash, gross_exposure=gross_exposure, positions=positions)

    def enqueue_alert(self, severity: str, type_: str, message: str) -> str:
        return self._insert("alerts", severity=severity, type=type_, message=message, sent_ts=None)

    def last_alert_ts(self, type_: str) -> datetime | None:
        doc = self.db.alerts.find_one({"type": type_}, sort=[("ts", DESCENDING)])
        return doc["ts"] if doc else None

    def claim_pending_alert(self, owner: str, stale_after_s: int = 120) -> dict | None:
        """Atomically claim the oldest unsent alert. During a Render deploy two instances overlap and both
        run the sender; claiming first means each alert is sent once. Claims older than stale_after_s
        (sender died mid-send) can be re-claimed."""
        now = now_ny()
        return self.db.alerts.find_one_and_update(
            {"sent_ts": None, "$or": [{"claimed_by": None}, {"claim_ts": {"$lt": now - timedelta(seconds=stale_after_s)}}]},
            {"$set": {"claimed_by": owner, "claim_ts": now}},
            sort=[("ts", ASCENDING)], return_document=ReturnDocument.AFTER,
        )

    def release_alert(self, alert_id: Any) -> None:
        from bson import ObjectId

        oid = alert_id if isinstance(alert_id, ObjectId) else ObjectId(str(alert_id))
        self.db.alerts.update_one({"_id": oid}, {"$set": {"claimed_by": None}})

    # ------------------------------------------------------------ locks (lease)
    def acquire_lock(self, name: str, owner: str, ttl_s: int) -> bool:
        """Lease lock: free, expired or already ours -> take it. Lets only one of two overlapping instances
        (Render deploy) run an iteration."""
        now = now_ny()
        try:
            doc = self.db.locks.find_one_and_update(
                {"_id": name, "$or": [{"expires": {"$lt": now}}, {"owner": owner}]},
                {"$set": {"owner": owner, "expires": now + timedelta(seconds=ttl_s), "acquired": now}},
                upsert=True, return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:          # exists, unexpired, someone else's
            return False
        return bool(doc) and doc.get("owner") == owner

    def release_lock(self, name: str, owner: str) -> None:
        self.db.locks.delete_one({"_id": name, "owner": owner})

    def pending_alerts(self) -> list[dict]:
        return list(self.db.alerts.find({"sent_ts": None}).sort("ts", ASCENDING))

    def mark_alert_sent(self, alert_id: Any) -> None:
        from bson import ObjectId

        oid = alert_id if isinstance(alert_id, ObjectId) else ObjectId(str(alert_id))
        self.db.alerts.update_one({"_id": oid}, {"$set": {"sent_ts": now_ny()}})
