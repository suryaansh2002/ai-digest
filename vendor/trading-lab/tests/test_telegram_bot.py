from collections import Counter
from datetime import date, datetime, timedelta

from lab.config import NY
from lab.telegram_bot import digests as dg
from lab.telegram_bot.auth import allowed_chat_ids, is_allowed
from lab.telegram_bot.monitor import Session, due_digests, flatten_confirm_valid, heartbeat_problem

DAY = date(2026, 10, 26)
SESSION = Session(DAY, datetime(2026, 10, 26, 9, 30, tzinfo=NY), datetime(2026, 10, 26, 16, 0, tzinfo=NY))
EARLY = Session(date(2026, 11, 27), datetime(2026, 11, 27, 9, 30, tzinfo=NY), datetime(2026, 11, 27, 13, 0, tzinfo=NY))


def at(h, m, d=DAY):
    return datetime(d.year, d.month, d.day, h, m, tzinfo=NY)


def test_allowlist_parsing():
    assert allowed_chat_ids("123, -456,abc,,789") == frozenset({123, -456, 789})
    assert allowed_chat_ids("") == frozenset()
    allowed = allowed_chat_ids("123")
    assert is_allowed(123, allowed) and not is_allowed(999, allowed) and not is_allowed(None, allowed)


def test_heartbeat_rules():
    now = at(12, 0)
    assert heartbeat_problem(now, SESSION, now - timedelta(minutes=1), at(11, 31)) is None
    assert "heartbeat missing" in heartbeat_problem(now, SESSION, now - timedelta(minutes=6), at(11, 31))
    assert "heartbeat missing" in heartbeat_problem(now, SESSION, None, None)
    assert "no iteration" in heartbeat_problem(now, SESSION, now, at(15, 31, date(2026, 10, 23)))
    assert "No iteration has run" in heartbeat_problem(at(14, 0), SESSION, at(14, 0), at(11, 31))
    # outside hours, before open+5 min, and holidays: silent
    assert heartbeat_problem(at(9, 33), SESSION, None, None) is None
    assert heartbeat_problem(at(17, 0), SESSION, None, None) is None
    assert heartbeat_problem(at(12, 0), None, None, None) is None


def test_trader_killed_alerts_well_within_two_cadences():
    last_alive = at(11, 0)
    first_alert = next(t for t in (last_alive + timedelta(minutes=i) for i in range(0, 121))
                       if heartbeat_problem(t, SESSION, last_alive, at(10, 31)))
    assert first_alert - last_alive <= timedelta(minutes=6)


def test_digest_schedule():
    assert due_digests(at(8, 59), SESSION, set()) == []
    assert due_digests(at(9, 0), SESSION, set()) == ["pre:2026-10-26"]
    assert due_digests(at(9, 5), SESSION, {"pre:2026-10-26"}) == []
    assert due_digests(at(16, 30), SESSION, {"pre:2026-10-26"}) == ["post:2026-10-26"]
    assert due_digests(at(21, 0), SESSION, set()) == []                       # too late, skip stale digest
    assert due_digests(at(13, 30, EARLY.day), EARLY, {"pre:2026-11-27"}) == ["post:2026-11-27"]
    assert due_digests(at(9, 0), None, set()) == []                           # holiday / weekend


def test_flatten_confirmation_window():
    t = at(12, 0)
    assert flatten_confirm_valid(t, t + timedelta(seconds=59))
    assert not flatten_confirm_valid(t, t + timedelta(seconds=61))
    assert not flatten_confirm_valid(None, t)
    assert not flatten_confirm_valid(t, t - timedelta(seconds=1))


def test_market_session_calendar():
    assert dg.market_session(date(2026, 11, 26)) is None                      # Thanksgiving
    s = dg.market_session(date(2026, 11, 27))
    assert s.early_close and s.close.hour == 13
    assert dg.market_session(date(2026, 10, 26)).open == SESSION.open


def test_format_post_close_and_pre_open():
    acct = {"equity": 10_045.2, "cash": 9_000.0, "last_equity": 10_000.0, "day_pnl": 45.2, "day_pct": 0.00452}
    pos = [{"ticker": "AAPL", "qty": 9.0, "avg_entry": 343.39, "price": 345.0, "unrealized_pl": 14.49, "market_value": 3105.0}]
    trades = [{"ticker": "AAPL", "side": "buy", "qty": 9.0, "status": "filled", "avg_fill_price": 343.39, "dry_run": 0,
               "entry": 343.0, "rationale": "MACD crossover\nwith RSI recovery"}]
    breakdown = {"directions": {"LONG": 3, "SHORT": 7}, "skips": {"prefilter": 2}, "guards": {"market_hours": 1}}
    usage = {"nvidia": {"n": 58, "errors": 2, "tin": 1, "tout": 1, "usd": 0.0}}
    text = dg.format_post_close(session=SESSION, acct=acct, spy_today=0.003, run=(45.2, 0.00452), spy_run=0.01,
                                trades=trades, positions=pos, breakdown=breakdown, usage_today=usage, usage_mtd=usage,
                                alerts=Counter({"broker_error": 1}), dry_run=False,
                                hit_today={"LONG": (3, 4), "SHORT": (0, 0)}, hit_all={})
    assert "today (scored so far): LONG 3/4 (75%)" in text and "to date: none scored yet" in text
    assert "Day P&L +$45.20 (+0.45%)  |  SPY +0.30%" in text
    assert "BUY AAPL x9 @ 343.39 - MACD crossover with RSI recovery" in text
    assert "LONG 3" in text and "market_hours 1" in text and "58 calls" in text and "[DRY RUN]" not in text
    pre = dg.format_pre_open(session=EARLY, acct=acct, positions=[], watchlist=["SPY"], shadow=[],
                             headroom=[{"name": "nvidia", "used": 0, "limit": 0}], paused=True, dry_run=True,
                             operator_tz="Asia/Singapore")
    assert "EARLY CLOSE" in pre and "PAUSED" in pre and "[DRY RUN]" in pre and "22:30 SGT" in pre
    assert "No open positions." in pre


def test_allowlist_reads_namespaced_env(monkeypatch):
    monkeypatch.delenv("TELEGRAM_ALLOWED_CHAT_IDS", raising=False)
    monkeypatch.setenv("TRADING_TELEGRAM_ALLOWED_CHAT_IDS", "8627097278")
    assert allowed_chat_ids() == frozenset({8627097278})
    monkeypatch.setenv("TELEGRAM_ALLOWED_CHAT_IDS", "1")     # ai-digest-style name must be ignored
    monkeypatch.delenv("TRADING_TELEGRAM_ALLOWED_CHAT_IDS")
    assert allowed_chat_ids() == frozenset()


def test_no_false_alarm_after_mid_session_restart_or_while_running():
    now = at(11, 55)
    yesterday = at(15, 31, date(2026, 10, 23))
    # deployed at 11:51 mid-session: nothing completed today yet, catch-up running -> not a problem
    assert heartbeat_problem(now, SESSION, now, yesterday, running=True) is None
    assert heartbeat_problem(now, SESSION, now, yesterday, started_at=at(11, 51)) is None
    # 30+ min after the restart with still nothing completed and nothing running -> alert
    assert "no iteration" in heartbeat_problem(at(12, 30), SESSION, at(12, 30), yesterday, started_at=at(11, 51))


def test_next_iteration_slot():
    from lab.telegram_bot.monitor import next_iteration_time

    nxt_day = Session(date(2026, 10, 27), datetime(2026, 10, 27, 9, 30, tzinfo=NY), datetime(2026, 10, 27, 16, 0, tzinfo=NY))
    assert next_iteration_time(at(12, 29), [SESSION, nxt_day]) == at(12, 31)
    assert next_iteration_time(at(12, 31), [SESSION, nxt_day]) == at(13, 31)
    assert next_iteration_time(at(15, 40), [SESSION, nxt_day]) == datetime(2026, 10, 27, 9, 31, tzinfo=NY)
    assert next_iteration_time(at(8, 0), [SESSION]) == at(9, 31)
    assert next_iteration_time(at(12, 40, EARLY.day), [EARLY]) is None              # 13:31 is after the 13:00 close
    assert next_iteration_time(at(11, 0, EARLY.day), [EARLY]) == at(11, 31, EARLY.day)


def test_pre_open_earnings_lines():
    import mongomock
    from types import SimpleNamespace
    from lab.journal import Journal
    j = Journal(mongomock.MongoClient(tz_aware=True)["t"])
    j.db.cache.insert_one({"_id": "earnings_calendar", "fetched_day": "2026-10-22",
                           "rows": [["MSFT", "2026-10-28", "post-market"], ["JPM", "2027-01-14", ""]]})
    ops = dg.Ops(SimpleNamespace(), j, None)
    reports = ops.upcoming_earnings(date(2026, 10, 22), ["MSFT", "JPM", "MSFT"])
    assert [r.ticker for r in reports] == ["MSFT"]
    assert dg.format_earnings(reports) == "  MSFT Wed 28 Oct post-market: no entries from Tue 27 Oct, held shares sold Wed 28 Oct"
    assert dg.format_earnings([]) == "  none in the next 14 days"


def test_open_orders_include_held_stop_legs():
    from types import SimpleNamespace

    class Rest:
        def open_orders(self):
            return [{"id": "tp1", "symbol": "AAPL", "side": "sell", "qty": "2", "type": "limit", "limit_price": "350.27"}]

        def exit_legs(self):
            return [{"id": "tp1", "symbol": "AAPL", "side": "sell", "qty": "2", "type": "limit", "limit_price": "350.27"},
                    {"id": "sl1", "symbol": "AAPL", "side": "sell", "qty": "2", "type": "stop", "stop_price": "340.85"}]

    ops = dg.Ops(SimpleNamespace(), None, SimpleNamespace(rest=Rest()))
    ops.__dict__["rest"] = Rest()
    assert ops.stop_levels() == {"AAPL": 340.85}
    assert [o["type"] for o in ops.open_orders()] == ["limit", "stop"]
