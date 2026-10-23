"""Pure scheduling/monitoring rules for the ops bot (no Telegram, no network): testable in isolation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

LIVENESS_STALE = timedelta(minutes=5)       # trader writes "trader" every 60 s
STARTUP_GRACE = timedelta(minutes=30)       # first iteration starts 09:31 and completes ~10-15 min later
PRE_OPEN_GRACE = timedelta(minutes=60)      # still send a late pre-open digest (e.g. bot restarted) within this
POST_CLOSE_GRACE = timedelta(hours=4)


@dataclass(frozen=True)
class Session:
    day: date
    open: datetime
    close: datetime

    @property
    def early_close(self) -> bool:
        return self.close.hour < 16


def heartbeat_problem(now: datetime, session: Session | None, liveness: datetime | None,
                      iteration: datetime | None, cadence_minutes: int = 60, *,
                      running: bool = False, started_at: datetime | None = None) -> str | None:
    """Message describing a trader health problem during market hours, else None.

    `iteration` is when the last iteration that ran finished (complete, or cut short by its deadline). While one is running, or within STARTUP_GRACE
    of a (re)start such as a mid-session deploy, a missing completion is expected, not a problem.
    """
    if session is None or not (session.open + timedelta(minutes=5) <= now <= session.close):
        return None
    if liveness is None or now - liveness > LIVENESS_STALE:
        age = "never" if liveness is None else f"{(now - liveness).seconds // 60} min ago"
        return f"Trader heartbeat missing (last seen {age}) during market hours. Is Process A running?"
    if running or (started_at is not None and now - started_at < STARTUP_GRACE):
        return None
    if now - session.open > STARTUP_GRACE and (iteration is None or iteration < session.open):
        return "Trader is alive but no iteration has run since the open."
    if iteration is not None and now - iteration > timedelta(minutes=2 * cadence_minutes):
        return f"No iteration has run for {(now - iteration).seconds // 60} min (cadence {cadence_minutes} min)."
    return None


def due_digests(now: datetime, session: Session | None, sent: set[str], *, pre_minutes: int = 30, post_minutes: int = 30) -> list[str]:
    """Digest keys ('pre:YYYY-MM-DD' / 'post:YYYY-MM-DD') that should be sent now. None on holidays/weekends."""
    if session is None:
        return []
    due = []
    pre_at = session.open - timedelta(minutes=pre_minutes)
    post_at = session.close + timedelta(minutes=post_minutes)
    if pre_at <= now < session.open + PRE_OPEN_GRACE and f"pre:{session.day}" not in sent:
        due.append(f"pre:{session.day}")
    if post_at <= now < post_at + POST_CLOSE_GRACE and f"post:{session.day}" not in sent:
        due.append(f"post:{session.day}")
    return due


def flatten_confirm_valid(requested_at: datetime | None, now: datetime, window_s: int = 60) -> bool:
    return requested_at is not None and timedelta(0) <= now - requested_at <= timedelta(seconds=window_s)


ITERATION_MINUTE = 31      # lab.service schedules iterations at :31 ET, 09:31-15:31, inside the session


def next_iteration_time(now: datetime, sessions: list[Session]) -> datetime | None:
    """Next scheduled iteration slot: the next :31 that falls inside a session (sessions in date order)."""
    for s in sessions:
        slot = s.open.replace(minute=ITERATION_MINUTE, second=0, microsecond=0)
        if slot < s.open:
            slot += timedelta(hours=1)
        while slot < s.close:
            if slot > now:
                return slot
            slot += timedelta(hours=1)
    return None
