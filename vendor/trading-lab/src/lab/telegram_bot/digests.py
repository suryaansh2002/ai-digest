"""Data gathering (journal + Alpaca, read-only) and text formatting for digests and commands.

`Ops` does the I/O; the format_* functions are pure so they can be unit-tested. Plain text only
(no Markdown) so tickers/rationales never break message parsing. Never includes secrets or config.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from lab.config import NY
from lab.telegram_bot.monitor import Session


# ------------------------------------------------------------------------------------------ helpers
def money(x: float | None, signed: bool = False) -> str:
    if x is None:
        return "n/a"
    return f"{'+' if signed and x >= 0 else ('-' if x < 0 else '')}${abs(x):,.2f}"


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2%}"


def both_times(dt: datetime, operator_tz: str) -> str:
    return f"{dt.astimezone(NY):%H:%M} ET / {dt.astimezone(ZoneInfo(operator_tz)):%H:%M} {_tz_abbrev(operator_tz)}"


def _tz_abbrev(tz: str) -> str:
    return {"Asia/Singapore": "SGT"}.get(tz, tz.split("/")[-1])


_CALENDAR: dict[date, Session | None] = {}
_calendar_client: list = []


def set_calendar_client(rest_client: Any) -> None:
    """Calendar source for the always-on service: Alpaca's /v2/calendar (includes early closes).
    Avoids pandas/pandas-market-calendars in the long-lived process."""
    _calendar_client[:] = [rest_client]
    _CALENDAR.clear()


def _load_calendar(start: date, end: date) -> None:
    if _calendar_client:
        got = {}
        for r in _calendar_client[0].calendar(start, end):   # AlpacaPaperRest: {"date","open","close"} in ET
            d = date.fromisoformat(r["date"])
            o = datetime.fromisoformat(f"{r['date']}T{r['open']}").replace(tzinfo=NY)
            c = datetime.fromisoformat(f"{r['date']}T{r['close']}").replace(tzinfo=NY)
            got[d] = Session(d, o, c)
    else:  # local/tests: exchange calendar (needs pandas)
        from lab.qh_adapter import session_schedule

        sched = session_schedule(datetime(start.year, start.month, start.day, tzinfo=NY), datetime(end.year, end.month, end.day, tzinfo=NY))
        got = {ts.date(): Session(ts.date(), row["market_open"].to_pydatetime(), row["market_close"].to_pydatetime())
               for ts, row in sched.iterrows()}
    d = start
    while d <= end:
        _CALENDAR[d] = got.get(d)
        d += timedelta(days=1)


def market_session(day: date) -> Session | None:
    if day not in _CALENDAR:
        _load_calendar(day - timedelta(days=3), day + timedelta(days=14))
    return _CALENDAR.get(day)


def next_session(now: datetime) -> Session | None:
    for i in range(0, 10):
        s = market_session((now + timedelta(days=i)).date())
        if s and s.close > now:
            return s
    return None


# ------------------------------------------------------------------------------------------ data
class Ops:
    """Read-only view over the journal and the Alpaca paper account (plus /flatten via broker)."""

    def __init__(self, cfg: Any, journal: Any, broker: Any):
        self.cfg, self.journal, self.broker = cfg, journal, broker

    # ---- account (AlpacaPaperRest via broker.rest)
    @property
    def rest(self):
        return self.broker.rest

    def account(self) -> dict:
        a = self.rest.account()
        equity = float(a["equity"])
        last = float(a.get("last_equity") or equity)
        return {"equity": equity, "cash": float(a["cash"]), "last_equity": last, "day_pnl": equity - last,
                "day_pct": equity / last - 1 if last else None}

    def positions(self) -> list[dict]:
        return self.broker.position_details()

    def open_orders(self) -> list[dict]:
        """Open orders plus held bracket stop legs (Alpaca's open-order list leaves those out)."""
        orders = {o["id"]: o for o in self.rest.open_orders()}
        try:
            for leg in self.rest.exit_legs():
                orders.setdefault(leg["id"], leg)
        except Exception:
            pass
        return [{"ticker": o["symbol"], "side": o["side"], "qty": float(o.get("qty") or 0), "type": o["type"],
                 "limit": float(o["limit_price"]) if o.get("limit_price") else None,
                 "stop": float(o["stop_price"]) if o.get("stop_price") else None}
                for o in sorted(orders.values(), key=lambda o: (o["symbol"], o["type"]))]

    def stop_levels(self) -> dict[str, float]:
        return {o["ticker"]: o["stop"] for o in self.open_orders() if o["side"] == "sell" and o["stop"]}

    def equity_change(self, days: int | None) -> tuple[float | None, float | None]:
        """(equity change $, %) over the period; days=None means since the run's starting equity."""
        a = self.account()
        if days is None:
            start_equity = float(self.cfg.run.start_equity)
            return a["equity"] - start_equity, a["equity"] / start_equity - 1
        values = [v for v in (self.rest.portfolio_history(f"{days + 1}D").get("equity") or []) if v]
        if not values:
            return None, None
        return a["equity"] - values[0], a["equity"] / values[0] - 1

    def spy_return(self, since: date | None) -> float | None:
        """SPY return from the close before `since` (None = today) to the latest daily close (SIP, >=16 min old)."""
        from lab.alpaca_rest import parse_ts

        now = datetime.now(NY)
        start = (since or now.date()) - timedelta(days=10)
        try:
            bars = self.rest.daily_bars("SPY", datetime(start.year, start.month, start.day, tzinfo=NY), now - timedelta(minutes=16))
        except Exception:
            return None
        series = [(parse_ts(b["t"]).date(), float(b["c"])) for b in bars]
        base_day = since or now.date()
        before = [c for d, c in series if d < base_day]
        if not series or not before:
            return None
        return series[-1][1] / before[-1] - 1

    # ---- journal (Mongo)
    def trades(self, day: str) -> list[dict]:
        out = []
        for o in self.journal.db.orders.find({"day": day, "status": {"$ne": "error"}}).sort("ts", 1):
            intent = self._by_id("intents", o.get("intent_id")) or {}
            decision = self._by_id("decisions", intent.get("decision_id")) or {}
            out.append({"ticker": o["ticker"], "side": o["side"], "qty": o["qty"], "status": o.get("status"),
                        "avg_fill_price": o.get("avg_fill_price"), "dry_run": o.get("dry_run"),
                        "entry": intent.get("entry"), "rationale": decision.get("rationale")})
        return out

    def _by_id(self, collection: str, doc_id: Any) -> dict | None:
        from bson import ObjectId
        from bson.errors import InvalidId

        try:
            return self.journal.db[collection].find_one({"_id": ObjectId(str(doc_id))}) if doc_id else None
        except InvalidId:
            return None

    def decision_breakdown(self, day: str) -> dict:
        db = self.journal.db
        directions = Counter(d["direction"] for d in db.decisions.find({"day": day}, {"direction": 1}))
        skips = Counter(s["reason"].split(":")[0] for s in db.skips.find({"day": day}, {"reason": 1}))
        guards = Counter()
        for i in db.intents.find({"day": day, "final_action": "REJECTED"}, {"guard_results": 1}):
            guards.update(g["name"] for g in i["guard_results"] if not g["passed"])
        return {"directions": dict(directions), "skips": dict(skips), "guards": dict(guards)}

    def hit_rates(self, day: str) -> tuple[dict, dict]:
        return self.journal.hit_rate(day), self.journal.hit_rate()

    def upcoming_earnings(self, today: date, tickers: list[str], days: int = 14) -> list:
        """Reports in the next `days` for these tickers, from the trader's cached calendar (no API call)."""
        from lab.earnings import CACHE_ID, EarningsCalendar

        try:
            doc = self.journal.db.cache.find_one({"_id": CACHE_ID})
            cal = EarningsCalendar(doc["rows"] if doc else [])
        except Exception:
            return []
        reports = [cal.next_report(t, today) for t in dict.fromkeys(tickers)]
        return sorted((r for r in reports if r and (r.date - today).days <= days), key=lambda r: r.date)

    def llm_usage(self, since_day: str) -> dict:
        rows = self.journal.db.llm_calls.aggregate([
            {"$match": {"day": {"$gte": since_day}}},
            {"$group": {"_id": "$provider", "n": {"$sum": 1}, "errors": {"$sum": {"$cond": [{"$ne": ["$status", "ok"]}, 1, 0]}},
                        "tin": {"$sum": "$in_tok"}, "tout": {"$sum": "$out_tok"}, "usd": {"$sum": "$usd"}}},
        ])
        return {r["_id"]: r for r in rows}

    def provider_headroom(self, day: str) -> list[dict]:
        used = {k: v["n"] for k, v in self.llm_usage(day).items()}
        return [{"name": p.name, "model": p.model, "used": used.get(p.name, 0), "limit": int(getattr(p, "rpd_limit", 0) or 0)}
                for p in self.cfg.llm.providers]

    def last_decisions(self, ticker: str | None, limit: int = 5) -> list[dict]:
        query = {"ticker": ticker.upper()} if ticker else {}
        return list(self.journal.db.decisions.find(query, {"bars": 0, "reports": 0}).sort("ts", -1).limit(limit))

    def last_iteration(self) -> dict | None:
        return self.journal.last_iteration()

    def shadow_list(self) -> list[str]:
        latest = self.journal.db.shadow_watchlist.find_one(sort=[("date", -1)])
        if not latest:
            return []
        return [r["ticker"] for r in self.journal.db.shadow_watchlist.find({"date": latest["date"]}).sort("rank", 1)]

    def alerts_today(self, day: str) -> Counter:
        return Counter(a["type"] for a in self.journal.db.alerts.find({"day": day}, {"type": 1}))


# ------------------------------------------------------------------------------------------ formatting
def dry_tag(dry_run: bool) -> str:
    return " [DRY RUN]" if dry_run else ""


def format_positions(positions: list[dict], stops: dict[str, float] | None = None) -> str:
    if not positions:
        return "No open positions."
    stops = stops or {}
    lines = []
    for p in positions:
        stop = f"  stop {stops[p['ticker']]:.2f}" if p["ticker"] in stops else ""
        lines.append(f"{p['ticker']:5s} {p['qty']:g} @ {p['avg_entry']:.2f} -> {p['price']:.2f}  {money(p['unrealized_pl'], True)}{stop}")
    return "\n".join(lines)


def format_hit_rate(rates: dict) -> str:
    parts = [f"{k} {h}/{n} ({h / n:.0%})" for k, (h, n) in sorted(rates.items()) if n]
    return ", ".join(parts) or "none scored yet"


def format_headroom(headroom: list[dict]) -> str:
    return "\n".join(
        f"  {h['name']}: {h['used']} used" + (f" / {h['limit']} per day" if h["limit"] else " (no daily cap known)")
        for h in headroom
    )


def format_earnings(reports: list, block_sessions: int = 2) -> str:
    from lab.earnings import prev_weekday

    lines = []
    for r in reports:
        first_block = r.event_session
        for _ in range(max(block_sessions - 1, 0)):
            first_block = prev_weekday(first_block)
        lines.append(f"  {r.ticker} {r.date:%a %d %b} {r.when or 'time n/a'}: no entries from {first_block:%a %d %b}, "
                     f"held shares sold {r.event_session:%a %d %b}")
    return "\n".join(lines) or "  none in the next 14 days"


def format_pre_open(*, session: Session, acct: dict, positions: list[dict], watchlist: list[str], shadow: list[str],
                    headroom: list[dict], paused: bool, dry_run: bool, operator_tz: str, earnings: str | None = None) -> str:
    lines = [
        f"Pre-open digest - {session.day:%a %d %b}{dry_tag(dry_run)}",
        f"Open {both_times(session.open, operator_tz)}, close {both_times(session.close, operator_tz)}"
        + ("  (EARLY CLOSE)" if session.early_close else ""),
        f"State: {'PAUSED' if paused else 'active'}",
        f"Equity {money(acct['equity'])}  Cash {money(acct['cash'])}",
        "",
        "Positions (overnight P&L):",
        format_positions(positions),
        "",
        f"Watchlist: {' '.join(watchlist)}",
        f"Shadow list: {' '.join(shadow) if shadow else 'not available yet (Phase 8)'}",
        *(["Earnings ahead:", earnings] if earnings else []),
        "",
        "LLM headroom today:",
        format_headroom(headroom),
    ]
    return "\n".join(lines)


def format_post_close(*, session: Session, acct: dict, spy_today: float | None, run: tuple, spy_run: float | None,
                      trades: list[dict], positions: list[dict], breakdown: dict, usage_today: dict, usage_mtd: dict,
                      alerts: Counter, dry_run: bool, hit_today: dict | None = None, hit_all: dict | None = None) -> str:
    def counts(d: dict) -> str:
        return ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda kv: -kv[1])) or "none"

    calls_today = sum(v["n"] for v in usage_today.values())
    errors_today = sum(v["errors"] or 0 for v in usage_today.values())
    lines = [
        f"Post-close digest - {session.day:%a %d %b}{dry_tag(dry_run)}" + ("  (early close)" if session.early_close else ""),
        f"Day P&L {money(acct['day_pnl'], True)} ({pct(acct['day_pct'])})  |  SPY {pct(spy_today)}",
        f"Run to date {money(run[0], True)} ({pct(run[1])})  |  SPY {pct(spy_run)}",
        f"Equity {money(acct['equity'])}  Cash {money(acct['cash'])}",
        "",
        f"Trades ({len(trades)}):",
    ]
    if session.early_close:
        lines[-1:] = [f"Trades: {len(trades)}"]
    else:
        for t in trades:
            price = t["avg_fill_price"] or t["entry"]
            tag = " (dry)" if t["dry_run"] else ""
            why = (t["rationale"] or "").replace("\n", " ")[:90]
            lines.append(f"  {t['side'].upper()} {t['ticker']} x{t['qty']:g} @ {price if price else 'mkt'}{tag} - {why}")
        if not trades:
            lines.append("  none")
    lines += [
        "",
        "Carried overnight:",
        format_positions(positions),
        "",
        f"Decisions: {counts(breakdown['directions'])}",
        f"Skipped: {counts(breakdown['skips'])}",
        f"Guard rejections: {counts(breakdown['guards'])}",
        f"Calls right on the next bar - today (scored so far): {format_hit_rate(hit_today or {})}",
        f"  to date: {format_hit_rate(hit_all or {})}",
        "",
        f"LLM today: {calls_today} calls ({counts({k: v['n'] for k, v in usage_today.items()})}), errors {errors_today}, "
        f"${sum(v['usd'] or 0 for v in usage_today.values()):.2f}; MTD ${sum(v['usd'] or 0 for v in usage_mtd.values()):.2f}",
        f"Alerts today: {counts(dict(alerts))}",
    ]
    return "\n".join(lines)
