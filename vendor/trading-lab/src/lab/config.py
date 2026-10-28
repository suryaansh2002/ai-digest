"""Config loading and the paper-only guard.

Every Alpaca trading client in this project must be created through
`paper_trading_client()` (or checked with `assert_paper_client()`), so there is
exactly one place that decides which endpoint we talk to, and it only knows paper.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from dotenv import load_dotenv

# TRADING_HOME: the trading-lab checkout (config.yaml, vendor/QuantHarness). Defaults to this source tree;
# set it when the package is pip-installed elsewhere (ai-digest's Docker image: /app/vendor/trading-lab).
ROOT = Path(os.environ.get("TRADING_HOME") or Path(__file__).resolve().parents[2])
CONFIG_PATH = ROOT / "config.yaml"
ENV_PATH = ROOT / ".env"

NY = ZoneInfo("America/New_York")
PAPER_TRADING_URL = "https://paper-api.alpaca.markets"


class LiveTradingRefused(RuntimeError):
    """Raised whenever anything points at a non-paper Alpaca endpoint."""


def load_env(path: Path = ENV_PATH) -> None:
    # override=False: real environment variables (e.g. from Docker) win over .env.
    load_dotenv(path, override=False)


def _to_namespace(value: Any) -> Any:
    if isinstance(value, dict):
        return SimpleNamespace(**{k: _to_namespace(v) for k, v in value.items()})
    if isinstance(value, list):
        return [_to_namespace(v) for v in value]
    return value


def load_config(path: Path = CONFIG_PATH) -> SimpleNamespace:
    with open(path) as f:
        raw = yaml.safe_load(f)
    if raw["run"]["timezone"] != "America/New_York":
        raise ValueError("run.timezone must be America/New_York")
    return _to_namespace(raw)


def env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    return default if not raw else raw in ("1", "true", "yes", "on")


def dry_run() -> bool:
    """TRADING_DRY_RUN, default TRUE: real paper orders only when explicitly set to false."""
    return env_flag("TRADING_DRY_RUN", True)


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set (see .env.example)")
    return value


def require_paper_env() -> tuple[str, str]:
    """Return (key, secret) only if the environment explicitly declares paper mode.

    Stricter than Lumibot, which treats a missing ALPACA_IS_PAPER as paper.
    """
    flag = os.environ.get("ALPACA_IS_PAPER", "").strip().lower()
    if flag != "true":
        raise LiveTradingRefused(f"ALPACA_IS_PAPER must be exactly 'true' (got {flag!r}). Paper trading only.")
    return require_env("ALPACA_API_KEY"), require_env("ALPACA_API_SECRET")


def assert_paper_client(client: Any) -> None:
    """Hard-fail unless an alpaca-py TradingClient (or Lumibot's broker.api) targets paper."""
    base = getattr(client, "_base_url", None)
    base = str(getattr(base, "value", base) or "").rstrip("/")
    if base != PAPER_TRADING_URL:
        raise LiveTradingRefused(f"Alpaca trading endpoint is {base!r}, expected {PAPER_TRADING_URL}")


HTTP_TIMEOUT_S = 20.0


def with_http_timeout(client, timeout_s: float = HTTP_TIMEOUT_S):
    """alpaca-py's requests session has no timeout, so a stalled socket blocks the caller forever
    (it stalled a whole round on 2026-10-27). Give every request one; a timeout raises like any other error."""
    from functools import partial

    session = client._session
    session.request = partial(session.request, timeout=timeout_s)
    return client


def paper_trading_client():
    from alpaca.trading.client import TradingClient

    key, secret = require_paper_env()
    client = with_http_timeout(TradingClient(key, secret, paper=True))
    assert_paper_client(client)
    return client
