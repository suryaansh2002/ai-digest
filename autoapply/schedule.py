"""Active hours and the local day (2026-09-28).

Before this, `ScheduleConfig` existed in the config but nothing read it — the
loop ran around the clock — and the "today" counters (applied_today, the
daily-limit count) were in-process integers that never reset at midnight and
reset to zero on every restart. Now:

- the day is the owner's LOCAL day (`config.bot.timezone`), and the applied
  count for it is rebuilt from Mongo (`aa_db.count_applied_since`), so neither
  midnight nor a restart hands out a fresh quota early;
- when `config.bot.schedule.enabled`, the loop only searches and applies
  inside the configured days/hours (a window with start > end runs overnight).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def local_now(tz_name: str, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo(tz_name))


def local_day(tz_name: str, now: datetime | None = None) -> date:
    return local_now(tz_name, now).date()


def day_start_utc(tz_name: str, now: datetime | None = None) -> datetime:
    """UTC instant of local midnight at the start of the current local day."""
    local = local_now(tz_name, now)
    midnight = datetime.combine(local.date(), time(0, 0), tzinfo=local.tzinfo)
    return midnight.astimezone(timezone.utc)


def _parse_hhmm(value: str) -> time:
    hours, minutes = value.strip().split(":")
    return time(int(hours), int(minutes))


def in_active_window(schedule, tz_name: str, now: datetime | None = None) -> bool:
    """True when the bot may search/apply. Always True if the schedule is off."""
    if not getattr(schedule, "enabled", False):
        return True
    local = local_now(tz_name, now)
    start, end = _parse_hhmm(schedule.start_time), _parse_hhmm(schedule.end_time)
    days = {d.lower()[:3] for d in schedule.days_of_week}
    t = local.time()
    if start <= end:
        return DAY_NAMES[local.weekday()] in days and start <= t < end
    # Overnight window (e.g. 22:00-02:00): the part after midnight belongs to
    # the window that STARTED the previous day.
    if t >= start:
        return DAY_NAMES[local.weekday()] in days
    if t < end:
        return DAY_NAMES[(local.weekday() - 1) % 7] in days
    return False


def next_window_start(schedule, tz_name: str, now: datetime | None = None) -> datetime | None:
    """Local datetime the next active window opens (None if the schedule is
    off or lists no days) — for log/status messages only."""
    if not getattr(schedule, "enabled", False):
        return None
    local = local_now(tz_name, now)
    start = _parse_hhmm(schedule.start_time)
    days = {d.lower()[:3] for d in schedule.days_of_week}
    for offset in range(8):
        day = local.date() + timedelta(days=offset)
        candidate = datetime.combine(day, start, tzinfo=local.tzinfo)
        if candidate > local and DAY_NAMES[day.weekday()] in days:
            return candidate
    return None
