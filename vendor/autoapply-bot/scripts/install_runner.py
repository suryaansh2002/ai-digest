"""Install / remove the AutoApply runner as a macOS launchd agent (2026-10-02).

    .venv/bin/python scripts/install_runner.py               # install + start (or restart)
    .venv/bin/python scripts/install_runner.py --telegram    # ... and serve Telegram here
    .venv/bin/python scripts/install_runner.py --no-telegram # ... and stop serving Telegram
    .venv/bin/python scripts/install_runner.py --uninstall
    .venv/bin/python scripts/install_runner.py --status

--telegram makes the runner also poll Telegram (autoapply/telegram_poll.py),
so no webhook host is needed. Plain re-installs keep whichever you chose.

The agent starts scripts/runner.py at login and restarts it if it crashes
(KeepAlive). The runner logs to .autoapply_local/runner.log; launchd's own
output (startup crashes) goes to ~/Library/Logs/autoapply-runner.log. It only RUNS the loop when told to over
Telegram (/autoapply start) — installing it applies to nothing by itself.
"""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LABEL = "com.autoapply.runner"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
# launchd's own stdout/stderr go OUTSIDE the repo: launchd opens this file
# (and would chdir into WorkingDirectory) before starting the program, and a
# repo under ~/Desktop is privacy-protected — that failed with
# "78: EX_CONFIG". The runner chdirs itself and writes .autoapply_local/runner.log.
LOG = Path.home() / "Library" / "Logs" / "autoapply-runner.log"
DOMAIN = f"gui/{os.getuid()}"


def _installed_with_telegram() -> bool:
    try:
        return "--telegram" in plistlib.loads(PLIST.read_bytes()).get("ProgramArguments", [])
    except Exception:
        return False


def _plist(telegram: bool = False) -> dict:
    return {
        "Label": LABEL,
        "ProgramArguments": [str(REPO / ".venv" / "bin" / "python"),
                             str(REPO / "scripts" / "runner.py")]
                            + (["--telegram"] if telegram else []),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 30,          # crash-looping waits 30s between restarts
        # On SIGTERM the runner stops a running loop cleanly first (finishing
        # the Playwright step in flight, recording its outcome); launchd's
        # default 20s before SIGKILL could cut that short.
        "ExitTimeOut": 180,
        "ProcessType": "Background",
        "StandardOutPath": str(LOG),
        "StandardErrorPath": str(LOG),
        "EnvironmentVariables": {
            "PYTHONUNBUFFERED": "1",
            "PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        },
    }


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def _unload(timeout: float = 60) -> None:
    """bootout, then WAIT until launchd has really dropped the job — an
    immediate re-bootstrap fails with "5: Input/output error" while the old
    runner is still shutting down (it stops a running loop cleanly first)."""
    import time
    _launchctl("bootout", f"{DOMAIN}/{LABEL}")
    deadline = time.time() + timeout
    while time.time() < deadline and _launchctl("print", f"{DOMAIN}/{LABEL}").returncode == 0:
        time.sleep(0.5)


def install(telegram: bool | None = None) -> None:
    """`telegram`: True/False to set Telegram polling, None to keep the
    installed choice (off for a first install)."""
    if telegram is None:
        telegram = _installed_with_telegram()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    _unload()  # replace an older install
    PLIST.write_bytes(plistlib.dumps(_plist(telegram)))
    result = _launchctl("bootstrap", DOMAIN, str(PLIST))
    if result.returncode != 0:
        sys.exit(f"launchctl bootstrap failed: {result.stderr.strip()}")
    print(f"Installed and started {LABEL}\n  plist: {PLIST}\n  log:   {LOG}\n"
          f"  telegram: {'served here (polling)' if telegram else 'served elsewhere (webhook host)'}")


def uninstall() -> None:
    _unload()
    if PLIST.exists():
        PLIST.unlink()
    print(f"Removed {LABEL}")


def status() -> None:
    result = _launchctl("print", f"{DOMAIN}/{LABEL}")
    if result.returncode != 0:
        print("Not installed / not loaded.")
        return
    for line in result.stdout.splitlines():
        if any(k in line for k in ("state =", "pid =", "last exit code")):
            print(line.strip())
    print(f"telegram = {'polled here' if _installed_with_telegram() else 'served elsewhere'}")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--uninstall":
        uninstall()
    elif arg == "--status":
        status()
    elif arg in ("--telegram", "--no-telegram"):
        install(telegram=arg == "--telegram")
    elif arg:
        sys.exit(f"Unknown option {arg!r}. See the docstring: {__file__}")
    else:
        install()
