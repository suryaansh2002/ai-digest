import os

import pytest

from .homes import homes_for_stack
from .local_stack import LocalStack, disposable_stack


@pytest.fixture(autouse=True)
def local_environment(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("POCKET_", "VITE_", "SUPABASE_")) or key.upper() in {
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
        }:
            monkeypatch.delenv(key)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")


@pytest.fixture(scope="session")
def stack():
    with disposable_stack() as local:
        yield local


@pytest.fixture
def home_factory(stack: LocalStack):
    yield from homes_for_stack(stack)


@pytest.fixture(scope="module")
def upgrade_stack():
    """Never advance the rehearsal baseline when a new real migration appears."""
    with disposable_stack(migration_through="0010") as local:
        yield local


@pytest.fixture
def upgrade_home_factory(upgrade_stack: LocalStack):
    yield from homes_for_stack(upgrade_stack)


@pytest.fixture
def home(home_factory):
    return home_factory()
