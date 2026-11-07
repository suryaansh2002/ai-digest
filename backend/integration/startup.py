"""Retry only a port race before a disposable stack has entered its test body."""

import re
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from typing import TypeVar

T = TypeVar("T")
MAX_START_ATTEMPTS = 3


def port_was_taken(error: RuntimeError) -> bool:
    message = str(error)
    return (
        message.startswith("Local Supabase start failed:")
        and re.search(r"failed to bind (host )?port", message) is not None
        and "address already in use" in message
    )


@contextmanager
def retry_port_conflicts(start: Callable[[], AbstractContextManager[T]]) -> Iterator[T]:
    """Each factory context must clean up its own failed startup before raising."""
    for attempt in range(MAX_START_ATTEMPTS):
        with ExitStack() as owned:
            try:
                local = owned.enter_context(start())
            except RuntimeError as error:
                if not port_was_taken(error) or attempt == MAX_START_ATTEMPTS - 1:
                    raise
                print(
                    "Disposable stack port was taken before startup; "
                    "retrying with a fresh owned project.",
                    flush=True,
                )
                continue
            # Keep the test body and successful-start cleanup outside the catch:
            # neither a failing assertion nor teardown may replay a test.
            yield local
            return
