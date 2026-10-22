"""Alpaca PAPER execution and account reads (alpaca-py), shared by the trader and the Telegram bot.

Lumibot keeps scheduling, calendar and lifecycle; orders go through here so both processes share one
code path and one paper guard, and so closes can be sequenced (cancel bracket legs, wait, then sell).
DRY_RUN is enforced here: in dry-run mode nothing is ever submitted to Alpaca.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from lab.config import NY, assert_paper_client
from lab.risk_guards import AccountSnapshot

CLOSE_PREFIX = "lab-close-"
ENTRY_PREFIX = "lab-entry-"
CANCEL_WAIT_S = 15
LIVE_LEG_STATUSES = {"new", "held", "accepted", "pending_new", "partially_filled", "pending_replace"}


@dataclass
class OrderResult:
    ok: bool
    status: str                 # submitted status from Alpaca, "dry_run", or "error"
    alpaca_order_id: str | None = None
    client_order_id: str | None = None
    error: str = ""


class PaperBroker:
    def __init__(self, trading_client: Any, data_client: Any, *, dry_run: bool, feed: str = "iex"):
        assert_paper_client(trading_client)
        self.trading = trading_client
        self.data = data_client
        self.dry_run = dry_run
        self.feed = feed

    # ------------------------------------------------------------------ reads
    def snapshot(self, now: datetime, orders_today: dict[str, int]) -> AccountSnapshot:
        from alpaca.trading.enums import QueryOrderStatus
        from alpaca.trading.requests import GetOrdersRequest

        acct = self.trading.get_account()
        positions = self.trading.get_all_positions()
        open_orders = self.trading.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, nested=False, limit=500))
        pending = set()
        for o in open_orders:
            side = str(getattr(o.side, "value", o.side))
            coid = o.client_order_id or ""
            # Working entries (any buy) and our own closes block new orders; bracket exit legs don't.
            if side == "buy" or coid.startswith(CLOSE_PREFIX):
                pending.add(o.symbol)
        return AccountSnapshot(
            now=now,
            equity=float(acct.equity),
            cash=float(acct.cash),
            start_of_day_equity=float(acct.last_equity or acct.equity),
            positions={p.symbol: float(p.qty) for p in positions},
            market_values={p.symbol: float(p.market_value) for p in positions},
            pending_orders=frozenset(pending),
            orders_today=dict(orders_today),
            market_open=bool(self.trading.get_clock().is_open),
        )

    def latest_price(self, ticker: str) -> float | None:
        from alpaca.data.enums import DataFeed
        from alpaca.data.requests import StockLatestTradeRequest

        trades = self.data.get_stock_latest_trade(StockLatestTradeRequest(symbol_or_symbols=ticker, feed=DataFeed(self.feed)))
        trade = trades.get(ticker)
        return float(trade.price) if trade else None

    def position_details(self) -> list[dict]:
        return [
            {"ticker": p.symbol, "qty": float(p.qty), "avg_entry": float(p.avg_entry_price),
             "price": float(p.current_price), "unrealized_pl": float(p.unrealized_pl), "market_value": float(p.market_value)}
            for p in self.trading.get_all_positions()
        ]

    # ------------------------------------------------------------------ writes
    def submit_bracket(self, ticker: str, qty: int, stop: float, take_profit: float, client_order_id: str) -> OrderResult:
        """Market entry + GTC take-profit/stop-loss legs, whole shares (verification.md V3/A10)."""
        if self.dry_run:
            return OrderResult(True, "dry_run", client_order_id=client_order_id)
        from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest, StopLossRequest, TakeProfitRequest

        req = MarketOrderRequest(
            symbol=ticker, qty=qty, side=OrderSide.BUY, time_in_force=TimeInForce.GTC, order_class=OrderClass.BRACKET,
            take_profit=TakeProfitRequest(limit_price=round(take_profit, 2)),
            stop_loss=StopLossRequest(stop_price=round(stop, 2)),
            client_order_id=client_order_id,
        )
        return self._submit(req, client_order_id)

    def close_position(self, ticker: str, qty: int, client_order_id: str) -> OrderResult:
        """Cancel the ticker's exit orders, wait until Alpaca frees the shares, then market-sell.

        A bracket's stop leg sits in status "held" and is not returned by open-order queries, yet it
        reserves the shares; so we cancel legs found via the parent orders too, and wait on the
        position's qty_available rather than on the open-order list.
        """
        if self.dry_run:
            return OrderResult(True, "dry_run", client_order_id=client_order_id)
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest

        try:
            if self._position_gone(ticker):
                # Already flat (e.g. the stop filled earlier in this iteration): nothing to sell, nothing exposed.
                return OrderResult(True, "already_flat", client_order_id=client_order_id)
            self._cancel_exit_orders(ticker)
            deadline = time.monotonic() + CANCEL_WAIT_S
            while self._qty_available(ticker) < qty:
                if time.monotonic() > deadline:
                    return OrderResult(False, "error", client_order_id=client_order_id,
                                       error="shares still reserved after cancelling exit orders; position may have no stop, check Alpaca")
                time.sleep(0.5)
        except Exception as exc:
            return OrderResult(False, "error", client_order_id=client_order_id,
                               error=f"cancel failed ({type(exc).__name__}: {exc}); position may have no stop, check Alpaca"[:300])
        req = MarketOrderRequest(symbol=ticker, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.DAY, client_order_id=client_order_id)
        return self._submit(req, client_order_id)

    def _cancel_exit_orders(self, ticker: str) -> None:
        from alpaca.trading.enums import QueryOrderStatus
        from alpaca.trading.requests import GetOrdersRequest

        ids = {o.id for o in self.trading.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, symbols=[ticker], nested=False))}
        recent = self.trading.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, symbols=[ticker], nested=True, limit=50))
        for o in recent:
            for leg in getattr(o, "legs", None) or []:
                if str(getattr(leg.status, "value", leg.status)) in LIVE_LEG_STATUSES:
                    ids.add(leg.id)
        for order_id in ids:
            try:
                self.trading.cancel_order_by_id(order_id)
            except Exception:
                pass      # already cancelled as the OCO sibling of another leg, or already done

    def _position_gone(self, ticker: str) -> bool:
        try:
            self.trading.get_open_position(ticker)
            return False
        except Exception as exc:
            if "position does not exist" in str(exc) or "40410000" in str(exc):
                return True
            raise

    def _qty_available(self, ticker: str) -> float:
        p = self.trading.get_open_position(ticker)
        available = getattr(p, "qty_available", None)
        return float(available if available is not None else p.qty)

    def flatten_all(self) -> list[dict]:
        """Cancel everything and close all positions (Telegram /flatten). Ignores DRY_RUN on purpose:
        the operator explicitly confirmed it, and it only ever reduces exposure."""
        responses = self.trading.close_all_positions(cancel_orders=True)
        return [{"symbol": getattr(r, "symbol", None), "status": getattr(r, "status", None)} for r in responses]

    def _submit(self, req: Any, client_order_id: str) -> OrderResult:
        try:
            order = self.trading.submit_order(order_data=req)
        except Exception as exc:
            if "client_order_id must be unique" in str(exc):
                # Same decision already submitted (e.g. iteration re-run after a restart): report the existing order.
                try:
                    existing = self.trading.get_order_by_client_id(client_order_id)
                    return OrderResult(True, str(getattr(existing.status, "value", existing.status)), str(existing.id), client_order_id,
                                       error="duplicate submit ignored")
                except Exception:
                    pass
            return OrderResult(False, "error", client_order_id=client_order_id, error=f"{type(exc).__name__}: {exc}"[:300])
        return OrderResult(True, str(getattr(order.status, "value", order.status)), str(order.id), client_order_id)

    def refresh_orders(self, journal) -> int:
        """Pull status/fills for journal orders that aren't final yet. Returns how many were updated."""
        n = 0
        for row in journal.open_journal_orders():
            try:
                o = self.trading.get_order_by_id(row["alpaca_order_id"])
            except Exception:
                continue
            journal.update_order(
                row["alpaca_order_id"], status=str(getattr(o.status, "value", o.status)),
                filled_qty=float(o.filled_qty or 0), avg_fill_price=float(o.filled_avg_price) if o.filled_avg_price else None,
                filled_ts=o.filled_at.astimezone(NY).isoformat(timespec="seconds") if o.filled_at else None,
            )
            n += 1
        return n

    def ensure_long_only(self) -> bool:
        """Set the account to long-only (no_shorting) if it isn't already (verification.md A9). Returns final state."""
        conf = self.trading.get_account_configurations()
        if not conf.no_shorting:
            conf.no_shorting = True
            conf = self.trading.set_account_configurations(conf)
        return bool(conf.no_shorting)


def client_order_id(prefix: str, ticker: str, bar_end: datetime) -> str:
    """Deterministic per (action, ticker, decision bar). If a restart re-runs the same iteration, Alpaca
    rejects the duplicate client_order_id instead of placing a second order."""
    return f"{prefix}{ticker}-{bar_end:%Y%m%d-%H%M}"
