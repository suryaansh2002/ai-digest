"""Deterministic risk guards (pure functions). The LLM cannot bypass any of these.

`apply()` runs every applicable guard and records each result on the intent, so the journal shows
exactly why something was or wasn't traded. Exits (CLOSE) are deliberately subject to fewer guards
than entries: a loss limit or order cap must never trap us in a position.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from lab.decision import GuardResult, OrderIntent


@dataclass(frozen=True)
class AccountSnapshot:
    now: datetime                                   # America/New_York
    equity: float
    cash: float
    start_of_day_equity: float
    positions: dict[str, float] = field(default_factory=dict)        # ticker -> qty (long > 0)
    market_values: dict[str, float] = field(default_factory=dict)    # ticker -> market value
    pending_orders: frozenset[str] = frozenset()    # tickers with a working entry/close (not bracket exit legs)
    orders_today: dict[str, int] = field(default_factory=dict)       # ticker -> orders submitted today
    market_open: bool = True

    @property
    def gross_exposure(self) -> float:
        return sum(abs(v) for v in self.market_values.values())

    @property
    def open_positions(self) -> int:
        return sum(1 for q in self.positions.values() if q)

    @property
    def daily_pnl_pct(self) -> float:
        return self.equity / self.start_of_day_equity - 1 if self.start_of_day_equity else 0.0


def _g(name: str, passed: bool, detail: str = "") -> GuardResult:
    return GuardResult(name, bool(passed), detail)


def apply(intent: OrderIntent, acct: AccountSnapshot, risk: Any, *, last_bar_end: datetime | None, expected_bar_end: datetime | None,
          earnings_block: str | None = None) -> OrderIntent:
    """Return a copy of the intent with guard_results and final_action filled in."""
    results: list[GuardResult] = []
    t = intent.ticker

    if intent.action in ("HOLD", "NONE"):
        return replace(intent, guard_results=[], final_action=intent.action)

    # --- guards for every order
    results.append(_g("market_hours", acct.market_open, "regular session only"))
    # Stale = the newest bar we have is older than the newest session bar that should exist by now
    # (calendar-aware, so the 09:31 iteration and Mondays aren't flagged).
    if last_bar_end is None:
        results.append(_g("stale_data", False, "no bars"))
    else:
        fresh = expected_bar_end is None or last_bar_end >= expected_bar_end
        results.append(_g("stale_data", fresh, f"latest bar ended {last_bar_end:%m-%d %H:%M}, expected {expected_bar_end:%m-%d %H:%M}" if expected_bar_end else ""))
    results.append(_g("duplicate_order", t not in acct.pending_orders, "working entry/close order exists" if t in acct.pending_orders else ""))

    if intent.action == "CLOSE":
        # Long-only: a sell may only reduce an existing long, never go below zero.
        held = acct.positions.get(t, 0)
        results.append(_g("long_only", 0 < intent.qty <= held, f"close {intent.qty} of {held} held"))

    elif intent.action == "BUY":
        entry, stop, tp, qty = intent.entry, intent.stop, intent.take_profit, intent.qty
        results.append(_g("has_levels", entry is not None and stop is not None and tp is not None, "entry/stop/tp required"))
        if entry and stop and tp:
            dist = (entry - stop) / entry
            results.append(_g("stop_sanity", stop < entry and risk.stop_min_pct - 1e-9 <= dist <= risk.stop_max_pct + 1e-9,
                              f"stop {dist:.2%} below entry"))
            results.append(_g("take_profit_sanity", tp > entry, f"tp {tp} vs entry {entry}"))
            value = qty * entry
            results.append(_g("min_qty", qty >= 1, f"qty {qty}"))
            results.append(_g("max_position_size", value <= risk.max_position_pct * acct.equity + 0.01,
                              f"${value:,.0f} vs {risk.max_position_pct:.0%} of ${acct.equity:,.0f}"))
            results.append(_g("cash", value <= acct.cash + 0.01, f"${value:,.0f} vs cash ${acct.cash:,.0f}"))
            results.append(_g("max_gross_exposure", acct.gross_exposure + value <= risk.max_gross_exposure_pct * acct.equity + 0.01,
                              f"${acct.gross_exposure + value:,.0f} vs {risk.max_gross_exposure_pct:.0%}"))
            results.append(_g("max_risk_per_trade", qty * (entry - stop) <= risk.max_risk_per_trade_pct * acct.equity + 0.01,
                              f"${qty * (entry - stop):,.0f} at risk"))
        results.append(_g("max_open_positions", acct.open_positions < risk.max_open_positions,
                          f"{acct.open_positions} open"))
        results.append(_g("daily_loss_limit", acct.daily_pnl_pct > -risk.daily_loss_limit_pct,
                          f"day P&L {acct.daily_pnl_pct:.2%}"))
        results.append(_g("max_orders_per_ticker_per_day", acct.orders_today.get(t, 0) < risk.max_orders_per_ticker_per_day,
                          f"{acct.orders_today.get(t, 0)} today"))
        results.append(_g("not_already_long", acct.positions.get(t, 0) <= 0, "position exists"))
        results.append(_g("earnings_window", earnings_block is None, earnings_block or ""))

    final = intent.action if all(g.passed for g in results) else "REJECTED"
    return replace(intent, guard_results=results, final_action=final)


def daily_loss_limit_hit(acct: AccountSnapshot, risk: Any) -> bool:
    return acct.daily_pnl_pct <= -risk.daily_loss_limit_pct
