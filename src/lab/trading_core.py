"""One trading iteration, independent of Lumibot (QHStrategy calls run_iteration hourly).

Per ticker: bars -> prefilter -> capacity check -> QuantHarness decision -> intent -> re-anchor to the
live price + size -> risk guards -> execute (or dry-run) -> journal. One ticker failing never stops
the others; everything is journaled with a reason.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from datetime import datetime
from typing import Any, Callable

from lab import alerts, prefilter, risk_guards
from lab.broker import CLOSE_PREFIX, ENTRY_PREFIX, client_order_id
from lab.config import NY
from lab.decision import OrderIntent, map_decision, reanchor_long_levels
from lab.earnings import Report, sessions_until
from lab.journal import release_memory
from lab.risk_guards import AccountSnapshot
from lab.sizing import size_long

PARSE_FAILURE_STREAK = 5
log = logging.getLogger(__name__)


def order_tickers(watchlist: list[str], positions: dict, rotation: int) -> list[str]:
    """Held tickers first (exits matter most if the round runs short), then the rest rotated by
    `rotation` so deadline skips don't always land on the same names."""
    held = [t for t in watchlist if positions.get(t, 0) > 0]
    rest = [t for t in watchlist if t not in held]
    k = rotation % len(rest) if rest else 0
    return held + rest[k:] + rest[:k]


class TradingCore:
    def __init__(self, cfg: Any, journal: Any, router: Any, adapter: Any, broker: Any, *,
                 fetch_bars: Callable[..., Any], expected_bar_end: Callable[[datetime], datetime | None],
                 clock: Callable[[], datetime] = lambda: datetime.now(NY),
                 earnings: Callable[[Any], tuple[Any, str | None]] | None = None):
        self.cfg = cfg
        self.journal = journal
        self.router = router
        self.adapter = adapter
        self.broker = broker
        self.fetch_bars = fetch_bars
        self.expected_bar_end = expected_bar_end
        self.clock = clock
        self.parse_failures = 0
        self.earnings_loader = earnings
        self.calendar = None

    @property
    def dry_run(self) -> bool:
        return self.broker.dry_run

    def run_iteration(self) -> dict:
        t0 = time.monotonic()
        now = self.clock()
        cfg, j = self.cfg, self.journal
        j.heartbeat("trader_iteration")
        it = j.start_iteration(self.dry_run)
        analyzed = skipped = 0
        tickers = list(cfg.watchlist)

        if j.is_paused():
            for t in tickers:
                j.skip(it, t, "paused")
            j.finish_iteration(it, analyzed=0, skipped=len(tickers), duration_s=time.monotonic() - t0, completed=True, note="paused")
            return {"iteration_id": it, "analyzed": 0, "skipped": len(tickers), "completed": True}

        try:
            self.broker.refresh_orders(j)
            acct = self.broker.snapshot(now, j.orders_today(f"{now:%Y-%m-%d}"))
        except Exception as exc:
            alerts.raise_alert(j, "broker_error", f"Account snapshot failed: {type(exc).__name__}: {exc}"[:300])
            for t in tickers:
                j.skip(it, t, "broker_unavailable")
            j.finish_iteration(it, analyzed=0, skipped=len(tickers), duration_s=time.monotonic() - t0, completed=False, note="broker error")
            return {"iteration_id": it, "analyzed": 0, "skipped": len(tickers), "completed": False}

        if self.earnings_loader is not None:
            try:
                self.calendar, problem = self.earnings_loader(now.date())
            except Exception as exc:
                self.calendar, problem = None, f"Earnings calendar failed: {type(exc).__name__}: {exc}"[:300]
            if problem:
                alerts.raise_alert(j, "earnings_unavailable", problem, alerts.WARNING)

        ensure = getattr(self.broker, "ensure_long_only", None)
        if ensure is not None:
            try:
                if not ensure():
                    alerts.raise_alert(j, "broker_error", "Could not set the account to long-only (no_shorting).")
            except Exception as exc:
                alerts.raise_alert(j, "broker_error", f"Long-only check failed: {type(exc).__name__}: {exc}"[:300])

        j.record_equity(equity=acct.equity, cash=acct.cash, gross_exposure=acct.gross_exposure, positions=acct.positions)
        if risk_guards.daily_loss_limit_hit(acct, cfg.risk):
            alerts.raise_alert(j, "daily_loss_limit", f"Daily loss limit hit: day P&L {acct.daily_pnl_pct:.2%}. No new entries today.")

        tickers = order_tickers(tickers, acct.positions, now.hour if getattr(cfg.run, "rotate_tickers", True) else 0)
        deadline_s = 60 * float(getattr(cfg.run, "iteration_deadline_minutes", 50))
        completed = True
        durations: list[float] = []
        for i, ticker in enumerate(tickers):
            # Don't start a ticker that probably can't finish before the deadline (a slow LLM hour makes
            # one ticker take 7+ min; the service kills the child at 55).
            projected = 1.25 * max(durations) if durations else 0.0
            if time.monotonic() - t0 + projected > deadline_s:
                for rest in tickers[i:]:
                    j.skip(it, rest, "iteration_deadline")
                skipped += len(tickers) - i
                completed = False
                alerts.raise_alert(j, "iteration_overrun", f"Iteration ran past {deadline_s / 60:.0f} min; skipped {', '.join(tickers[i:])}.", alerts.WARNING)
                break
            acct = self._fresh_snapshot(acct)
            t_ticker = time.monotonic()
            try:
                acct, did_analyze = self._process_ticker(it, ticker, acct)
            except Exception as exc:  # never let one ticker kill the iteration
                j.skip(it, ticker, f"error: {type(exc).__name__}: {exc}"[:300])
                did_analyze = False
            analyzed += did_analyze
            skipped += not did_analyze
            if did_analyze:
                durations.append(time.monotonic() - t_ticker)
            release_memory()
            j.note_memory(it)

        j.finish_iteration(it, analyzed=analyzed, skipped=skipped, duration_s=time.monotonic() - t0, completed=completed)
        j.heartbeat("trader_iteration")
        if getattr(self.router, "cap_hit", False):
            alerts.raise_alert(j, "budget_cap", f"LLM spend cap reached (daily ${cfg.llm.daily_cap_usd:g} / monthly "
                                                f"${cfg.llm.monthly_cap_usd:g}): paid model skipped, free fallbacks only.", alerts.WARNING)
        return {"iteration_id": it, "analyzed": analyzed, "skipped": skipped, "completed": completed}

    # ----------------------------------------------------------------------------------------------
    def _process_ticker(self, it: int, ticker: str, acct: AccountSnapshot) -> tuple[AccountSnapshot, bool]:
        cfg, j = self.cfg, self.journal
        bars = self.fetch_bars(ticker, int(cfg.run.bars), feed=cfg.run.data_feed)
        self._score_past_decisions(ticker, bars)
        held = acct.positions.get(ticker, 0)
        today = acct.now.date()
        report = self._upcoming_report(ticker, today)
        last_bar_end = bars["bar_end"].iloc[-1].to_pydatetime() if len(bars) else None

        if held > 0 and report and getattr(cfg.risk, "earnings_exit", True) and sessions_until(today, report.event_session) <= 0:
            # Last session before the report: exit regardless of the model (no LLM call needed).
            intent = OrderIntent(ticker, "CLOSE", qty=int(held),
                                 reason=f"earnings {report.date} {report.when or 'time n/a'}: exit before the report")
            intent = risk_guards.apply(intent, acct, cfg.risk, last_bar_end=last_bar_end,
                                       expected_bar_end=self.expected_bar_end(acct.now))
            intent_id = j.record_intent(None, intent)
            if intent.final_action == "CLOSE":
                acct = self._execute(intent_id, intent, acct, last_bar_end or acct.now)
            return acct, True

        ok, why = prefilter.should_analyze(bars, cfg.prefilter, has_position=held > 0)
        if not ok:
            j.skip(it, ticker, f"prefilter: {why}")
            return acct, False
        if not self.router.has_capacity():
            j.skip(it, ticker, "rate_limit_or_budget")
            alerts.raise_alert(j, "capacity_exhausted", f"All LLM providers exhausted: {self.router.headroom()}")
            return acct, False

        first = len(self.router.records)
        t0 = time.monotonic()
        decision = self.adapter.decide(ticker, bars)
        latency = time.monotonic() - t0
        keep_bars = bars if getattr(cfg.journal, "save_bars", True) else None
        decision_id = j.record_decision(it, decision, latency_s=latency, bars=keep_bars)
        j.record_llm_calls(decision_id, self.router.records[first:])

        self.parse_failures = 0 if decision.parse_ok else self.parse_failures + 1
        if self.parse_failures >= PARSE_FAILURE_STREAK:
            alerts.raise_alert(j, "parse_failure_streak", f"{self.parse_failures} consecutive unusable decisions; last: {decision.raw[:200]}")

        intent = map_decision(decision, held)
        if intent.action == "BUY":
            intent = self._prepare_entry(intent, decision, acct)
        block = None
        if intent.action == "BUY" and report and sessions_until(today, report.event_session) < int(getattr(cfg.risk, "earnings_block_sessions", 2)):
            block = f"earnings {report.date} {report.when or 'time n/a'}"
        intent = risk_guards.apply(intent, acct, cfg.risk, last_bar_end=last_bar_end,
                                   expected_bar_end=self.expected_bar_end(acct.now), earnings_block=block)
        intent_id = j.record_intent(decision_id, intent)

        if intent.final_action in ("BUY", "CLOSE"):
            acct = self._execute(intent_id, intent, acct, decision.ts)
        return acct, True

    def _fresh_snapshot(self, acct: AccountSnapshot) -> AccountSnapshot:
        """Re-read the account before each ticker: an iteration takes ~20 min, during which stops and
        targets fill (e.g. a gap-down open), so the snapshot from the start goes stale. Keeps the old
        one if the broker call fails (the start-of-iteration read already succeeded once)."""
        try:
            now = self.clock()
            fresh = self.broker.snapshot(now, self.journal.orders_today(f"{now:%Y-%m-%d}"))
        except Exception:
            return acct
        # An entry placed this iteration that hasn't filled yet isn't a position at Alpaca: keep counting it.
        unfilled = [t for t in fresh.pending_orders if t in acct.positions and t not in fresh.positions]
        if not unfilled:
            return fresh
        return replace(fresh, cash=fresh.cash - sum(acct.market_values.get(t, 0.0) for t in unfilled),
                       positions={**fresh.positions, **{t: acct.positions[t] for t in unfilled}},
                       market_values={**fresh.market_values, **{t: acct.market_values.get(t, 0.0) for t in unfilled}})

    def _upcoming_report(self, ticker: str, today: Any) -> Report | None:
        """The ticker's next report if it hasn't happened yet (a pre-market report today already has)."""
        if self.calendar is None:
            return None
        r = self.calendar.next_report(ticker, today)
        if r is None or (r.date == today and r.when != "post-market"):
            return None
        return r

    def _score_past_decisions(self, ticker: str, bars: Any) -> None:
        """Label earlier LONG/SHORT calls with what the next bar did (bar close to next bar close).

        Measures call quality independent of stops/targets/sizing, and of whether the call was traded
        (SHORT is never traded long-only). The last call of a day is scored by the next day's first bar.
        Uses the bars this iteration already fetched; best effort, never blocks trading.
        """
        if len(bars) < 2:
            return
        try:
            ends = [e.to_pydatetime() for e in bars["bar_end"]]
            closes = [float(c) for c in bars["close"]]
            pos = {int(e.timestamp()): i for i, e in enumerate(ends)}
            for d in self.journal.unscored_decisions(ticker, ends[-1]):
                i = pos.get(int(d["bar_close_ts"].timestamp()))
                if i is None or i + 1 >= len(ends):
                    continue
                ret = closes[i + 1] / closes[i] - 1
                self.journal.set_decision_outcome(d["_id"], {
                    "horizon": "next_bar", "bar_end": ends[i + 1], "close": closes[i], "next_close": closes[i + 1],
                    "ret": round(ret, 6), "hit": ret > 0 if d["direction"] == "LONG" else ret < 0,
                })
        except Exception as exc:
            log.warning("scoring %s failed: %s: %s", ticker, type(exc).__name__, exc)

    def _prepare_entry(self, intent: OrderIntent, decision: Any, acct: AccountSnapshot) -> OrderIntent:
        r = self.cfg.risk
        live = self.broker.latest_price(intent.ticker)
        if live is None:
            return replace(intent, action="NONE", reason="no live price")
        drift = abs(live - decision.entry) / decision.entry
        max_drift = float(getattr(r, "max_entry_drift_pct", 0.01))
        if drift > max_drift:
            return replace(intent, action="NONE", reason=f"price moved {drift:.2%} since bar close (> {max_drift:.0%})")
        entry, stop, tp = reanchor_long_levels(decision.entry, decision.stop_loss, decision.risk_reward, live)
        qty = size_long(entry, stop, acct.equity, acct.cash, max_position_pct=r.max_position_pct, max_risk_per_trade_pct=r.max_risk_per_trade_pct)
        return replace(intent, entry=entry, stop=stop, take_profit=tp, qty=qty)

    def _execute(self, intent_id: str, intent: OrderIntent, acct: AccountSnapshot, bar_end: datetime) -> AccountSnapshot:
        t = intent.ticker
        if intent.final_action == "BUY":
            coid = client_order_id(ENTRY_PREFIX, t, bar_end)
            res = self.broker.submit_bracket(t, intent.qty, intent.stop, intent.take_profit, coid)
            self.journal.record_order(
                intent_id, ticker=t, alpaca_order_id=res.alpaca_order_id, client_order_id=coid, side="buy", qty=intent.qty,
                type="market", order_class="bracket", tif="gtc", limit_price=intent.take_profit, stop_price=intent.stop,
                status=res.status, error=res.error, dry_run=int(self.dry_run),
            )
        else:
            coid = client_order_id(CLOSE_PREFIX, t, bar_end)
            res = self.broker.close_position(t, intent.qty, coid)
            self.journal.record_order(
                intent_id, ticker=t, alpaca_order_id=res.alpaca_order_id, client_order_id=coid, side="sell", qty=intent.qty,
                type="market", order_class="simple", tif="day", status=res.status, error=res.error, dry_run=int(self.dry_run),
            )
        if not res.ok:
            alerts.raise_alert(self.journal, "broker_error", f"{intent.final_action} {t} x{intent.qty} failed: {res.error}")
            return acct

        # Keep this iteration's view of the account current so later tickers see the new exposure.
        orders_today = {**acct.orders_today, t: acct.orders_today.get(t, 0) + 1}
        pending = acct.pending_orders | {t}
        if intent.final_action == "BUY":
            value = intent.qty * intent.entry
            return replace(acct, cash=acct.cash - value, positions={**acct.positions, t: float(intent.qty)},
                           market_values={**acct.market_values, t: value}, orders_today=orders_today, pending_orders=pending)
        positions = {k: v for k, v in acct.positions.items() if k != t}
        market_values = {k: v for k, v in acct.market_values.items() if k != t}
        return replace(acct, cash=acct.cash + acct.market_values.get(t, 0.0), positions=positions,
                       market_values=market_values, orders_today=orders_today, pending_orders=pending)
