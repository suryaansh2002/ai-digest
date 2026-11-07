"""Startup retry boundaries without Docker, network or integration dependencies."""

from contextlib import contextmanager

import pytest

from integration.startup import retry_port_conflicts

PORT_RACE = (
    "Local Supabase start failed: failed to bind host port "
    "0.0.0.0:50290/tcp: address already in use"
)
# Docker Desktop on macOS words the same race without "host".
PORT_RACE_MAC = (
    "Local Supabase start failed: failed to bind port "
    "0.0.0.0:50290/tcp: address already in use"
)


def factory(events, failures=(), cleanup_error=None):
    attempts = iter(range(1, 10))

    @contextmanager
    def start():
        attempt = next(attempts)
        events.append(("start", attempt))
        try:
            if attempt <= len(failures):
                raise failures[attempt - 1]
            yield attempt
        finally:
            events.append(("stop", attempt))
            if cleanup_error:
                raise cleanup_error

    return start


def test_successful_start_is_entered_and_cleaned_once():
    events = []
    with retry_port_conflicts(factory(events)) as local:
        assert local == 1
        assert events == [("start", 1)]
    assert events == [("start", 1), ("stop", 1)]


def test_port_collision_is_cleaned_before_a_fresh_attempt():
    events = []
    with retry_port_conflicts(factory(events, [RuntimeError(PORT_RACE)])) as local:
        assert local == 2
        assert events == [("start", 1), ("stop", 1), ("start", 2)]
    assert events[-1] == ("stop", 2)


def test_repeated_collisions_stop_after_three_cleaned_attempts():
    events = []
    with (
        pytest.raises(RuntimeError, match="address already in use"),
        retry_port_conflicts(factory(events, [RuntimeError(PORT_RACE)] * 4)),
    ):
        pytest.fail("No failed startup may enter the test body")
    assert events == [(action, n) for n in (1, 2, 3) for action in ("start", "stop")]


@pytest.mark.parametrize(
    "message",
    [
        "Local Supabase start failed: unhealthy database",
        "Local Supabase start failed: failed to bind host port: permission denied",
        "Local Supabase start failed: failed to bind port: permission denied",
        "Application failed: failed to bind host port: address already in use",
    ],
)
def test_other_startup_failures_are_not_retried(message):
    events = []
    error = RuntimeError(message)
    with (
        pytest.raises(RuntimeError) as raised,
        retry_port_conflicts(factory(events, [error])),
    ):
        pytest.fail("Failed startup cannot enter the test body")
    assert raised.value is error
    assert events == [("start", 1), ("stop", 1)]


@pytest.mark.parametrize(
    "error", [RuntimeError(PORT_RACE), AssertionError("test failed")]
)
def test_errors_from_the_test_body_are_never_retried(error):
    events = []
    with (
        pytest.raises(type(error)) as raised,
        retry_port_conflicts(factory(events)),
    ):
        raise error
    assert raised.value is error
    assert events == [("start", 1), ("stop", 1)]


@pytest.mark.parametrize("startup_failures", [[], [RuntimeError(PORT_RACE)]])
def test_cleanup_failure_stops_instead_of_starting_another_stack(startup_failures):
    events = []
    cleanup_error = RuntimeError("Local Supabase stop failed: still running")
    with (
        pytest.raises(RuntimeError) as raised,
        retry_port_conflicts(factory(events, startup_failures, cleanup_error)),
    ):
        pass
    assert raised.value is cleanup_error
    assert events == [("start", 1), ("stop", 1)]


def test_port_collision_with_the_macos_wording_is_retried():
    events = []
    with retry_port_conflicts(factory(events, [RuntimeError(PORT_RACE_MAC)])) as local:
        assert local == 2
    assert events == [("start", 1), ("stop", 1), ("start", 2), ("stop", 2)]
