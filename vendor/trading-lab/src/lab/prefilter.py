"""No-LLM gate deciding whether a ticker is worth analyzing this hour."""

from __future__ import annotations

from typing import Any

import pandas as pd

from lab.decision import atr


def should_analyze(bars: pd.DataFrame, cfg: Any, *, has_position: bool) -> tuple[bool, str]:
    """(analyze?, reason). Always analyze held tickers: the LLM's SHORT is our exit signal."""
    if not getattr(cfg, "enabled", False):
        return True, "prefilter disabled"
    if has_position:
        return True, "position held"
    if len(bars) < 21:
        return True, "not enough bars to judge"
    last = bars.iloc[-1]
    a = atr(bars.iloc[:-1], 14)
    if a and (last["high"] - last["low"]) >= cfg.atr_mult * a:
        return True, "range >= atr_mult x ATR"
    avg_vol = bars["volume"].iloc[-21:-1].mean()
    if avg_vol and last["volume"] >= cfg.volume_mult * avg_vol:
        return True, "volume >= volume_mult x avg"
    return False, "no meaningful move"
