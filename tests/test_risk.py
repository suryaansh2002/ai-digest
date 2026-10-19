from datetime import datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from lab import prefilter
from lab.config import NY
from lab.decision import Decision, OrderIntent, map_decision, reanchor_long_levels
from lab.risk_guards import AccountSnapshot, apply, daily_loss_limit_hit
from lab.sizing import size_long

RISK = SimpleNamespace(
    allow_short=False, max_position_pct=0.10, max_gross_exposure_pct=0.60, max_open_positions=5,
    max_risk_per_trade_pct=0.01, daily_loss_limit_pct=0.03, max_orders_per_ticker_per_day=4,
    stop_min_pct=0.002, stop_max_pct=0.08,
)
NOW = datetime(2026, 10, 26, 11, 31, tzinfo=NY)
BAR_END = datetime(2026, 10, 26, 11, 30, tzinfo=NY)


def acct(**kw):
    base = dict(now=NOW, equity=10_000, cash=10_000, start_of_day_equity=10_000)
    base.update(kw)
    return AccountSnapshot(**base)


def buy(qty=9, entry=100.0, stop=98.5, tp=102.25, ticker="AAPL"):
    return OrderIntent(ticker, "BUY", qty=qty, entry=entry, stop=stop, take_profit=tp)


def run(intent, a=None, last=BAR_END, expected=BAR_END):
    return apply(intent, a or acct(), RISK, last_bar_end=last, expected_bar_end=expected)


def dec(direction, **kw):
    base = dict(ticker="AAPL", ts=BAR_END, direction=direction, entry=100.0, take_profit=102.25, stop_loss=98.5,
                risk_reward=1.5, rationale="", model="m", raw="")
    base.update(kw)
    return Decision(**base)


# ------------------------------------------------------------------ sizing
def test_size_long_takes_min_of_value_cash_and_risk_caps():
    assert size_long(100, 98.5, 10_000, 10_000, max_position_pct=0.10, max_risk_per_trade_pct=0.01) == 10   # value cap 10, risk cap 66
    assert size_long(100, 80, 10_000, 10_000, max_position_pct=0.10, max_risk_per_trade_pct=0.01) == 5      # risk cap: 100/20
    assert size_long(100, 98.5, 10_000, 350, max_position_pct=0.10, max_risk_per_trade_pct=0.01) == 3       # cash cap
    assert size_long(1500, 1490, 10_000, 10_000, max_position_pct=0.10, max_risk_per_trade_pct=0.01) == 0   # < 1 share
    assert size_long(100, 101, 10_000, 10_000, max_position_pct=0.10, max_risk_per_trade_pct=0.01) == 0     # bad stop


# ------------------------------------------------------------------ mapping
@pytest.mark.parametrize("direction, held, action", [
    ("LONG", 0, "BUY"), ("LONG", 5, "HOLD"), ("SHORT", 0, "NONE"), ("SHORT", 5, "CLOSE"), ("NONE", 0, "NONE"), ("NONE", 5, "HOLD"),
])
def test_map_decision_long_only_table(direction, held, action):
    intent = map_decision(dec(direction), held)
    assert intent.action == action
    if action == "CLOSE":
        assert intent.qty == 5


def test_reanchor_keeps_distance_and_rr():
    entry, stop, tp = reanchor_long_levels(100.0, 98.5, 1.5, 100.6)
    assert (entry, stop, tp) == (100.6, 99.1, 102.85)


# ------------------------------------------------------------------ guards
def test_clean_buy_passes_all_guards():
    out = run(buy())
    assert out.final_action == "BUY", out.rejected_by
    assert {g.name for g in out.guard_results} >= {"market_hours", "stale_data", "stop_sanity", "max_gross_exposure", "daily_loss_limit"}


@pytest.mark.parametrize("intent, a, guard", [
    (buy(qty=11), None, "max_position_size"),
    (buy(qty=9), acct(cash=500), "cash"),
    (buy(qty=0), None, "min_qty"),
    (buy(stop=100.5), None, "stop_sanity"),               # stop above entry
    (buy(stop=99.95), None, "stop_sanity"),               # 0.05% < 0.2% floor
    (buy(stop=90.0), None, "stop_sanity"),                # 10% > 8% cap
    (buy(tp=99.0), None, "take_profit_sanity"),
    (buy(qty=9, stop=80.0), None, "stop_sanity"),
    (buy(), acct(market_values={"SPY": 5_500}, positions={"SPY": 8}), "max_gross_exposure"),
    (buy(), acct(positions={t: 1 for t in "ABCDE"}, market_values={t: 100 for t in "ABCDE"}), "max_open_positions"),
    (buy(), acct(equity=9_690), "daily_loss_limit"),
    (buy(), acct(orders_today={"AAPL": 4}), "max_orders_per_ticker_per_day"),
    (buy(), acct(pending_orders=frozenset({"AAPL"})), "duplicate_order"),
    (buy(), acct(market_open=False), "market_hours"),
    (buy(), acct(positions={"AAPL": 3}, market_values={"AAPL": 300}), "not_already_long"),
])
def test_buy_rejections(intent, a, guard):
    out = run(intent, a)
    assert out.final_action == "REJECTED" and guard in out.rejected_by


def test_risk_per_trade_guard():
    # 9 shares x $12 risk = $108 > $100 (1% of 10k); stop 12% would also fail stop_sanity, so widen the cap here
    risk = SimpleNamespace(**{**vars(RISK), "stop_max_pct": 0.2})
    out = apply(buy(qty=9, stop=88.0, tp=118), acct(), risk, last_bar_end=BAR_END, expected_bar_end=BAR_END)
    assert "max_risk_per_trade" in out.rejected_by


def test_stale_data_is_calendar_relative():
    assert "stale_data" in run(buy(), last=BAR_END - timedelta(hours=1)).rejected_by
    monday_open = acct(now=datetime(2026, 10, 26, 9, 31, tzinfo=NY))
    fri_close = datetime(2026, 10, 23, 16, 0, tzinfo=NY)
    assert run(buy(), monday_open, last=fri_close, expected=fri_close).final_action == "BUY"
    assert "stale_data" in run(buy(), last=None).rejected_by


def test_close_is_allowed_through_loss_limit_and_order_cap():
    a = acct(equity=9_000, positions={"AAPL": 5}, market_values={"AAPL": 500}, orders_today={"AAPL": 9})
    out = run(OrderIntent("AAPL", "CLOSE", qty=5), a)
    assert out.final_action == "CLOSE", out.rejected_by


def test_close_cannot_go_short():
    out = run(OrderIntent("AAPL", "CLOSE", qty=6), acct(positions={"AAPL": 5}))
    assert "long_only" in out.rejected_by
    out = run(OrderIntent("AAPL", "CLOSE", qty=1), acct())
    assert "long_only" in out.rejected_by


def test_hold_and_none_skip_guards():
    assert run(OrderIntent("AAPL", "HOLD")).final_action == "HOLD"
    assert run(OrderIntent("AAPL", "NONE")).final_action == "NONE"


def test_daily_loss_limit_hit():
    assert daily_loss_limit_hit(acct(equity=9_700), RISK)
    assert not daily_loss_limit_hit(acct(equity=9_701), RISK)


# ------------------------------------------------------------------ prefilter
def _bars(n=30, last_range=1.0, last_vol=100):
    df = pd.DataFrame({"high": [101.0] * n, "low": [100.0] * n, "close": [100.5] * n, "volume": [100] * n})
    df.loc[n - 1, ["high", "low", "volume"]] = [100.5 + last_range / 2, 100.5 - last_range / 2, last_vol]
    return df


def test_prefilter():
    on = SimpleNamespace(enabled=True, atr_mult=1.5, volume_mult=1.5)
    assert prefilter.should_analyze(_bars(), SimpleNamespace(enabled=False), has_position=False)[0]
    assert not prefilter.should_analyze(_bars(), on, has_position=False)[0]
    assert prefilter.should_analyze(_bars(), on, has_position=True)[0]
    assert prefilter.should_analyze(_bars(last_range=2.0), on, has_position=False)[0]
    assert prefilter.should_analyze(_bars(last_vol=200), on, has_position=False)[0]
