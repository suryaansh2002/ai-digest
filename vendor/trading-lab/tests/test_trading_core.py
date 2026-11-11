from datetime import datetime
from types import SimpleNamespace

import mongomock
import pandas as pd
import pytest

from lab.broker import OrderResult
from lab.config import NY
from lab.decision import Decision
from lab.journal import Journal
from lab.risk_guards import AccountSnapshot
from lab.trading_core import TradingCore

NOW = datetime(2026, 10, 26, 11, 31, tzinfo=NY)
BAR_END = datetime(2026, 10, 26, 11, 30, tzinfo=NY)


def cfg(watchlist, **risk_overrides):
    risk = dict(allow_short=False, max_position_pct=0.10, max_gross_exposure_pct=0.60, max_open_positions=5,
                max_risk_per_trade_pct=0.01, daily_loss_limit_pct=0.03, max_orders_per_ticker_per_day=4,
                stop_min_pct=0.002, stop_max_pct=0.08, max_entry_drift_pct=0.01)
    risk.update(risk_overrides)
    return SimpleNamespace(
        watchlist=watchlist, risk=SimpleNamespace(**risk),
        run=SimpleNamespace(bars=45, data_feed="iex", iteration_deadline_minutes=50, rotate_tickers=False),
        prefilter=SimpleNamespace(enabled=False), journal=SimpleNamespace(save_bars=True),
    )


def bars():
    idx = pd.date_range("2026-10-26 09:30", periods=45, freq="60min", tz=NY)
    df = pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1000}, index=idx)
    df["bar_end"] = BAR_END
    return df


class FakeAdapter:
    def __init__(self, directions):
        self.directions = directions

    def decide(self, ticker, _bars):
        d = self.directions[ticker]
        if isinstance(d, Exception):
            raise d
        levels = (98.5, 102.25) if d == "LONG" else (None, None)
        return Decision(ticker, BAR_END, d, 100.0, levels[1], levels[0], 1.5 if d != "NONE" else None,
                        "why", "test-model", '{"decision": "%s"}' % d, parse_ok=d != "NONE")


class FakeRouter:
    def __init__(self, capacity=True):
        self.records, self.capacity = [], capacity

    def has_capacity(self):
        return self.capacity

    def headroom(self):
        return {}


class FakeBroker:
    def __init__(self, positions=None, live=100.2, fail=False, equity=10_000, fills=True):
        self.dry_run = True
        self.positions = positions or {}
        self.live, self.fail, self.equity, self.fills = live, fail, equity, fills
        self.pending = set()
        self.submitted = []

    def refresh_orders(self, journal):
        return 0

    def snapshot(self, now, orders_today):
        mv = {t: q * 100 for t, q in self.positions.items()}
        return AccountSnapshot(now=now, equity=self.equity, cash=self.equity - sum(mv.values()), start_of_day_equity=10_000,
                               positions=dict(self.positions), market_values=mv, orders_today=orders_today,
                               pending_orders=frozenset(self.pending))

    def latest_price(self, ticker):
        return self.live

    def submit_bracket(self, ticker, qty, stop, tp, coid):
        self.submitted.append(("BUY", ticker, qty, stop, tp))
        if not self.fail:
            if self.fills:
                self.positions[ticker] = qty          # market entry fills at once, like Alpaca paper
            else:
                self.pending.add(ticker)
        return OrderResult(False, "error", error="boom") if self.fail else OrderResult(True, "dry_run", client_order_id=coid)

    def close_position(self, ticker, qty, coid):
        self.submitted.append(("CLOSE", ticker, qty))
        self.positions.pop(ticker, None)
        return OrderResult(True, "dry_run", client_order_id=coid)


@pytest.fixture
def journal():
    return Journal(mongomock.MongoClient(tz_aware=True)["trading_lab_test"])


def make_core(journal, c, adapter, broker, router=None):
    return TradingCore(c, journal, router or FakeRouter(), adapter, broker,
                       fetch_bars=lambda t, n, feed: bars(), expected_bar_end=lambda now: BAR_END, clock=lambda: NOW)


def test_full_iteration_buy_none_close(journal):
    broker = FakeBroker(positions={"MSFT": 4})
    core = make_core(journal, cfg(["AAPL", "SPY", "MSFT"]), FakeAdapter({"AAPL": "LONG", "SPY": "SHORT", "MSFT": "SHORT"}), broker)
    result = core.run_iteration()
    assert {k: result[k] for k in ("analyzed", "skipped", "completed")} == {"analyzed": 3, "skipped": 0, "completed": True}
    # held MSFT goes first; AAPL re-anchored to live 100.2: stop keeps the 1.5 distance, tp = 1.5R;
    # qty = min(1000/100.2, 100/1.5)
    assert broker.submitted == [("CLOSE", "MSFT", 4), ("BUY", "AAPL", 9, 98.7, 102.45)]
    intents = {r["ticker"]: r["final_action"] for r in journal.db.intents.find()}
    assert intents == {"AAPL": "BUY", "SPY": "NONE", "MSFT": "CLOSE"}
    assert journal.db.orders.count_documents({"status": "dry_run"}) == 2
    assert journal.db.decisions.count_documents({}) == 3
    assert len(journal.db.decisions.find_one()["bars"]) == 45
    it = journal.db.iterations.find_one()
    assert it["completed"] is True and it["tickers_analyzed"] == 3 and len(it["day"]) == 10
    assert journal.last_heartbeat("trader_iteration") is not None


def test_paused_skips_everything(journal):
    journal.set_control("paused", "true", "test")
    broker = FakeBroker()
    core = make_core(journal, cfg(["AAPL", "SPY"]), FakeAdapter({"AAPL": "LONG", "SPY": "LONG"}), broker)
    assert core.run_iteration()["skipped"] == 2
    assert {r["reason"] for r in journal.db.skips.find()} == {"paused"}
    assert broker.submitted == []


def test_capacity_exhausted_skips_and_alerts_once(journal):
    core = make_core(journal, cfg(["AAPL", "SPY"]), FakeAdapter({"AAPL": "LONG", "SPY": "LONG"}), FakeBroker(), FakeRouter(capacity=False))
    core.run_iteration()
    assert [r["reason"] for r in journal.db.skips.find()] == ["rate_limit_or_budget"] * 2
    assert journal.db.alerts.count_documents({"type": "capacity_exhausted"}) == 1   # throttled


def test_exposure_tracked_within_iteration(journal):
    tickers = ["A", "B", "C"]
    core = make_core(journal, cfg(tickers, max_open_positions=2), FakeAdapter({t: "LONG" for t in tickers}), FakeBroker())
    core.run_iteration()
    rows = {r["ticker"]: (r["final_action"], [g["name"] for g in r["guard_results"] if not g["passed"]]) for r in journal.db.intents.find()}
    assert rows["A"][0] == rows["B"][0] == "BUY"
    assert rows["C"] == ("REJECTED", ["max_open_positions"])


def test_price_drift_blocks_entry(journal):
    broker = FakeBroker(live=101.5)   # 1.5% above the 100.0 bar close
    core = make_core(journal, cfg(["AAPL"]), FakeAdapter({"AAPL": "LONG"}), broker)
    core.run_iteration()
    row = journal.db.intents.find_one()
    assert row["final_action"] == "NONE" and "price moved" in row["reason"]
    assert broker.submitted == []


def test_ticker_error_does_not_stop_iteration(journal):
    core = make_core(journal, cfg(["AAPL", "SPY"]), FakeAdapter({"AAPL": RuntimeError("kaput"), "SPY": "LONG"}), FakeBroker())
    result = core.run_iteration()
    assert result["analyzed"] == 1 and result["skipped"] == 1
    assert "kaput" in journal.db.skips.find_one()["reason"]


def test_broker_error_alerts(journal):
    core = make_core(journal, cfg(["AAPL"]), FakeAdapter({"AAPL": "LONG"}), FakeBroker(fail=True))
    core.run_iteration()
    assert journal.db.orders.find_one()["status"] == "error"
    assert journal.db.alerts.count_documents({"type": "broker_error"}) == 1


def test_daily_loss_limit_alert_and_block(journal):
    core = make_core(journal, cfg(["AAPL"]), FakeAdapter({"AAPL": "LONG"}), FakeBroker(equity=9_600))
    core.run_iteration()
    assert journal.db.alerts.count_documents({"type": "daily_loss_limit"}) == 1
    row = journal.db.intents.find_one()
    assert row["final_action"] == "REJECTED" and "daily_loss_limit" in [g["name"] for g in row["guard_results"] if not g["passed"]]


def test_journal_control_and_alert_queue(journal):
    assert not journal.is_paused()
    journal.set_control("paused", "true", "bot")
    assert journal.is_paused()
    aid = journal.enqueue_alert("critical", "x", "msg")
    assert [str(r["_id"]) for r in journal.pending_alerts()] == [aid]
    journal.mark_alert_sent(aid)
    assert journal.pending_alerts() == []


def test_lease_lock_single_holder_and_expiry(journal):
    assert journal.acquire_lock("iteration", "A", ttl_s=60)
    assert not journal.acquire_lock("iteration", "B", ttl_s=60)       # overlapping instance is refused
    assert journal.acquire_lock("iteration", "A", ttl_s=60)           # re-entrant for the holder
    journal.release_lock("iteration", "B")                            # not B's to release
    assert not journal.acquire_lock("iteration", "B", ttl_s=60)
    journal.release_lock("iteration", "A")
    assert journal.acquire_lock("iteration", "B", ttl_s=60)
    journal.db.locks.update_one({"_id": "iteration"}, {"$set": {"expires": datetime(2000, 1, 1, tzinfo=NY)}})
    assert journal.acquire_lock("iteration", "A", ttl_s=60)           # expired lease can be taken


def test_alert_claimed_once_across_instances(journal):
    journal.enqueue_alert("critical", "x", "one")
    journal.enqueue_alert("critical", "y", "two")
    a = journal.claim_pending_alert("A")
    b = journal.claim_pending_alert("B")
    assert a["message"] == "one" and b["message"] == "two"            # never the same alert twice
    assert journal.claim_pending_alert("C") is None
    journal.release_alert(a["_id"])
    assert journal.claim_pending_alert("C")["message"] == "one"


def test_past_calls_scored_on_next_bar(journal):
    idx = pd.date_range("2026-10-23 09:30", periods=4, freq="60min", tz=NY)
    df = pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": [100.0, 101.0, 100.5, 100.5], "volume": 1000}, index=idx)
    df["bar_end"] = idx + pd.Timedelta(hours=1)
    ends = [e.to_pydatetime() for e in df["bar_end"]]
    db = journal.db.decisions
    db.insert_many([
        {"ticker": "SPY", "direction": "LONG", "bar_close_ts": ends[0], "day": "2026-10-23"},    # +1.0%: right
        {"ticker": "SPY", "direction": "LONG", "bar_close_ts": ends[1], "day": "2026-10-23"},    # -0.5%: wrong
        {"ticker": "SPY", "direction": "SHORT", "bar_close_ts": ends[1], "day": "2026-10-23"},   # -0.5%: right
        {"ticker": "SPY", "direction": "SHORT", "bar_close_ts": ends[2], "day": "2026-10-23"},   # flat: wrong
        {"ticker": "SPY", "direction": "LONG", "bar_close_ts": ends[3], "day": "2026-10-23"},    # no next bar yet
        {"ticker": "SPY", "direction": "NONE", "bar_close_ts": ends[0], "day": "2026-10-23"},    # not a call
    ])
    core = make_core(journal, cfg(["SPY"]), FakeAdapter({"SPY": "NONE"}), FakeBroker())
    core.fetch_bars = lambda t, n, feed: df
    core._score_past_decisions("SPY", df)
    docs = list(db.find(sort=[("bar_close_ts", 1)]))
    assert docs[0]["outcome"]["hit"] is True and docs[0]["outcome"]["ret"] == pytest.approx(0.01)
    assert "outcome" not in docs[-1] and sum("outcome" in d for d in docs) == 4
    assert journal.hit_rate("2026-10-23") == {"LONG": (1, 2), "SHORT": (1, 2)}
    core._score_past_decisions("SPY", df)                    # idempotent: already-scored calls untouched
    assert journal.hit_rate() == {"LONG": (1, 2), "SHORT": (1, 2)}


def calendar(rows):
    from lab.earnings import EarningsCalendar
    return lambda today: (EarningsCalendar(rows), None)


def test_earnings_blocks_entry_inside_window(journal):
    # NOW is Mon 2026-10-26; AAPL reports Tue post-market -> event session is 1 away (< 2): blocked.
    # MSFT reports Fri post-market -> 4 sessions away: allowed.
    c = cfg(["AAPL", "MSFT"])
    c.risk.earnings_block_sessions, c.risk.earnings_exit = 2, True
    core = make_core(journal, c, FakeAdapter({"AAPL": "LONG", "MSFT": "LONG"}), FakeBroker())
    core.earnings_loader = calendar([["AAPL", "2026-10-27", "post-market"], ["MSFT", "2026-10-30", "post-market"]])
    core.run_iteration()
    by = {i["ticker"]: i for i in journal.db.intents.find()}
    assert by["AAPL"]["final_action"] == "REJECTED"
    assert [g["name"] for g in by["AAPL"]["guard_results"] if not g["passed"]] == ["earnings_window"]
    assert by["MSFT"]["final_action"] == "BUY"


def test_earnings_exit_closes_held_position_without_llm(journal):
    # Held MSFT reports Tue pre-market -> event session is today (Mon): close at this iteration.
    c = cfg(["MSFT"])
    c.risk.earnings_block_sessions, c.risk.earnings_exit = 2, True
    broker = FakeBroker(positions={"MSFT": 3})
    adapter = FakeAdapter({"MSFT": RuntimeError("LLM must not be called")})
    core = make_core(journal, c, adapter, broker)
    core.earnings_loader = calendar([["MSFT", "2026-10-27", "pre-market"]])
    core.run_iteration()
    intent = journal.db.intents.find_one()
    assert intent["final_action"] == "CLOSE" and intent["qty"] == 3 and "exit before the report" in intent["reason"]
    assert journal.db.decisions.count_documents({}) == 0


def test_earnings_unavailable_warns_but_trades(journal):
    core = make_core(journal, cfg(["MSFT"]), FakeAdapter({"MSFT": "LONG"}), FakeBroker())
    from lab.earnings import EarningsCalendar
    core.earnings_loader = lambda today: (EarningsCalendar(None), "Earnings calendar unavailable (x)")
    core.run_iteration()
    assert journal.db.intents.find_one()["final_action"] == "BUY"
    assert journal.db.alerts.find_one({"type": "earnings_unavailable"})


def test_snapshot_refreshed_per_ticker(journal):
    # A stop fills mid-iteration (QQQ gone at Alpaca): later tickers must see it flat and the freed slot.
    c = cfg(["IWM", "QQQ", "SPY"], max_open_positions=2)
    broker = FakeBroker(positions={"QQQ": 1, "IWM": 3})
    adapter = FakeAdapter({"IWM": "LONG", "QQQ": "SHORT", "SPY": "LONG"})
    orig = adapter.decide
    def decide(ticker, b):
        if ticker == "IWM":
            broker.positions.pop("QQQ")             # QQQ's stop fills while IWM is being analysed
        return orig(ticker, b)
    adapter.decide = decide
    core = make_core(journal, c, adapter, broker)
    core.run_iteration()
    by = {i["ticker"]: i["final_action"] for i in journal.db.intents.find()}
    assert by["IWM"] == "HOLD"
    assert by["QQQ"] == "NONE"              # flat by now: no CLOSE against a missing position
    assert by["SPY"] == "BUY"               # QQQ's slot is free again
    assert ("CLOSE", "QQQ", 1) not in broker.submitted


def test_unfilled_entry_still_counts_after_refresh(journal):
    c = cfg(["SPY", "QQQ"], max_open_positions=1)
    broker = FakeBroker(fills=False)
    core = make_core(journal, c, FakeAdapter({"SPY": "LONG", "QQQ": "LONG"}), broker)
    core.run_iteration()
    by = {i["ticker"]: i for i in journal.db.intents.find()}
    assert by["SPY"]["final_action"] == "BUY"
    assert by["QQQ"]["final_action"] == "REJECTED" and "max_open_positions" in [g["name"] for g in by["QQQ"]["guard_results"] if not g["passed"]]


def test_order_tickers_held_first_then_rotated():
    from lab.trading_core import order_tickers
    wl = ["SPY", "QQQ", "IWM", "AAPL", "XOM"]
    assert order_tickers(wl, {"IWM": 3, "XOM": 0}, 0) == ["IWM", "SPY", "QQQ", "AAPL", "XOM"]
    assert order_tickers(wl, {"IWM": 3}, 1) == ["IWM", "QQQ", "AAPL", "XOM", "SPY"]
    assert order_tickers(wl, {}, 7) == ["IWM", "AAPL", "XOM", "SPY", "QQQ"]
    assert order_tickers([], {}, 3) == []


def test_slow_round_does_not_start_a_ticker_it_cannot_finish(journal):
    import lab.trading_core as tc
    c = cfg(["A", "B", "C"])
    c.run.iteration_deadline_minutes = 10
    clock = {"t": 0.0}
    adapter = FakeAdapter({t: "NONE" for t in "ABC"})
    orig = adapter.decide
    def slow(ticker, b):
        clock["t"] += 7 * 60                   # each ticker takes 7 min
        return orig(ticker, b)
    adapter.decide = slow
    real = tc.time.monotonic
    tc.time.monotonic = lambda: clock["t"]
    try:
        result = make_core(journal, c, adapter, FakeBroker()).run_iteration()
    finally:
        tc.time.monotonic = real
    # after A (7 min), 7 + 1.25*7 > 10: B and C are skipped instead of running to minute 21
    assert result["analyzed"] == 1 and result["completed"] is False
    assert sorted(s["ticker"] for s in journal.db.skips.find()) == ["B", "C"]


def test_long_only_enforced_each_round(journal):
    broker = FakeBroker()
    calls = []
    broker.ensure_long_only = lambda: calls.append(1) or False      # account refuses
    make_core(journal, cfg(["SPY"]), FakeAdapter({"SPY": "NONE"}), broker).run_iteration()
    assert calls == [1]
    assert "long-only" in journal.db.alerts.find_one({"type": "broker_error"})["message"]


def test_last_ran_iteration_counts_deadline_cut_rounds(journal):
    a = journal.start_iteration(False)
    journal.finish_iteration(a, analyzed=10, skipped=0, duration_s=1, completed=True)
    b = journal.start_iteration(False)
    journal.finish_iteration(b, analyzed=8, skipped=2, duration_s=1, completed=False)      # cut by deadline: ran
    journal.start_iteration(False)                                                          # killed: never finished
    assert str(journal.last_ran_iteration()["_id"]) == b


def test_finish_iteration_records_peak_memory(journal):
    it = journal.start_iteration(dry_run=True)
    journal.finish_iteration(it, analyzed=1, skipped=0, duration_s=1.0, completed=True)
    assert journal.db.iterations.find_one()["peak_rss_mb"] > 0


def test_iteration_check_flag_imports_the_heavy_stack(monkeypatch, capsys):
    from lab import iteration, qh_adapter

    called = []
    monkeypatch.setattr(qh_adapter, "_import_quantharness", lambda: called.append(1))
    assert iteration.main(["--check"]) == 0
    assert called and "imports ok" in capsys.readouterr().out


def test_note_memory_records_peak_and_release_memory_runs(journal):
    from lab.journal import release_memory

    it = journal.start_iteration(dry_run=True)
    journal.note_memory(it)
    assert journal.db.iterations.find_one()["peak_rss_mb"] > 0
    release_memory()
