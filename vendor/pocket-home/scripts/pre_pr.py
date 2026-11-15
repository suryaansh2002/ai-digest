"""Cross-platform local gate. Run from the backend test venv; never starts hosted jobs."""

import argparse
import json
import os
import re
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
    "integration/test_area_themes_upgrade.py",
)


def steps(python: str, npm: str, fast: bool):
    jobs: list[tuple[str, Path, list[str]]] = []

    def front(name, *args):
        jobs.append((name, FRONTEND, [npm, "run", *args]))

    def back(name, *args):
        jobs.append((name, BACKEND, [python, "-m", *args]))

    for name in (
        "format:check",
        "lint",
        "typecheck",
        "catalog:check",
        "audio:check",
        "objects:check",
    ):
        front(name, name)
    front("browser discovery", "e2e:list")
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
        "../frontend/scripts/build_object_review.py",
        "../frontend/scripts/build-object-assets.py",
        "../frontend/scripts/room_art.py",
        "../frontend/scripts/package_characters.py",
        "../frontend/scripts/package_character_poses.py",
        "../frontend/scripts/wardrobe_art.py",
        "../frontend/scripts/build_wardrobe_proof.py",
        "../frontend/scripts/measure_wardrobe_proof.py",
        "../frontend/scripts/audit_bumblebee.py",
        "../frontend/scripts/review_character_baseline.py",
        "../frontend/scripts/tests",
    )
    back("art lint", "ruff", "check", *art_paths)
    back("art format", "ruff", "format", "--check", *art_paths)
    # The cheap static stages end here: they all run even if one fails (see run_jobs).
    front("frontend coverage", "test:coverage", "--", "--maxWorkers=2")
    front("production build", "build", "--", "--config", "vite.e2e.config.ts")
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
    # The journeys that have failed most often (frontend/e2e/canary.json) run first, in both engines, so a bad
    # change fails in about three minutes instead of after the whole browser stage. The rest run later, each
    # journey exactly once.
    for browser in ("chromium", "webkit"):
        front(f"{browser} canary", "e2e", "--", f"--project={browser}", "--set=canary")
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
    back(
        "object state upgrade and races",
        "integration.object_state_check",
        "--output",
        "../frontend/test-results/object-state-gate",
    )
    for browser in ("chromium", "webkit"):
        front(f"{browser} journeys", "e2e", "--", f"--project={browser}", "--set=rest")
        front(f"{browser} art", "test:art:browser", "--", f"--project={browser}")
        front(f"{browser} audio", "test:audio:browser", "--", f"--project={browser}")
    return jobs


# Markdown that no build or test reads. docs/GUIDE.md is bundled into the app and checked by the catalogue sync,
# so a change to it is NOT docs-only.
NOT_DOCS_ONLY = {"docs/GUIDE.md"}


def is_docs_only_path(path: str) -> bool:
    """A Markdown file at the repository root or under docs/ that nothing builds or tests."""
    path = path.replace("\\", "/")
    if path in NOT_DOCS_ONLY or not path.endswith(".md"):
        return False
    return "/" not in path or path.startswith("docs/")


def docs_only(files: list[str]) -> bool:
    """True when there are changes and every one of them is a docs-only file."""
    return bool(files) and all(is_docs_only_path(name) for name in files)


def changed_files(base_ref: str = "origin/main") -> list[str] | None:
    """Files changed since the merge base with `base_ref`, or None when that cannot be worked out."""
    try:
        base = subprocess.check_output(
            ["git", "merge-base", "HEAD", base_ref],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        names = subprocess.check_output(
            ["git", "diff", "--name-only", f"{base}..HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, OSError):
        return None
    return [line for line in names.splitlines() if line]


def docs_only_steps(npm: str):
    """The cheap checks that still apply to a docs-only change."""
    return [
        (name, FRONTEND, [npm, "run", name])
        for name in ("format:check", "catalog:check")
    ]


def reusable_stages(receipt: dict, commit: str, names: list[str]) -> list[dict]:
    """The leading stages of an earlier receipt that passed on this exact commit and still match the stage list.

    Only a prefix can be reused: a run stops at its first failure, so everything before it passed.
    """
    if receipt.get("commit") != commit or receipt.get("mode", "full") != "full":
        return []
    reused: list[dict] = []
    for index, stage in enumerate(receipt.get("stages", [])):
        if (
            index >= len(names)
            or stage.get("name") != names[index]
            or stage.get("exit_code") != 0
        ):
            break
        reused.append(stage)
    return reused


def latest_receipt(logroot: Path, commit: str) -> tuple[Path, dict] | None:
    """The newest receipt for this exact commit (receipt folders are named <sha12>-<timestamp>)."""
    for folder in sorted(logroot.glob(f"{commit[:12]}-*"), reverse=True):
        path = folder / "report.json"
        try:
            return path, json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


# The cheap stages: they all run even if one fails, so every static error is reported in one pass, and the gate
# then stops before the long stages. Everything else stops at its first failure.
STATIC_STAGES = frozenset(
    {
        "format:check",
        "lint",
        "typecheck",
        "catalog:check",
        "audio:check",
        "objects:check",
        "browser discovery",
        "backend lint",
        "backend format",
        "art lint",
        "art format",
    }
)
# The machine was suspended during a stage if the wall clock ran this much further than the monotonic clock.
SLEEP_GAP_SECONDS = 60
SLEPT_EXIT = 75  # EX_TEMPFAIL: not a test result, run it again
# Stages whose result depends only on these paths. A stage that passed on identical git tree ids for them can be
# reused by a later commit. The browser stages and the frontend stages depend on the whole app, so never do.
REUSE_INPUTS = ("backend", "frontend/scripts", "frontend/package.json", "scripts")
REUSABLE_ACROSS_COMMITS = frozenset(
    {
        "backend coverage",
        "SQL suites",
        "fresh integration",
        *(Path(path).stem for path in UPGRADES),
        "object state upgrade and races",
    }
)


# A failed browser stage re-runs its failing journeys in isolation to say what kind of failure each one is.
CLASSIFY_REPEATS = 3
CLASSIFY_LIMIT = 8  # more failures than this in one stage points at the machine, not at individual journeys
_PLAYWRIGHT_FAILED = re.compile(r"^\s+\d+\) \[([\w-]+)\] › (\S+?):\d+:\d+ › (.+?)\s*$")
_PLAYWRIGHT_RESULT = re.compile(
    r"^\s+(✓|✘)\s+\d+ \[[\w-]+\] › (\S+?):\d+:\d+ › (.+?) \([\d.]+m?s\)\s*$"
)


def playwright_failures(text: str) -> list[tuple[str, str, str]]:
    """(browser, spec file, test title) for each failing journey in a Playwright log, once each."""
    found: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        match = _PLAYWRIGHT_FAILED.match(line)
        if match:
            browser, file, title = match.groups()
            item = (browser, file, title.split(" › ")[-1])
            if item not in found:
                found.append(item)
    return found


def rerun_command(
    npm: str, failing: list[tuple[str, str, str]], repeats: int
) -> list[str]:
    """One command that runs just these journeys, `repeats` times each, in the browser they failed in."""
    browser = failing[0][0]
    pattern = "|".join(re.escape(title) for _, _, title in failing)
    files = sorted({file for _, file, _ in failing})
    return [
        npm,
        "run",
        "e2e",
        "--",
        f"--project={browser}",
        f"--repeat-each={repeats}",
        "-g",
        pattern,
        *files,
    ]


def count_reruns(text: str) -> dict[tuple[str, str], list[int]]:
    """[passed, failed] per (spec file, test title) from a Playwright list-reporter log."""
    counts: dict[tuple[str, str], list[int]] = {}
    for line in text.splitlines():
        match = _PLAYWRIGHT_RESULT.match(line)
        if match:
            mark, file, title = match.groups()
            entry = counts.setdefault((file, title.split(" › ")[-1]), [0, 0])
            entry[0 if mark == "✓" else 1] += 1
    return counts


def describe_rerun(passed: int, failed: int) -> str:
    total = passed + failed
    if total == 0:
        return "not run again"
    if failed == total:
        return f"fails every time: failed {failed} of {total} reruns"
    if failed:
        return f"intermittent: failed {failed} of {total} reruns"
    return f"could not reproduce: passed {passed} of {total} reruns"


def classify_failures(
    failing: list[tuple[str, str, str]],
    npm: str,
    run_rerun,
    repeats: int = CLASSIFY_REPEATS,
) -> dict[str, str]:
    """Re-run the failing journeys together and describe each. `run_rerun(command) -> log text`."""
    text = run_rerun(rerun_command(npm, failing, repeats))
    counts = count_reruns(text)
    return {
        f"{browser} {file} › {title}": describe_rerun(
            *counts.get((file, title), [0, 0])
        )
        for browser, file, title in failing
    }


def parse_failures(text: str, limit: int = 40) -> list[str]:
    """The failing journeys and tests named in a stage log (Playwright, pytest and vitest), in order, once each."""
    found: list[str] = []
    patterns = (
        # Playwright:   1) [chromium] › e2e/x.spec.ts:12:1 › title
        (re.compile(r"^\s+\d+\) \[([\w-]+)\] › (.+?)\s*$"), "{0} {1}"),
        # pytest:  FAILED path::test - reason
        (re.compile(r"^FAILED (\S+)"), "{0}"),
        # vitest:   FAIL  |dom| tests/x.test.ts > suite > test
        (re.compile(r"^\s*FAIL\s+(.+?)\s*$"), "{0}"),
    )
    for line in text.splitlines():
        for pattern, template in patterns:
            match = pattern.match(line)
            if match:
                name = template.format(*match.groups())
                if name not in found:
                    found.append(name)
                break
    return found[:limit]


def input_fingerprint(paths=REUSE_INPUTS, root: Path | None = None) -> str | None:
    """The git tree ids of `paths` at HEAD joined into one string, or None when any cannot be read."""
    ids = []
    for path in paths:
        try:
            ids.append(
                subprocess.check_output(
                    ["git", "rev-parse", f"HEAD:{path}"],
                    cwd=root or ROOT,
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
            )
        except (subprocess.CalledProcessError, OSError):
            return None
    return ":".join(ids)


def find_reusable(
    logroot: Path, name: str, command: str, fingerprint: str | None, limit: int = 60
) -> tuple[Path, dict] | None:
    """The newest earlier passing entry for this stage with the same command and identical input ids."""
    if not fingerprint or name not in REUSABLE_ACROSS_COMMITS:
        return None

    def stamp(folder: Path) -> str:
        return folder.name.split("-", 1)[-1]

    folders = sorted(
        (f for f in logroot.glob("*-*") if f.is_dir()), key=stamp, reverse=True
    )[:limit]
    for folder in folders:
        path = folder / "report.json"
        try:
            receipt = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if receipt.get("mode", "full") != "full":
            continue
        for stage in receipt.get("stages", []):
            if (
                stage.get("name") == name
                and stage.get("exit_code") == 0
                and stage.get("inputs") == fingerprint
                and stage.get("command") == command
            ):
                return path, stage
    return None


def hold_awake(popen=subprocess.Popen) -> None:
    """On macOS keep the machine awake for the life of this process. Lid-closed sleep on battery cannot be held."""
    if sys.platform != "darwin" or not shutil.which("caffeinate"):
        return
    try:
        popen(
            ["caffeinate", "-dimsu", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def run_process(command, cwd, env, logfile: Path) -> int:
    with logfile.open("w", encoding="utf-8") as output:
        return subprocess.run(
            command,
            check=False,
            cwd=cwd,
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        ).returncode


def rerun_log(command, logdir: Path, stage: str, env) -> str:
    logfile = logdir / f"{stage.replace(' ', '-')}-rerun.log"
    run_process(command, FRONTEND, env, logfile)
    return logfile.read_text(encoding="utf-8", errors="replace")


def run_jobs(
    jobs,
    *,
    logdir: Path,
    report: dict,
    reused: list[dict],
    env,
    run=run_process,
    clock=lambda: (time.time(), time.monotonic()),
    fingerprint=input_fingerprint,
    reuse_from: Path | None = None,
    classify=None,
    emit=print,
) -> int:
    """Runs the stages in order; the exit code is the first failure's, SLEPT_EXIT if the machine slept in the
    failing stage, or 0. Static stages all run; any other stage stops the run at its first failure."""
    static_failed: list[tuple[str, int]] = []
    inputs = fingerprint() if reuse_from is not None else None
    for index, (name, cwd, command) in enumerate(jobs, 1):
        if index <= len(reused):
            emit(
                f"[{index}/{len(jobs)}] {name}: passed earlier on this commit, reused",
                flush=True,
            )
            continue
        if static_failed and name not in STATIC_STAGES:
            emit(
                f"Stopping before the long stages: {len(static_failed)} static stage(s) failed: "
                + ", ".join(stage for stage, _ in static_failed),
                flush=True,
            )
            return static_failed[0][1]
        text = subprocess.list2cmdline(command)
        hit = (
            find_reusable(reuse_from, name, text, inputs)
            if reuse_from is not None
            else None
        )
        if hit:
            path, earlier = hit
            commit12 = path.parent.name.split("-", 1)[0]
            emit(
                f"[{index}/{len(jobs)}] {name}: passed on {commit12} with identical inputs, reused",
                flush=True,
            )
            report["stages"].append(
                {
                    **earlier,
                    "reused": True,
                    "reused_from": earlier.get("reused_from", str(path)),
                }
            )
            continue
        emit(f"[{index}/{len(jobs)}] {name}", flush=True)
        wall0, mono0 = clock()
        logfile = logdir / f"{index:02d}.log"
        code = run(command, cwd, env, logfile)
        wall1, mono1 = clock()
        slept = max(0.0, (wall1 - wall0) - (mono1 - mono0))
        entry = {
            "name": name,
            "exit_code": code,
            "seconds": round(mono1 - mono0, 2),
            "log": str(logfile),
            "command": text,
        }
        if slept > SLEEP_GAP_SECONDS:
            entry["slept_seconds"] = round(slept)
        if inputs and name in REUSABLE_ACROSS_COMMITS:
            entry["inputs"] = inputs
        report["stages"].append(entry)
        emit(f"  exit {code}, {entry['seconds']}s; {logfile}", flush=True)
        if not code:
            continue
        log = logfile.read_text(encoding="utf-8", errors="replace")
        emit(log[-10000:], flush=True)
        failures = parse_failures(log)
        if failures:
            entry["failed_tests"] = failures
            emit(f"Failed in {name}:", flush=True)
            for failure in failures:
                emit(f"  {failure}", flush=True)
        if (
            classify
            and slept <= SLEEP_GAP_SECONDS
            and name.endswith(("journeys", "canary"))
        ):
            found = playwright_failures(log)
            if found and len(found) <= CLASSIFY_LIMIT:
                emit(
                    f"Re-running {len(found)} failing journey(s) {CLASSIFY_REPEATS} times each in isolation...",
                    flush=True,
                )
                entry["classification"] = classify(name, found)
                for title, verdict in entry["classification"].items():
                    emit(f"  {title}: {verdict}", flush=True)
            elif len(found) > CLASSIFY_LIMIT:
                entry["classification"] = {
                    "skipped": f"{len(found)} journeys failed: that many points at the machine or the "
                    "environment, not at individual journeys"
                }
                emit(f"  {entry['classification']['skipped']}", flush=True)
        if slept > SLEEP_GAP_SECONDS:
            report["inconclusive"] = {"stage": name, "slept_seconds": round(slept)}
            emit(
                f"INCONCLUSIVE: the machine slept for about {round(slept / 60)} minutes during '{name}', so "
                "its failures are not a test result. Rerun with --resume (it reuses the stages that passed).",
                flush=True,
            )
            return SLEPT_EXIT
        if name in STATIC_STAGES:
            static_failed.append((name, code))
            continue
        return code
    return static_failed[0][1] if static_failed else 0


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
    parser.add_argument(
        "--no-skip",
        action="store_true",
        help="Run the whole gate even when only docs-only Markdown files changed",
    )
    parser.add_argument(
        "--base",
        default="origin/main",
        help="Ref the docs-only check compares against (default origin/main)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse the stages that passed on this exact commit in the latest receipt and run from the first that did not",
    )
    parser.add_argument(
        "--no-reuse",
        action="store_true",
        help="Do not reuse backend and database stages that passed on identical inputs in an earlier receipt",
    )
    parser.add_argument(
        "--no-classify",
        action="store_true",
        help="Do not re-run failing browser journeys in isolation to classify them",
    )
    args = parser.parse_args()
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        parser.error("npm is required; use the Node version in frontend/package.json")
    mode = "fast" if args.fast else "full"
    files: list[str] | None = None
    if not args.fast and not args.no_skip:
        files = changed_files(args.base)
        if files is not None and docs_only(files):
            mode = "docs-only"
    jobs = (
        docs_only_steps(npm)
        if mode == "docs-only"
        else steps(sys.executable, npm, args.fast)
    )
    if args.list:
        if mode == "docs-only":
            print(f"docs-only change ({len(files or [])} files): only these stages run")
        for name, _, command in jobs:
            print(f"{name}: {subprocess.list2cmdline(command)}")
        return 0
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    if (
        mode != "fast"
        and subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=ROOT, text=True
        ).strip()
    ):
        parser.error(
            "Commit tracked/untracked work before the full gate; the receipt must identify an exact clean commit"
        )
    if mode == "full":
        subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            check=True,
            capture_output=True,
            timeout=30,
        )
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["POCKET_TEST_PYTHON"] = sys.executable
    # The build uses envDir:false and explicit public loopback values, never personal dotenv.
    env.update(
        {
            "VITE_SUPABASE_URL": "http://127.0.0.1:54321",
            "VITE_SUPABASE_ANON_KEY": "local-build-only",
            "VITE_API_BASE_URL": "http://127.0.0.1:8000",
            "VITE_ROOM_TIMEZONE": "UTC",
            "VITE_VAPID_PUBLIC_KEY": "",
        }
    )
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
        "mode": mode,
        "full": mode == "full",
        "started_utc": started,
        "passed": False,
        "stages": [],
    }
    if mode == "docs-only":
        report["changed_files"] = files
        report["skipped"] = (
            "code, service and browser stages: every changed file is Markdown that no build or test reads"
        )
    reused: list[dict] = []
    resumed_from = None
    if args.resume and mode == "full":
        found = latest_receipt(FRONTEND / "test-results/pre-pr", commit)
        if found:
            reused = reusable_stages(found[1], commit, [name for name, _, _ in jobs])
            resumed_from = str(found[0])
    receipt = logdir / "report.json"
    print(f"Local gate for {commit} ({mode}); receipt: {receipt}", flush=True)
    if mode == "docs-only":
        print(
            f"Docs-only change ({len(files or [])} files): running {len(jobs)} cheap stages; "
            "code, service and browser stages are skipped. --no-skip runs the whole gate.",
            flush=True,
        )
    if args.resume and mode == "full":
        if reused:
            report["resumed_from"] = resumed_from
            print(
                f"Resuming: reusing {len(reused)} stages that passed on this commit "
                f"({resumed_from}); running from stage {len(reused) + 1} of {len(jobs)}.",
                flush=True,
            )
        else:
            print(
                "Nothing to resume for this exact commit: running the whole gate.",
                flush=True,
            )
    for stage in reused:
        report["stages"].append({**stage, "reused": True, "reused_from": resumed_from})
    hold_awake()
    try:
        code = run_jobs(
            jobs,
            logdir=logdir,
            report=report,
            reused=reused,
            env=env,
            reuse_from=(
                FRONTEND / "test-results/pre-pr"
                if mode == "full" and not args.no_reuse
                else None
            ),
            classify=(
                None
                if mode != "full" or args.no_classify
                else lambda name, found: classify_failures(
                    found, npm, lambda command: rerun_log(command, logdir, name, env)
                )
            ),
        )
        if code:
            return code
        if mode != "fast" and not unchanged_tree(commit):
            raise RuntimeError(
                "The head or working tree changed during verification; this receipt cannot qualify for a PR"
            )
        report["passed"] = True
        print(
            {
                "full": "Full local gate passed.",
                "docs-only": "Docs-only gate passed (code stages skipped; see the receipt).",
                "fast": "Fast checks passed; service suites skipped, insufficient for a PR.",
            }[mode],
            flush=True,
        )
        return 0
    finally:
        receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
