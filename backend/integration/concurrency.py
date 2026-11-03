"""Force overlap of two owned test requests without timing guesses."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest


def overlap(stack, lock_sql, params, actions):
    with ThreadPoolExecutor(max_workers=2) as executor:
        with stack.connect(autocommit=False) as locker:
            locker.execute(lock_sql, params)
            futures = [executor.submit(action) for action in actions]
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    waiting = stack.sql(
                        "select count(*) from pg_stat_activity where datname=current_database() and wait_event_type='Lock'"
                    )[0][0]
                    if waiting == 2:
                        break
                    time.sleep(
                        0.025
                    )  # Poll a database condition with a bounded deadline.
                else:
                    pytest.fail(
                        "Both independent requests must reach the held database lock"
                    )
            finally:
                locker.rollback()
        return [future.result(timeout=25) for future in futures]


def room_lock(home, actions):
    return overlap(
        home.stack,
        "select id from public.rooms where id=%s for update",
        (home.room["id"],),
        actions,
    )
