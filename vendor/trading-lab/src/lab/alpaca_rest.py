"""Minimal Alpaca PAPER REST client (httpx) for the always-on service.

The service only needs account/positions/orders/calendar reads, portfolio history, SPY daily bars and
close-all (/flatten). alpaca-py would pull pandas + numpy into the long-lived process (measured
147 MB vs 73 MB for the service's deps), so the service uses this instead; the hourly trader child keeps
alpaca-py. The trading base URL is a constant: this client has no way to reach the live endpoint.
Responses are returned as plain dicts/lists (Alpaca's JSON).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import httpx

from lab.config import NY, PAPER_TRADING_URL, require_paper_env

DATA_URL = "https://data.alpaca.markets"


class AlpacaPaperRest:
    def __init__(self, timeout: float = 20.0):
        key, secret = require_paper_env()
        headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        self.trading = httpx.Client(base_url=PAPER_TRADING_URL, headers=headers, timeout=timeout)
        self.data = httpx.Client(base_url=DATA_URL, headers=headers, timeout=timeout)

    @staticmethod
    def _json(resp: httpx.Response) -> Any:
        resp.raise_for_status()
        return resp.json() if resp.content else None

    # ---- trading (paper)
    def account(self) -> dict:
        return self._json(self.trading.get("/v2/account"))

    def positions(self) -> list[dict]:
        return self._json(self.trading.get("/v2/positions"))

    def open_orders(self) -> list[dict]:
        return self._json(self.trading.get("/v2/orders", params={"status": "open", "limit": 100, "nested": "false"}))

    def exit_legs(self) -> list[dict]:
        """Live bracket exit legs, including the stop leg in status "held", which open-order queries omit."""
        legs = []
        for o in self._json(self.trading.get("/v2/orders", params={"status": "all", "nested": "true", "limit": 200})) or []:
            legs += [leg for leg in o.get("legs") or [] if leg.get("status") in ("new", "held", "accepted", "pending_new", "partially_filled")]
        return legs

    def clock(self) -> dict:
        return self._json(self.trading.get("/v2/clock"))

    def calendar(self, start: date, end: date) -> list[dict]:
        return self._json(self.trading.get("/v2/calendar", params={"start": start.isoformat(), "end": end.isoformat()}))

    def portfolio_history(self, period: str, timeframe: str = "1D") -> dict:
        return self._json(self.trading.get("/v2/account/portfolio/history", params={"period": period, "timeframe": timeframe}))

    def close_all_positions(self) -> list[dict]:
        """DELETE /v2/positions?cancel_orders=true: cancels all open orders, then closes every position."""
        return self._json(self.trading.delete("/v2/positions", params={"cancel_orders": "true"})) or []

    # ---- market data
    def daily_bars(self, symbol: str, start: datetime, end: datetime, feed: str = "sip") -> list[dict]:
        out, token = [], None
        while True:
            params = {"timeframe": "1Day", "start": start.isoformat(), "end": end.isoformat(), "feed": feed,
                      "adjustment": "all", "limit": 1000}
            if token:
                params["page_token"] = token
            body = self._json(self.data.get(f"/v2/stocks/{symbol}/bars", params=params))
            out += body.get("bars") or []
            token = body.get("next_page_token")
            if not token:
                return out


def parse_ts(value: str) -> datetime:
    """Alpaca RFC-3339 timestamp -> tz-aware NY datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(NY)


class ServiceBroker:
    """The service's broker view: reads + flatten over REST, labelled with the trader's DRY_RUN mode."""

    def __init__(self, rest: AlpacaPaperRest, *, dry_run: bool):
        self.rest = rest
        self.dry_run = dry_run

    def position_details(self) -> list[dict]:
        return [
            {"ticker": p["symbol"], "qty": float(p["qty"]), "avg_entry": float(p["avg_entry_price"]),
             "price": float(p["current_price"]), "unrealized_pl": float(p["unrealized_pl"]), "market_value": float(p["market_value"])}
            for p in self.rest.positions()
        ]

    def flatten_all(self) -> list[dict]:
        """Ignores DRY_RUN on purpose: the operator explicitly confirmed it and it only reduces exposure."""
        return [{"symbol": r.get("symbol"), "status": r.get("status")} for r in self.rest.close_all_positions()]
