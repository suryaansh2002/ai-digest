"""Own the local services, disposable source copy and browser process as one run."""

import base64
import os
import shutil
import subprocess
import sys
import time
from contextlib import ExitStack, chdir, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from threading import Thread
from uuid import uuid4

import httpx
import uvicorn
from fastapi import FastAPI

from .browser_baseline import BASELINE_REVISION, export_baseline
from .browser_control import BrowserControl
from .e2e_select import split_set_argument
from .local_stack import BACKEND, disposable_stack, redact, unused_ports
from .safety import isolated_environment

FRONTEND = BACKEND.parent / "frontend"


def copy_source(source, target):
    source, target = Path(source), Path(target)
    if source.suffix in {".ts", ".tsx", ".js", ".json", ".css", ".html", ".md", ".svg"}:
        # Match a fresh checkout's .gitattributes LF policy without editing the workspace.
        target.write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
        )
    else:
        shutil.copyfile(source, target)
    return str(target)


@contextmanager
def source_copy(workdir, *, baseline=False):
    frontend = workdir / "frontend"
    if baseline:
        export_baseline(workdir)
    else:
        frontend.mkdir()
        for folder in ("src", "public"):
            shutil.copytree(
                FRONTEND / folder,
                frontend / folder,
                copy_function=copy_source,
                ignore=shutil.ignore_patterns(".env*"),
            )
        for name in ("index.html", "package.json", "tsconfig.json"):
            copy_source(FRONTEND / name, frontend / name)
        (workdir / "docs").mkdir()
        copy_source(BACKEND.parent / "docs/GUIDE.md", workdir / "docs/GUIDE.md")
    link = frontend / "node_modules"
    target = FRONTEND / "node_modules"
    if os.name == "nt":

        def quote(value):
            return "'" + str(value).replace("'", "''") + "'"

        script = f"$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path {quote(link)} -Target {quote(target)} | Out-Null"
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            check=True,
            capture_output=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    else:
        link.symlink_to(target, target_is_directory=True)
    try:
        yield frontend
    finally:
        # Remove the link itself, never recursively follow it into the workspace.
        if (
            link.parent.resolve() != frontend.resolve()
            or link.resolve() != target.resolve()
        ):
            raise RuntimeError("Unexpected browser dependency link")
        if os.name == "nt":
            os.rmdir(link)
        else:
            link.unlink()


@contextmanager
def process(command, *, cwd, env, log):
    with log.open("w", encoding="utf-8") as output:
        child = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)


def wait_http(url, *, child=None, headers=None, timeout=40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if child and child.poll() is not None:
            raise RuntimeError("An owned browser test server exited during startup")
        try:
            response = httpx.get(url, headers=headers, timeout=1, trust_env=False)
            if response.status_code == 200:
                return response
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise RuntimeError(f"Owned server did not become ready: {url}")


def main():
    # No personal dotenv/account settings may enter either browser builds or servers.
    clean_env = isolated_environment(os.environ)
    os.environ.clear()
    os.environ.update(clean_env)
    with (
        disposable_stack(realtime=True) as stack,
        TemporaryDirectory(prefix="pocket-home-browser-") as directory,
    ):
        workdir = Path(directory).resolve()
        if workdir.parent != Path(gettempdir()).resolve():
            raise RuntimeError("Unexpected browser test directory")
        logs = FRONTEND / "test-results" / "services" / stack.project_id
        logs.mkdir(parents=True, exist_ok=False)
        print(f"Browser service logs: {logs}", flush=True)
        dev_port, production_port, api_port = unused_ports(3)
        development = f"http://127.0.0.1:{dev_port}"
        production = f"http://127.0.0.1:{production_port}"
        api = f"http://127.0.0.1:{api_port}"
        os.environ.update(
            {
                "POCKET_SUPABASE_URL": stack.api_url,
                "POCKET_SUPABASE_ANON_KEY": stack.anon_key,
                "POCKET_SUPABASE_SERVICE_ROLE_KEY": stack.secret_key,
                "POCKET_CORS_ORIGINS": f"{development},{production}",
            }
        )
        from pocket_home.config import get_settings

        get_settings.cache_clear()
        with chdir(workdir):
            get_settings()  # Populate the actual settings cache, away from any personal .env.
            from pocket_home.main import create_app

            extras = create_app()
        app = FastAPI()
        app.mount("/pocket", extras)
        control = BrowserControl(stack)
        control.attach(app)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=api_port,
                log_level="warning",
                access_log=False,
            )
        )
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        env = isolated_environment(os.environ)
        env.update(
            {
                "VITE_SUPABASE_URL": stack.api_url,
                "VITE_SUPABASE_ANON_KEY": stack.anon_key,
                "VITE_ROOM_TIMEZONE": "UTC",
                "VITE_API_BASE_URL": f"{api}/pocket",
                "VITE_VAPID_PUBLIC_KEY": "",
                "POCKET_E2E_PROJECT": stack.project_id,
                "POCKET_E2E_APP_URL": development,
                "POCKET_E2E_PRODUCTION_URL": production,
                "POCKET_E2E_CONTROL_URL": api,
                "POCKET_E2E_CONTROL_TOKEN": control.token,
            }
        )
        # Personal POCKET_* variables never reach the browser run, so the part of the suite to run is an
        # argument of this harness (--set=canary|rest), passed on explicitly.
        e2e_set, playwright_args = split_set_argument(sys.argv[1:])
        if e2e_set:
            env["POCKET_E2E_SET"] = e2e_set
        vite = str(FRONTEND / "node_modules/vite/bin/vite.js")
        config = str(FRONTEND / "vite.e2e.config.ts")
        result = 1
        try:
            ready = wait_http(
                f"{api}/__test/health",
                headers={"Authorization": f"Bearer {control.token}"},
            )
            if ready.json()["project_id"] != stack.project_id:
                raise RuntimeError("Test control port belongs to another run")
            with source_copy(workdir) as source, ExitStack() as resources:

                def build(version=None, build_source=source):
                    built = subprocess.run(
                        ["node", vite, "build", str(build_source), "--config", config],
                        cwd=build_source,
                        env={
                            **env,
                            **(
                                {"POCKET_E2E_UPDATE_VERSION": version}
                                if version
                                else {}
                            ),
                        },
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=180,
                        check=False,
                    )
                    with (logs / "build.log").open("a", encoding="utf-8") as output:
                        output.write(redact(built.stdout + built.stderr))
                    if built.returncode:
                        raise RuntimeError(
                            f"Browser production build failed: {redact(built.stderr[-4000:])}"
                        )

                def publish_update():
                    version = f"browser-update-{uuid4().hex[:8]}"
                    build(version)
                    return version

                def publish_baseline():
                    # Keep the origin: the old service worker/cache must participate.
                    with (
                        TemporaryDirectory(prefix="baseline-", dir=workdir) as old,
                        source_copy(Path(old), baseline=True) as old_source,
                    ):
                        build(build_source=old_source)
                        shutil.copytree(
                            old_source / "dist", source / "dist", dirs_exist_ok=True
                        )
                    return BASELINE_REVISION

                build()
                control.publish_update = publish_update
                control.publish_baseline = publish_baseline
                for name, url, port, mode in (
                    ("development", development, dev_port, []),
                    ("production", production, production_port, ["preview"]),
                ):
                    child = resources.enter_context(
                        process(
                            [
                                "node",
                                vite,
                                *mode,
                                str(source),
                                "--config",
                                config,
                                "--host",
                                "127.0.0.1",
                                "--port",
                                str(port),
                                "--strictPort",
                            ],
                            cwd=source,
                            env=env,
                            log=logs / f"{name}.log",
                        )
                    )
                    wait_http(url, child=child)
                print(
                    "Disposable browser services ready; running Playwright.", flush=True
                )
                result = subprocess.run(
                    [
                        "node",
                        str(FRONTEND / "node_modules/@playwright/test/cli.js"),
                        "test",
                        *playwright_args,
                    ],
                    cwd=FRONTEND,
                    env=env,
                    timeout=1800,
                    check=False,
                ).returncode
        finally:
            try:
                for scope in list(control.scopes.values()):
                    control.cleanup(scope)
                remaining = stack.sql("""
                    select (select count(*) from auth.users),
                           (select count(*) from public.rooms),
                           (select count(*) from storage.objects where bucket_id='quest-photos')
                """)[0]
                if remaining != (0, 0, 0):
                    raise RuntimeError(
                        f"Browser cleanup left fixture users/rooms/uploads: {remaining}"
                    )
                print("Browser fixture accounts, rows and uploads cleaned.", flush=True)
            finally:
                server.should_exit = True
                thread.join(timeout=15)
                if thread.is_alive():
                    raise RuntimeError("Owned browser test API did not stop")
        return result


if __name__ == "__main__":
    raise SystemExit(main())
