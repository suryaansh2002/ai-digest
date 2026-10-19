import numpy as np
import pandas as pd
import pytest

from lab.decision import atr, compute_long_levels, parse_final_decision

# Exactly the shape QuantHarness's prompt asks for: fenced, trailing comma, rr as a string.
QH_STYLE = """```
{
"forecast_horizon": "Predicting next 3 candlesticks (1 hour)",
"decision": "LONG",
"justification": "MACD crossover with RSI recovering from 35.",
"risk_reward_ratio": "1.5",
}
```"""


def test_parses_quantharness_style_output():
    p = parse_final_decision(QH_STYLE)
    assert p.ok and p.direction == "LONG" and p.risk_reward == 1.5
    assert p.rationale.startswith("MACD") and "1 hour" in p.forecast_horizon


@pytest.mark.parametrize("decision", ["short", " Short ", "SHORT"])
def test_direction_case_insensitive(decision):
    p = parse_final_decision(f'{{"decision": "{decision}", "risk_reward_ratio": 1.3}}')
    assert p.ok and p.direction == "SHORT"


@pytest.mark.parametrize("rr, expected", [("2.5", 1.8), (1.0, 1.2), ("1.45", 1.45)])
def test_rr_clamped_to_prompt_range(rr, expected):
    p = parse_final_decision(f'{{"decision": "LONG", "risk_reward_ratio": "{rr}"}}')
    assert p.ok and p.risk_reward == pytest.approx(expected)


def test_prose_around_json_is_ignored():
    p = parse_final_decision('Sure! Here is my call:\n{"decision": "LONG", "risk_reward_ratio": 1.4}\nGood luck.')
    assert p.ok and p.direction == "LONG"


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "   ",
        "LONG",                                                      # no JSON at all
        '{"decision": "LONG", "risk_reward_ratio": ',                 # truncated
        '{"decision": "HOLD", "risk_reward_ratio": 1.5}',             # prohibited / unknown direction
        '{"decision": "", "risk_reward_ratio": 1.5}',
        '{"risk_reward_ratio": 1.5}',                                # missing decision
        '{"decision": "LONG"}',                                      # missing rr
        '{"decision": "LONG", "risk_reward_ratio": "high"}',         # non-numeric rr
        '{"decision": "LONG", "risk_reward_ratio": -1}',
        '{"decision": "LONG", "risk_reward_ratio": "nan"}',
        '["LONG", 1.5]',                                             # not an object
        "{'decision': 'LONG', 'risk_reward_ratio': 1.5}",            # python dict, not JSON
    ],
)
def test_malformed_output_fails_closed(raw):
    p = parse_final_decision(raw)
    assert not p.ok and p.direction == "NONE" and p.risk_reward is None and p.error


def _bars(n=45, rng_range=1.0, price=100.0):
    close = np.full(n, price)
    return pd.DataFrame({"high": close + rng_range / 2, "low": close - rng_range / 2, "close": close})


def test_atr_of_constant_range():
    assert atr(_bars(rng_range=2.0), 14) == pytest.approx(2.0)
    assert atr(_bars(n=10), 14) is None


def test_levels_use_atr_multiple():
    stop, tp = compute_long_levels(100.0, _bars(rng_range=2.0), 1.5, atr_period=14, atr_mult=1.5, min_pct=0.002, max_pct=0.08)
    assert stop == 97.0 and tp == 104.5          # risk 3.0, reward 1.5 x 3.0


def test_levels_clamped_to_min_and_max_pct():
    kw = dict(atr_period=14, atr_mult=1.5, min_pct=0.002, max_pct=0.08)
    stop, _ = compute_long_levels(100.0, _bars(rng_range=0.01), 1.5, **kw)
    assert stop == 99.8                           # 0.2% floor
    stop, _ = compute_long_levels(100.0, _bars(rng_range=20.0), 1.5, **kw)
    assert stop == 92.0                           # 8% cap


def test_levels_none_without_enough_bars():
    assert compute_long_levels(100.0, _bars(n=5), 1.5, atr_period=14, atr_mult=1.5, min_pct=0.002, max_pct=0.08) is None
