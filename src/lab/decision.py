"""Decision / OrderIntent dataclasses, the strict final_trade_decision parser, and level computation.

QuantHarness's Decision Maker returns JSON-ish text with `decision` (LONG|SHORT), `justification`,
`risk_reward_ratio` and `forecast_horizon`, and never any prices (verification.md V7). So:
- anything we cannot parse strictly becomes direction NONE (fail closed, raw kept);
- entry / stop / take-profit are computed here from the bars (operator rule, config.risk).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # numpy/pandas are imported lazily so the always-on ops service stays light
    import pandas as pd

Direction = Literal["LONG", "SHORT", "NONE"]

RR_MIN, RR_MAX = 1.2, 1.8  # range the QuantHarness prompt asks for


@dataclass
class Decision:
    ticker: str
    ts: datetime                  # close time of the last bar the agents saw (America/New_York)
    direction: Direction
    entry: float | None
    take_profit: float | None
    stop_loss: float | None
    risk_reward: float | None
    rationale: str
    model: str                    # which model(s) actually served the decision
    raw: str
    parse_ok: bool = False
    reports: dict = field(default_factory=dict)   # indicator / pattern / trend reports, for review


@dataclass
class ParsedDecision:
    direction: Direction
    risk_reward: float | None
    rationale: str
    forecast_horizon: str
    ok: bool
    error: str = ""


_FENCE = re.compile(r"```(?:json)?", re.IGNORECASE)
_TRAILING_COMMA = re.compile(r",\s*([}\]])")


def parse_final_decision(raw: str | None) -> ParsedDecision:
    """Strictly parse QuantHarness's final_trade_decision. Never raises."""

    def fail(error: str) -> ParsedDecision:
        return ParsedDecision("NONE", None, "", "", False, error)

    if not isinstance(raw, str) or not raw.strip():
        return fail("empty output")
    text = _FENCE.sub("", raw)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return fail("no JSON object found")
    blob = _TRAILING_COMMA.sub(r"\1", text[start : end + 1])
    try:
        data = json.loads(blob)
    except json.JSONDecodeError as exc:
        return fail(f"invalid JSON: {exc.msg}")
    if not isinstance(data, dict):
        return fail("JSON is not an object")

    direction = str(data.get("decision", "")).strip().upper()
    if direction not in ("LONG", "SHORT"):
        return fail(f"decision must be LONG or SHORT, got {data.get('decision')!r}")

    rr_raw = data.get("risk_reward_ratio")
    try:
        rr = float(str(rr_raw).strip())
    except (TypeError, ValueError):
        return fail(f"risk_reward_ratio not a number: {rr_raw!r}")
    if rr <= 0:
        return fail(f"risk_reward_ratio out of range: {rr_raw!r}")
    if rr != rr or rr in (float("inf"), float("-inf")):
        return fail(f"risk_reward_ratio out of range: {rr_raw!r}")
    rr = min(max(rr, RR_MIN), RR_MAX)

    rationale = str(data.get("justification", "")).strip()
    horizon = str(data.get("forecast_horizon", "")).strip()
    return ParsedDecision(direction, rr, rationale, horizon, True)  # type: ignore[arg-type]


def atr(bars: "pd.DataFrame", period: int) -> float | None:
    """Wilder ATR of the last bar; bars have lower-case high/low/close columns."""
    import numpy as np
    import pandas as pd

    if len(bars) < period + 1:
        return None
    high, low, close = bars["high"], bars["low"], bars["close"]
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1).iloc[1:]
    value = tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean().iloc[-1]
    return float(value) if np.isfinite(value) else None


def compute_long_levels(
    entry: float, bars: "pd.DataFrame", rr: float, *, atr_period: int, atr_mult: float, min_pct: float, max_pct: float
) -> tuple[float, float] | None:
    """Operator rule: stop = entry - atr_mult*ATR, distance clamped to [min_pct, max_pct] of entry;
    take_profit = entry + rr * (entry - stop). Prices rounded to cents. None if ATR unavailable."""
    a = atr(bars, atr_period)
    if a is None or entry <= 0:
        return None
    distance = min(max(atr_mult * a, min_pct * entry), max_pct * entry)
    stop = round(entry - distance, 2)
    take_profit = round(entry + rr * (entry - stop), 2)
    return stop, take_profit


def reanchor_long_levels(decision_entry: float, stop: float, rr: float, live_price: float) -> tuple[float, float, float]:
    """Keep the decision's stop distance and rr, but anchor to the live price at execution time.

    Bars close at :30 and the 10th ticker is decided ~10 minutes later, so the bar close can be stale;
    Alpaca also rejects brackets whose legs sit on the wrong side of the current price.
    Returns (entry, stop, take_profit), rounded to cents.
    """
    distance = decision_entry - stop
    new_stop = round(live_price - distance, 2)
    return round(live_price, 2), new_stop, round(live_price + rr * (live_price - new_stop), 2)


Action = Literal["BUY", "CLOSE", "HOLD", "NONE"]


@dataclass
class GuardResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class OrderIntent:
    ticker: str
    action: Action
    qty: int = 0
    entry: float | None = None
    stop: float | None = None
    take_profit: float | None = None
    reason: str = ""
    guard_results: list[GuardResult] = field(default_factory=list)
    final_action: str = ""          # action after guards: BUY | CLOSE | HOLD | NONE | REJECTED

    @property
    def rejected_by(self) -> list[str]:
        return [g.name for g in self.guard_results if not g.passed]


def map_decision(decision: Decision, position_qty: float) -> OrderIntent:
    """Long-only mapping (HANDOVER Section 7). Sizing and guards come after."""
    held = position_qty > 0
    t = decision.ticker
    if decision.direction == "LONG":
        if held:
            return OrderIntent(t, "HOLD", reason="LONG while already long")
        return OrderIntent(t, "BUY", entry=decision.entry, stop=decision.stop_loss,
                           take_profit=decision.take_profit, reason="LONG, no position")
    if decision.direction == "SHORT":
        if held:
            return OrderIntent(t, "CLOSE", qty=int(position_qty), reason="SHORT while long: close")
        return OrderIntent(t, "NONE", reason="SHORT with no position (long-only)")
    return OrderIntent(t, "HOLD" if held else "NONE", reason="no valid decision")
