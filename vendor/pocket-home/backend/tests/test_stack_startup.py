"""Startup retry boundaries without Docker, network or integration dependencies."""

from contextlib import contextmanager

import pytest

from integration import startup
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


@pytest.fixture(autouse=True)
def no_real_pauses(monkeypatch):
    monkeypatch.setattr(startup.time, "sleep", lambda seconds: None)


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


def test_repeated_collisions_stop_after_five_cleaned_attempts():
    events = []
    with (
        pytest.raises(RuntimeError, match="address already in use"),
        retry_port_conflicts(factory(events, [RuntimeError(PORT_RACE)] * 6)),
    ):
        pytest.fail("No failed startup may enter the test body")
    assert events == [
        (action, n) for n in (1, 2, 3, 4, 5) for action in ("start", "stop")
    ]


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


def test_each_retry_waits_longer_so_docker_can_give_the_ports_back():
    pauses = []
    events = []
    failures = [RuntimeError(PORT_RACE)] * 3
    with retry_port_conflicts(factory(events, failures), sleep=pauses.append) as local:
        assert local == 4
    assert pauses == [2, 4, 6]


def test_a_collision_is_recognised_in_the_wording_docker_really_uses():
    real = (
        "Local Supabase start failed: WARN: config section [inbucket] is deprecated\n"
        "Starting database...\nStopping containers...\n\n"
        '{"_tag":"Error","error":{"code":"ContainerStartError","message":"failed to start '
        'docker container \\"supabase_db_pocket-test-5491fd01ad47\\": Error response from daemon: '
        "driver failed programming external connectivity on endpoint supabase_db_pocket-test-5491fd01ad47 "
        "(131bad90): failed to bind port 0.0.0.0:58676/tcp: listen tcp4 0.0.0.0:58676: bind: "
        'address already in use"}}'
    )
    assert startup.port_was_taken(RuntimeError(real)) is True


def test_ports_come_from_below_the_range_operating_systems_use_for_connections():
    from integration.local_stack import PORT_RANGE, unused_ports

    for _ in range(20):
        ports = unused_ports(3)
        assert len(set(ports)) == 3
        assert all(PORT_RANGE[0] <= port < PORT_RANGE[1] for port in ports)


def test_ports_fall_back_to_operating_system_ones_if_the_range_is_unusable(monkeypatch):
    from integration import local_stack

    monkeypatch.setattr(local_stack, "PORT_RANGE", (20000, 20000 + 400))
    original = local_stack.socket.socket
    taken = []

    class Busy:
        """A socket that refuses to bind any 0.0.0.0 port, as if the whole range were in use."""

        def __init__(self):
            self._real = original()

        def bind(self, address):
            if address[0] == "0.0.0.0":
                raise OSError("in use")
            self._real.bind(address)
            taken.append(address)

        def getsockname(self):
            return self._real.getsockname()

        def close(self):
            self._real.close()

    monkeypatch.setattr(local_stack.socket, "socket", Busy)
    ports = local_stack.unused_ports(2)
    assert len(set(ports)) == 2 and all(port > 0 for port in ports)


def test_waiting_for_a_stopped_stack_ends_when_its_containers_are_gone():
    from integration.local_stack import wait_for_containers_gone

    answers = iter(["abc123\n", "abc123\n", ""])
    sleeps = []

    def fake_run(command, **kw):
        assert (
            command[:3] == ["docker", "ps", "-aq"] and "name=pocket-test-x" in command
        )
        return type("Result", (), {"returncode": 0, "stdout": next(answers)})()

    assert (
        wait_for_containers_gone("pocket-test-x", run=fake_run, sleep=sleeps.append)
        is True
    )
    assert sleeps == [1, 1]


def test_waiting_gives_up_quietly_after_the_timeout_or_if_docker_cannot_be_asked():
    from integration.local_stack import wait_for_containers_gone

    clock = iter([0, 5, 10, 25])

    def busy(command, **kw):
        return type("Result", (), {"returncode": 0, "stdout": "still-here\n"})()

    assert (
        wait_for_containers_gone(
            "p", timeout=20, run=busy, sleep=lambda s: None, now=lambda: next(clock)
        )
        is False
    )

    def broken(command, **kw):
        raise OSError("docker missing")

    assert wait_for_containers_gone("p", run=broken, sleep=lambda s: None) is False
