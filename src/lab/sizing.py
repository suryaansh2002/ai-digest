"""Position sizing (pure functions)."""

from __future__ import annotations

import math


def size_long(entry: float, stop: float, equity: float, cash: float, *, max_position_pct: float, max_risk_per_trade_pct: float) -> int:
    """Whole shares: min(position cap, cash, risk cap). 0 means don't trade.

    qty <= floor(min(max_position_pct * equity, cash) / entry)
    qty <= floor(max_risk_per_trade_pct * equity / (entry - stop))
    """
    if entry <= 0 or stop >= entry or equity <= 0:
        return 0
    by_value = math.floor(min(max_position_pct * equity, max(cash, 0.0)) / entry)
    by_risk = math.floor(max_risk_per_trade_pct * equity / (entry - stop))
    return max(0, min(by_value, by_risk))
