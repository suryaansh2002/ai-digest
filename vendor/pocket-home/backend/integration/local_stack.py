"""Session-owned Supabase services with real Auth, PostgREST and Storage APIs."""

import json
import os
import random
import re
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from uuid import uuid4

import httpx
import psycopg

from .migrations import migration_files
from .safety import (
    isolated_environment,
    stop_arguments,
    validate_project_id,
    validate_status,
)
from .startup import retry_port_conflicts

BACKEND = Path(__file__).resolve().parents[1]
CLI = BACKEND.parent / "frontend/node_modules/supabase/dist/supabase.js"
EXCLUDED = "realtime,imgproxy,mailpit,postgres-meta,studio,edge-runtime,logflare,vector,supavisor"


# Below the ranges that operating systems hand out to outgoing connections (Linux from 32768, macOS and Windows from
# 49152): a port chosen there is much less likely to be taken between choosing it and Docker publishing it.
PORT_RANGE = (20000, 32000)


def unused_ports(count: int) -> list[int]:
    """Reserve different free ports together on every interface (as Docker publishes them), then release them
    immediately before startup. Falls back to operating-system assigned ports if the range is exhausted."""
    held: list[socket.socket] = []
    try:
        for port in random.sample(range(*PORT_RANGE), 400):
            if len(held) == count:
                break
            candidate = socket.socket()
            try:
                candidate.bind(("0.0.0.0", port))
            except OSError:
                candidate.close()
                continue
            held.append(candidate)
        if len(held) < count:
            for listener in held:
                listener.close()
            held = []
            for _ in range(count):
                listener = socket.socket()
                listener.bind(("127.0.0.1", 0))
                held.append(listener)
        return [listener.getsockname()[1] for listener in held]
    finally:
        for listener in held:
            listener.close()


def wait_for_containers_gone(
    project_id: str,
    timeout: float = 20,
    run=subprocess.run,
    sleep=time.sleep,
    now=time.monotonic,
) -> bool:
    """After a stop, wait until no container of this disposable project remains, so its ports are really free
    before the next stack starts. Never raises: a slow Docker only costs the wait."""
    deadline = now() + timeout
    while True:
        try:
            listed = run(
                ["docker", "ps", "-aq", "--filter", f"name={project_id}"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        if listed.returncode == 0 and not listed.stdout.strip():
            return True
        if now() >= deadline:
            return False
        sleep(1)


def redact(text: str) -> str:
    text = re.sub(r"eyJ[A-Za-z0-9_.-]+", "<redacted-jwt>", text)
    text = re.sub(r"sb_(?:secret|publishable)_[A-Za-z0-9_-]+", "<redacted-key>", text)
    return re.sub(r"postgres(?:ql)?://[^\s]+", "<redacted-database-url>", text)


def run_cli(workdir: Path, arguments: list[str], timeout: int = 600) -> str:
    if not CLI.is_file():
        raise RuntimeError(
            "Install frontend dependencies with npm ci before integration tests"
        )
    # Local commands never need account credentials or the application's environment.
    env = isolated_environment(os.environ)
    command = ["node", str(CLI), *arguments, "--workdir", str(workdir), "--yes"]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"Local Supabase {arguments[0]} failed: "
            f"{redact(result.stderr[-3000:] + chr(10) + result.stdout[-3000:])}"
        )
    return result.stdout


@dataclass
class Actor:
    id: str
    token: str = field(repr=False)


@dataclass
class LocalStack:
    project_id: str
    api_url: str
    db_url: str = field(repr=False)
    anon_key: str = field(repr=False)
    service_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    workdir: Path = field(repr=False, kw_only=True)

    def apply_pending_migrations(self) -> None:
        """Run the pinned CLI against this run's local project, never a linked DB."""
        run_cli(self.workdir, ["migration", "up", "--local"])

    def request(
        self,
        method: str,
        path: str,
        *,
        actor: Actor | None = None,
        admin: bool = False,
        **kwargs,
    ) -> httpx.Response:
        if not path.startswith(("/auth/v1/", "/rest/v1/", "/storage/v1/")):
            raise ValueError("Only relative local Supabase API paths are permitted")
        key = self.service_key if admin else self.anon_key
        token = self.service_key if admin else actor.token if actor else self.anon_key
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {token}",
            **kwargs.pop("headers", {}),
        }
        return httpx.request(
            method,
            self.api_url + path,
            headers=headers,
            timeout=20,
            trust_env=False,
            **kwargs,
        )

    def connect(self, *, autocommit: bool = True):
        # Status and Docker port ownership were verified before this object was created.
        return psycopg.connect(
            self.db_url,
            autocommit=autocommit,
            connect_timeout=5,
            options="-c statement_timeout=12000 -c lock_timeout=10000",
        )

    def sql(self, query: str, params=()):
        with self.connect() as connection:
            cursor = connection.execute(query, params)
            return cursor.fetchall() if cursor.description else []

    def new_actor(self) -> Actor:
        email = f"integration-{uuid4().hex}@example.test"
        password = f"test-{uuid4().hex}-Password1!"
        response = self.request(
            "POST",
            "/auth/v1/admin/users",
            admin=True,
            json={
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"display_name": "Test person"},
            },
        )
        assert response.status_code in (200, 201), (
            f"Create test user: {response.status_code}"
        )
        user_id = response.json()["id"]
        response = self.request(
            "POST",
            "/auth/v1/token?grant_type=password",
            json={"email": email, "password": password},
        )
        assert response.status_code == 200, f"Sign in test user: {response.status_code}"
        return Actor(user_id, response.json()["access_token"])


@contextmanager
def disposable_stack(*, realtime: bool = False, migration_through: str | None = None):
    with retry_port_conflicts(
        lambda: _owned_stack(realtime=realtime, migration_through=migration_through)
    ) as local:
        yield local


@contextmanager
def _owned_stack(*, realtime: bool, migration_through: str | None):
    migrations = migration_files(
        BACKEND / "supabase/migrations", through=migration_through
    )
    subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        capture_output=True,
        timeout=30,
        check=True,
    )
    project_id = f"pocket-test-{uuid4().hex[:12]}"
    validate_project_id(project_id)
    api_port, db_port, shadow_port = unused_ports(3)
    with TemporaryDirectory(prefix="pocket-home-integration-") as directory:
        workdir = Path(directory).resolve()
        # TemporaryDirectory will recursively remove only this verified child of the OS temp directory.
        if workdir.parent != Path(gettempdir()).resolve():
            raise RuntimeError("Unexpected integration working directory")
        supabase = workdir / "supabase"
        supabase.mkdir()
        config = (BACKEND / "integration/supabase.toml").read_text(encoding="utf-8")
        for name, value in {
            "PROJECT_ID": project_id,
            "API_PORT": api_port,
            "DB_PORT": db_port,
            "SHADOW_PORT": shadow_port,
        }.items():
            config = config.replace(f"__{name}__", str(value))
        (supabase / "config.toml").write_text(config, encoding="utf-8")
        migration_dir = supabase / "migrations"
        migration_dir.mkdir()
        for migration in migrations:
            shutil.copyfile(migration, migration_dir / migration.name)
        shutil.copyfile(BACKEND / "supabase/seed_catalog.sql", supabase / "seed.sql")
        print(
            f"Starting disposable Supabase project {project_id}; first run may download images.",
            flush=True,
        )
        try:
            excluded = EXCLUDED.split(",")
            if realtime:
                excluded.remove("realtime")
            run_cli(workdir, ["start", "--exclude", ",".join(excluded)])
            status = json.loads(
                run_cli(workdir, ["status", "--output", "json"], timeout=30)
            )
            validate_status(status, api_port, db_port)
            # Ensure SQL points to the database container this run owns, not another local project.
            container = f"supabase_db_{project_id}"
            result = subprocess.run(
                [
                    "docker",
                    "inspect",
                    "--format",
                    "{{json .NetworkSettings.Ports}}",
                    container,
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            published = json.loads(result.stdout).get("5432/tcp", [])
            if not any(int(binding["HostPort"]) == db_port for binding in published):
                raise RuntimeError(
                    "Integration database port does not belong to this run"
                )
            yield LocalStack(
                project_id,
                status["API_URL"].rstrip("/"),
                status["DB_URL"],
                status["ANON_KEY"],
                status["SERVICE_ROLE_KEY"],
                status["SECRET_KEY"],
                workdir=workdir,
            )
        finally:
            print(f"Stopping only disposable project {project_id}.", flush=True)
            run_cli(workdir, stop_arguments(project_id), timeout=90)
            wait_for_containers_gone(project_id)
