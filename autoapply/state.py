"""Bot state machine — status, per-day counters, a wake-up signal, and the
login gate. Ported from the forked AutoApply's bot/state.py (pure
`threading`, no I/O).

`bot_state` at the bottom is the one shared instance for the whole process —
the bot loop thread (autoapply/bot_loop.py) waits on it; the Telegram
callback handler (autoapply/telegram_bridge.py) signals it from the FastAPI
event loop thread. `threading.Event` is safe to signal across threads.

2026-09-28: the in-memory REVIEW gate is gone. Reviews live in Mongo now
(autoapply/db.py "Review queue") and the loop never blocks on one; the
bridge records the decision and calls `notify_work()` so an approval is
applied promptly instead of at the next search cycle. The daily counters are
keyed to the owner's local day (`roll_day`) instead of never resetting.
"""
from __future__ import annotations

import threading
from datetime import date, datetime, timezone


class BotState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._status: str = "stopped"
        self._stop_flag: bool = False
        self._jobs_found_today: int = 0
        self._applied_today: int = 0
        self._start_time: datetime | None = None
        self._errors_today: int = 0
        self._day: date | None = None
        self._queued_this_run: int = 0
        # None = not checked yet this run; False = expired (LinkedIn applies
        # wait in the queue until the owner re-uploads a session).
        self.linkedin_session_ok: bool | None = None
        # time.monotonic() deadline: Indeed showed a challenge page ("Verify
        # you are human"), so it isn't contacted until then. NOT reset by
        # start(): a new run doesn't clear the flag on the IP.
        self.indeed_backoff_until: float = 0.0

        # Set when something needs the loop's attention now (an approval,
        # stop) — wakes it from idle sleep between search cycles.
        self._work_event = threading.Event()

        # Login gate — the loop blocks here (bounded) until the owner logs in
        self._login_event = threading.Event()
        self._login_decision: str | None = None  # "done" | "skip"
        self._awaiting_login: bool = False
        self._login_context: dict | None = None  # domain, portal_type, url

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def stop_flag(self) -> bool:
        with self._lock:
            return self._stop_flag

    @property
    def jobs_found_today(self) -> int:
        with self._lock:
            return self._jobs_found_today

    @property
    def applied_today(self) -> int:
        with self._lock:
            return self._applied_today

    @property
    def start_time(self) -> datetime | None:
        with self._lock:
            return self._start_time

    @property
    def errors_today(self) -> int:
        with self._lock:
            return self._errors_today

    @property
    def queued_this_run(self) -> int:
        with self._lock:
            return self._queued_this_run

    def increment_queued(self) -> None:
        with self._lock:
            self._queued_this_run += 1

    @property
    def day(self) -> date | None:
        with self._lock:
            return self._day

    @property
    def awaiting_login(self) -> bool:
        with self._lock:
            return self._awaiting_login

    @property
    def login_context(self) -> dict | None:
        with self._lock:
            return self._login_context

    def start(self) -> None:
        with self._lock:
            self._status = "running"
            self._stop_flag = False
            self._start_time = datetime.now(timezone.utc)
            self._queued_this_run = 0
            self.linkedin_session_ok = None
            self._work_event.clear()

    def pause(self) -> None:
        with self._lock:
            self._status = "paused"

    def set_status(self, status: str) -> None:
        with self._lock:
            if not self._stop_flag:
                self._status = status

    def stop(self) -> None:
        with self._lock:
            self._status = "stopped"
            self._stop_flag = True
            self._start_time = None
            self._login_event.set()
            self._work_event.set()

    def resume(self) -> None:
        with self._lock:
            self._status = "running"

    def increment_found(self) -> None:
        with self._lock:
            self._jobs_found_today += 1

    def increment_applied(self) -> None:
        with self._lock:
            self._applied_today += 1

    def sync_applied(self, count: int) -> None:
        """Today's count as Mongo has it. Only ever RAISES the in-memory
        count: a submission whose write failed is counted here but not yet
        in Mongo, and must still count against the limit."""
        with self._lock:
            self._applied_today = max(self._applied_today, count)

    def increment_errors(self) -> None:
        with self._lock:
            self._errors_today += 1

    def roll_day(self, today: date, applied_today: int) -> bool:
        """Start a new local day's counters if `today` differs from the
        current one. `applied_today` comes from Mongo (see
        autoapply/schedule.py). Returns True if the day changed."""
        with self._lock:
            if self._day == today:
                return False
            self._day = today
            self._jobs_found_today = 0
            self._errors_today = 0
            self._applied_today = applied_today
            return True

    def reset_daily(self) -> None:
        with self._lock:
            self._jobs_found_today = 0
            self._applied_today = 0
            self._errors_today = 0
            self._day = None

    # -- wake-up signal ---------------------------------------------------

    def notify_work(self) -> None:
        self._work_event.set()

    def wait_for_work(self, timeout: float) -> bool:
        """Sleep up to `timeout` seconds, returning early (True) if woken."""
        woke = self._work_event.wait(timeout)
        self._work_event.clear()
        return woke

    # -- login gate -------------------------------------------------------

    def begin_login_gate(self, domain: str, portal_type: str, url: str) -> None:
        """Signal that the bot is waiting for the user to log in manually."""
        with self._lock:
            self._login_event.clear()
            self._login_decision = None
            self._awaiting_login = True
            self._login_context = {
                "domain": domain,
                "portal_type": portal_type,
                "url": url,
            }

    def set_login_decision(self, decision: str) -> None:
        """decision: "done" (user logged in) or "skip" (skip this job)."""
        with self._lock:
            self._login_decision = decision
            self._awaiting_login = False
            self._login_context = None
            self._login_event.set()

    def wait_for_login(self, timeout: float | None = None) -> str:
        """Block until a login decision is set, stop is requested, or
        `timeout` seconds pass. Returns "done", "skip", "stop" or "timeout"."""
        decided = self._login_event.wait(timeout)
        with self._lock:
            if self._stop_flag:
                return "stop"
            if not decided:
                self._awaiting_login = False
                self._login_context = None
                return "timeout"
            return self._login_decision or "skip"

    def get_status_dict(self) -> dict:
        with self._lock:
            uptime_seconds = 0.0
            if self._start_time is not None:
                uptime_seconds = (datetime.now(timezone.utc) - self._start_time).total_seconds()
            return {
                "status": self._status,
                "stop_flag": self._stop_flag,
                "jobs_found_today": self._jobs_found_today,
                "applied_today": self._applied_today,
                "errors_today": self._errors_today,
                "start_time": self._start_time.isoformat() if self._start_time else None,
                "uptime_seconds": uptime_seconds,
                "awaiting_login": self._awaiting_login,
                "login_context": self._login_context,
            }


# One shared instance for the whole process — see module docstring.
bot_state = BotState()
