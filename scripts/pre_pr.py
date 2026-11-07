"""Cross-platform local gate. Run from the backend test venv; never starts hosted jobs."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
BACKEND = ROOT / "backend"
UPGRADES = (
    "integration/test_house_upgrade_baseline.py",
    "integration/test_house_areas_upgrade.py",
    "integration/test_furniture_rotation_upgrade.py",
)


def steps(python: str, npm: str, fast: bool):
    jobs: list[tuple[str, Path, list[str]]] = []

    def front(name, *args):
        jobs.append((name, FRONTEND, [npm, "run", *args]))

    def back(name, *args):
        jobs.append((name, BACKEND, [python, "-m", *args]))

    for name in ("format:check", "lint", "typecheck", "catalog:check", "audio:check"):
        front(name, name)
    front("frontend coverage", "test:coverage", "--", "--maxWorkers=2")
    front("production build", "build")
    back("backend lint", "ruff", "check", ".", "../scripts/pre_pr.py")
    back(
        "backend format",
        "ruff",
        "format",
        "--check",
        "tests",
        "integration",
        "../scripts/pre_pr.py",
    )
    art_paths = (
        "../frontend/scripts/process_art.py",
        "../frontend/scripts/room_art.py",
        "../frontend/scripts/package_characters.py",
        "../frontend/scripts/wardrobe_art.py",
        "../frontend/scripts/build_wardrobe_proof.py",
        "../frontend/scripts/measure_wardrobe_proof.py",
        "../frontend/scripts/audit_bumblebee.py",
        "../frontend/scripts/review_character_baseline.py",
        "../frontend/scripts/tests",
    )
    back("art lint", "ruff", "check", *art_paths)
    back("art format", "ruff", "format", "--check", *art_paths)
    front("art exporter tests", "test:art")
    back(
        "backend coverage",
        "pytest",
        "--cov=pocket_home",
        "--cov-branch",
        "--cov-report=xml",
        "--cov-report=term-missing",
        "-q",
    )
    if fast:
        return jobs
    front("SQL suites", "test:db")
    # Fresh uses a session fixture; upgrades use independent module fixtures. Separate
    # processes prevent a retained fresh stack from overlapping upgrade stacks.
    back(
        "fresh integration",
        "pytest",
        "-c",
        "pytest-integration.ini",
        "integration",
        *(f"--ignore={path}" for path in UPGRADES),
        "-q",
        "-s",
    )
    for path in UPGRADES:
        back(
            Path(path).stem, "pytest", "-c", "pytest-integration.ini", path, "-q", "-s"
        )
    for browser in ("chromium", "webkit"):
        front(f"{browser} journeys", "e2e", "--", f"--project={browser}")
        front(f"{browser} art", "test:art:browser", "--", f"--project={browser}")
        front(f"{browser} audio", "test:audio:browser", "--", f"--project={browser}")
    return jobs


def unchanged_tree(commit: str) -> bool:
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=ROOT, text=True
    ).strip()
    return head == commit and not dirty


def configure_output(streams):
    # Redirected Windows streams can use cp1252; failure logs include Unicode.
    for stream in streams:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def main():
    configure_output((sys.stdout, sys.stderr))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip service/browser suites; insufficient for a PR",
    )
    parser.add_argument(
        "--list", action="store_true", help="List stages without starting any process"
    )
    args = parser.parse_args()
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        parser.error("npm is required; use the Node version in frontend/package.json")
    jobs = steps(sys.executable, npm, args.fast)
    if args.list:
        for name, _, command in jobs:
            print(f"{name}: {subprocess.list2cmdline(command)}")
        return 0
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    if (
        not args.fast
        and subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=ROOT, text=True
        ).strip()
    ):
        parser.error(
            "Commit tracked/untracked work before the full gate; the receipt must identify an exact clean commit"
        )
    if not args.fast:
        subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            check=True,
            capture_output=True,
            timeout=30,
        )
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["POCKET_TEST_PYTHON"] = sys.executable
    # The image environment can stay separate from application test dependencies.
    art_python = (
        ROOT
        / "art/raw/.venv-art"
        / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    env.setdefault(
        "POCKET_ART_PYTHON", str(art_python) if art_python.exists() else sys.executable
    )
    env["CI"] = (
        "1"  # Strict .only rejection in local test processes; no hosted service.
    )
    started = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logdir = FRONTEND / "test-results/pre-pr" / f"{commit[:12]}-{started}"
    logdir.mkdir(parents=True)
    report = {
        "commit": commit,
        "full": not args.fast,
        "started_utc": started,
        "passed": False,
        "stages": [],
    }
    receipt = logdir / "report.json"
    print(f"Local gate for {commit}; receipt: {receipt}", flush=True)
    try:
        for index, (name, cwd, command) in enumerate(jobs, 1):
            print(f"[{index}/{len(jobs)}] {name}", flush=True)
            begin = time.monotonic()
            logfile = logdir / f"{index:02d}.log"
            with logfile.open("w", encoding="utf-8") as output:
                result = subprocess.run(
                    command,
                    check=False,
                    cwd=cwd,
                    env=env,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            entry = {
                "name": name,
                "exit_code": result.returncode,
                "seconds": round(time.monotonic() - begin, 2),
                "log": str(logfile),
            }
            report["stages"].append(entry)
            print(
                f"  exit {result.returncode}, {entry['seconds']}s; {logfile}",
                flush=True,
            )
            if result.returncode:
                print(
                    logfile.read_text(encoding="utf-8", errors="replace")[-10000:],
                    flush=True,
                )
                return result.returncode
        if not args.fast and not unchanged_tree(commit):
            raise RuntimeError(
                "The head or working tree changed during verification; this receipt cannot qualify for a PR"
            )
        report["passed"] = True
        print(
            "Full local gate passed."
            if not args.fast
            else "Fast checks passed; service suites skipped, insufficient for a PR.",
            flush=True,
        )
        return 0
    finally:
        receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
