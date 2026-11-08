"""Alert types and enqueue helpers. The Telegram bot (Process B) drains the alerts table."""

from __future__ import annotations

from datetime import datetime, timedelta

from lab.config import NY

CRITICAL, WARNING, INFO = "critical", "warning", "info"

# type -> minimum minutes between two alerts of that type (None = never throttle)
THROTTLE_MINUTES = {
    "capacity_exhausted": 60,
    "daily_loss_limit": 24 * 60,
    "iteration_overrun": 60,
    "parse_failure_streak": 60,
    "broker_error": 15,
    "trader_started": None,
    "heartbeat_missing": 60,
    "budget_cap": 24 * 60,
    "unauthorized": 60,
    "trader_stopped": None,
    "flatten": None,
    "earnings_unavailable": 24 * 60,
    "preflight_failed": 60,
}


def raise_alert(journal, type_: str, message: str, severity: str = CRITICAL, *, now: datetime | None = None) -> bool:
    """Enqueue unless an alert of the same type was raised within its throttle window. Returns True if enqueued."""
    now = now or datetime.now(NY)
    window = THROTTLE_MINUTES.get(type_)
    if window:
        last = journal.last_alert_ts(type_)
        if last and now - last < timedelta(minutes=window):
            return False
    journal.enqueue_alert(severity, type_, message)
    return True
