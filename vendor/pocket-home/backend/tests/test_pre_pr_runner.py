"""The local gate must retain every suite and never overlap upgrade projects."""

import io
import json
import runpy
import subprocess
from pathlib import Path

import pytest

RUNNER = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/pre_pr.py"))


def test_full_gate_includes_audio_and_both_browser_engines_sequentially():
    jobs = RUNNER["steps"]("python", "npm", False)
    names = [name for name, _, _ in jobs]
    assert "audio:check" in names
    assert names[-6:] == [
        "chromium journeys",
        "chromium art",
        "chromium audio",
        "webkit journeys",
        "webkit art",
        "webkit audio",
    ]
    assert "--maxWorkers=2" in next(
        command for name, _, command in jobs if name == "frontend coverage"
    )


def test_browser_import_discovery_fails_before_starting_expensive_service_suites():
    jobs = RUNNER["steps"]("python", "npm", False)
    names = [name for name, _, _ in jobs]
    discovery = names.index("browser discovery")
    assert jobs[discovery][2] == ["npm", "run", "e2e:list"]
    assert discovery < names.index("SQL suites")
    assert discovery < names.index("fresh integration")


def test_object_assets_and_upgrade_proof_are_required_without_dirtying_versioned_evidence():
    jobs = RUNNER["steps"]("python", "npm", False)
    names = [name for name, _, _ in jobs]
    assert "objects:check" in names
    upgrade = names.index("object state upgrade and races")
    assert (
        names.index("test_area_themes_upgrade")
        < upgrade
        < names.index("chromium journeys")
    )
    assert jobs[upgrade][2][-2:] == [
        "--output",
        "../frontend/test-results/object-state-gate",
    ]
    assert "object state upgrade and races" not in [
        name for name, _, _ in RUNNER["steps"]("python", "npm", True)
    ]


def test_gate_build_uses_the_existing_dotenv_free_config():
    command = next(
        command
        for name, _, command in RUNNER["steps"]("python", "npm", False)
        if name == "production build"
    )
    assert command[-3:] == ["--", "--config", "vite.e2e.config.ts"]


def test_upgrade_groups_run_in_independent_processes_after_fresh_stack_exits():
    jobs = RUNNER["steps"]("python", "npm", False)
    names = [name for name, _, _ in jobs]
    fresh = names.index("fresh integration")
    assert all(f"--ignore={path}" in jobs[fresh][2] for path in RUNNER["UPGRADES"])
    for offset, path in enumerate(RUNNER["UPGRADES"], 1):
        command = jobs[fresh + offset][2]
        assert path in command
        assert command.count("pytest") == 1
        assert sum(candidate in command for candidate in RUNNER["UPGRADES"]) == 1


def test_fast_gate_is_finite_and_excludes_services_but_keeps_art_and_audio():
    names = [name for name, _, _ in RUNNER["steps"]("python", "npm", True)]
    assert names[-1] == "backend coverage"
    assert "art exporter tests" in names
    assert "audio:check" in names
    assert "SQL suites" not in names
    assert not any("integration" in name or "journeys" in name for name in names)


@pytest.mark.parametrize(
    "head,dirty,expected",
    [("abc", "", True), ("changed", "", False), ("abc", " M file", False)],
)
def test_full_gate_invalidates_a_changed_head_or_tree(
    monkeypatch, head, dirty, expected
):
    answers = iter([head, dirty])
    monkeypatch.setattr(
        RUNNER["subprocess"], "check_output", lambda *args, **kwargs: next(answers)
    )
    assert RUNNER["unchanged_tree"]("abc") is expected


def test_windows_failure_logs_can_print_unicode_without_masking_the_suite_error():
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="cp1252")
    RUNNER["configure_output"]((stream,))
    stream.write("Failed test → details ✓")
    stream.flush()
    assert buffer.getvalue().decode("utf-8") == "Failed test → details ✓"


@pytest.mark.parametrize(
    "files,expected",
    [
        (["docs/RELEASE_NOTES.md"], True),
        (
            [
                "README.md",
                "CLAUDE.md",
                "PROJECT_SPEC.md",
                "docs/ISSUE_61_PET_PLAY_PLAN.md",
            ],
            True,
        ),
        (["docs/issue-3/notes.md"], True),
        (
            ["docs/GUIDE.md"],
            False,
        ),  # bundled into the app and checked by the catalogue sync
        (["docs/RELEASE_NOTES.md", "docs/GUIDE.md"], False),
        (["docs/RELEASE_NOTES.md", "frontend/src/data/items.ts"], False),
        (["docs/issue-3/facing-coverage.csv"], False),  # read by a test
        (["docs/issue-3/scout-facing-candidates.json"], False),
        (["frontend/art/README.md"], False),  # not at the root or under docs/
        (["backend/README.md"], False),
        (["scripts/pre_pr.py"], False),
        (["docs\\RELEASE_NOTES.md"], True),  # Windows separators
        ([], False),  # nothing changed: run the whole gate, never skip on an empty list
    ],
)
def test_only_markdown_nothing_reads_counts_as_a_docs_only_change(files, expected):
    assert RUNNER["docs_only"](files) is expected


def test_a_docs_only_change_runs_just_the_cheap_checks_and_records_it():
    names = [name for name, _, _ in RUNNER["docs_only_steps"]("npm")]
    assert names == ["format:check", "catalog:check"]


def test_an_unknown_base_never_skips_anything(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("no git")

    monkeypatch.setattr(RUNNER["subprocess"], "check_output", fail)
    assert RUNNER["changed_files"]() is None
    assert RUNNER["changed_files"]("some-other-ref") is None


NAMES = ["lint", "tests", "browser"]


def _receipt(commit="abc", mode="full", codes=(0, 0, 1)):
    stages = [
        {"name": name, "exit_code": code, "seconds": 1.0, "log": f"{name}.log"}
        for name, code in zip(NAMES, codes, strict=False)
    ]
    return {"commit": commit, "mode": mode, "stages": stages}


def test_resume_reuses_only_the_stages_that_passed_before_the_first_failure():
    reused = RUNNER["reusable_stages"](_receipt(), "abc", NAMES)
    assert [s["name"] for s in reused] == ["lint", "tests"]
    assert (
        RUNNER["reusable_stages"](_receipt(codes=(0, 0, 0)), "abc", NAMES)[-1]["name"]
        == "browser"
    )
    assert RUNNER["reusable_stages"](_receipt(codes=(1,)), "abc", NAMES) == []


def test_resume_refuses_a_different_commit_mode_or_stage_list():
    assert RUNNER["reusable_stages"](_receipt(commit="other"), "abc", NAMES) == []
    assert RUNNER["reusable_stages"](_receipt(mode="docs-only"), "abc", NAMES) == []
    assert RUNNER["reusable_stages"](_receipt(mode="fast"), "abc", NAMES) == []
    assert RUNNER["reusable_stages"](_receipt(), "abc", ["lint", "other", "browser"])[
        :1
    ] == [_receipt()["stages"][0]]
    # A renamed or reordered stage stops the reuse there: nothing after it is trusted.
    assert [
        s["name"]
        for s in RUNNER["reusable_stages"](_receipt(), "abc", ["lint", "other"])
    ] == ["lint"]
    assert RUNNER["reusable_stages"](_receipt(), "abc", ["different"]) == []


def test_the_newest_receipt_for_the_exact_commit_is_the_one_found(tmp_path):
    for stamp, commit in (
        ("20260101T000000Z", "abc"),
        ("20260102T000000Z", "abc"),
        ("20260103T000000Z", "zzz"),
    ):
        folder = tmp_path / f"{commit}-{stamp}"
        folder.mkdir()
        (folder / "report.json").write_text(
            json.dumps({"commit": commit, "stamp": stamp, "stages": []}),
            encoding="utf-8",
        )
    path, receipt = RUNNER["latest_receipt"](tmp_path, "abc")
    assert receipt["stamp"] == "20260102T000000Z" and path.parent.name.startswith(
        "abc-2026010"
    )
    assert RUNNER["latest_receipt"](tmp_path, "nothing") is None
    broken = tmp_path / "def-20260105T000000Z"
    broken.mkdir()
    (broken / "report.json").write_text("not json", encoding="utf-8")
    assert RUNNER["latest_receipt"](tmp_path, "def") is None


# --- #127: failures reported together, a sleeping machine, named failures and reuse across commits -------------


def fake_run(codes, text=None):
    """A stage runner that records what ran, writes a log and returns the code chosen for that stage."""
    ran: list[str] = []

    def run(command, cwd, env, logfile):
        name = command[0]
        ran.append(name)
        logfile.write_text((text or {}).get(name, f"{name} log\n"), encoding="utf-8")
        return codes.get(name, 0)

    return ran, run


def jobs_of(*names):
    return [(name, Path("."), [name]) for name in names]


def steady_clock():
    return lambda: (0.0, 0.0)


def execute(tmp_path, jobs, **kw):
    report = {"stages": []}
    emitted: list[str] = []
    kw.setdefault("clock", steady_clock())
    code = RUNNER["run_jobs"](
        jobs,
        logdir=tmp_path,
        report=report,
        reused=[],
        env={},
        emit=lambda *a, **k: emitted.append(" ".join(map(str, a))),
        **kw,
    )
    return code, report, emitted


def test_every_cheap_static_stage_runs_first_and_the_long_ones_come_after():
    jobs = RUNNER["steps"]("python", "npm", False)
    names = [name for name, _, _ in jobs]
    static = RUNNER["STATIC_STAGES"]
    assert set(names[: len(static)]) == static
    assert not static & set(names[len(static) :])
    assert names[len(static)] == "frontend coverage"


def test_all_static_failures_are_reported_together_and_the_long_stages_never_start(
    tmp_path,
):
    ran, run = fake_run({"lint": 3, "backend lint": 5})
    code, report, emitted = execute(
        tmp_path,
        jobs_of(
            "format:check", "lint", "typecheck", "backend lint", "frontend coverage"
        ),
        run=run,
    )
    assert ran == ["format:check", "lint", "typecheck", "backend lint"]
    assert code == 3  # the first failure's code
    assert [s["exit_code"] for s in report["stages"]] == [0, 3, 0, 5]
    assert any(
        "Stopping before the long stages" in line and "lint, backend lint" in line
        for line in emitted
    )


def test_a_long_stage_still_stops_at_its_first_failure(tmp_path):
    ran, run = fake_run({"frontend coverage": 1})
    code, report, _ = execute(
        tmp_path, jobs_of("lint", "frontend coverage", "production build"), run=run
    )
    assert (code, ran) == (1, ["lint", "frontend coverage"])
    assert len(report["stages"]) == 2


def test_a_clean_run_returns_zero_and_records_each_stage_command(tmp_path):
    ran, run = fake_run({})
    code, report, _ = execute(tmp_path, jobs_of("lint", "frontend coverage"), run=run)
    assert code == 0 and ran == ["lint", "frontend coverage"]
    assert report["stages"][0]["command"] == "lint"
    assert "slept_seconds" not in report["stages"][0]


def jump(seconds):
    """A clock whose wall time moves `seconds` further than its monotonic time during a stage."""
    ticks = iter([(1000.0, 50.0), (1000.0 + 10 + seconds, 60.0)])
    return lambda: next(ticks)


def test_a_machine_that_slept_makes_a_failed_stage_inconclusive_not_a_test_failure(
    tmp_path,
):
    _ran, run = fake_run({"chromium journeys": 1})
    code, report, emitted = execute(
        tmp_path, jobs_of("chromium journeys"), run=run, clock=jump(3000)
    )
    assert code == RUNNER["SLEPT_EXIT"] == 75
    assert report["stages"][0]["slept_seconds"] == 3000
    assert report["inconclusive"] == {
        "stage": "chromium journeys",
        "slept_seconds": 3000,
    }
    assert any("INCONCLUSIVE" in line and "50 minutes" in line for line in emitted)


def test_a_stage_that_passed_while_the_machine_slept_still_passes_and_a_small_gap_is_ignored(
    tmp_path,
):
    _, run = fake_run({})
    code, report, _ = execute(tmp_path, jobs_of("lint"), run=run, clock=jump(3000))
    assert code == 0 and report["stages"][0]["slept_seconds"] == 3000
    _ran, run = fake_run({"lint": 2})
    code, report, emitted = execute(tmp_path, jobs_of("lint"), run=run, clock=jump(30))
    assert code == 2 and "slept_seconds" not in report["stages"][0]
    assert "inconclusive" not in report
    assert not any("INCONCLUSIVE" in line for line in emitted)


PLAYWRIGHT = """
  1) [chromium] › e2e/a.spec.ts:10:1 › first journey

    Error: boom

  2) [webkit] › e2e/b.spec.ts:20:3 › second › nested name

  3) [chromium] › e2e/a.spec.ts:10:1 › first journey

  3 failed
    [chromium] › e2e/a.spec.ts:10:1 › first journey
"""


def test_failing_tests_are_named_from_playwright_pytest_and_vitest_output():
    parse = RUNNER["parse_failures"]
    assert parse(PLAYWRIGHT) == [
        "chromium e2e/a.spec.ts:10:1 › first journey",
        "webkit e2e/b.spec.ts:20:3 › second › nested name",
    ]
    assert parse(
        "FAILED tests/test_x.py::test_y - assert 1 == 2\nFAILED tests/test_x.py::test_z\n"
    ) == [
        "tests/test_x.py::test_y",
        "tests/test_x.py::test_z",
    ]
    assert parse(" FAIL  |dom| tests/a.test.ts > suite > does it\n") == [
        "|dom| tests/a.test.ts > suite > does it"
    ]
    assert parse("all good\nnothing failed here\n") == []
    many = "\n".join(f"FAILED t::{n}" for n in range(100))
    assert len(parse(many)) == 40


def test_a_failed_stage_records_and_prints_the_tests_that_failed(tmp_path):
    _ran, run = fake_run({"chromium journeys": 1}, {"chromium journeys": PLAYWRIGHT})
    code, report, emitted = execute(tmp_path, jobs_of("chromium journeys"), run=run)
    assert code == 1
    assert report["stages"][0]["failed_tests"][0].startswith("chromium e2e/a.spec.ts")
    assert any("Failed in chromium journeys" in line for line in emitted)
    assert any("webkit e2e/b.spec.ts:20:3" in line for line in emitted)


def earlier_receipt(root, commit, stamp, stages, mode="full"):
    folder = root / f"{commit}-{stamp}"
    folder.mkdir(parents=True)
    (folder / "report.json").write_text(
        json.dumps({"commit": commit * 4, "mode": mode, "stages": stages}),
        encoding="utf-8",
    )
    return folder / "report.json"


def stage(name="fresh integration", inputs="abc", code=0, command=None, **extra):
    return {
        "name": name,
        "exit_code": code,
        "seconds": 150.0,
        "log": "x.log",
        "command": command or subprocess.list2cmdline([name]),
        "inputs": inputs,
        **extra,
    }


def test_a_database_stage_with_identical_inputs_is_reused_from_an_earlier_commit(
    tmp_path,
):
    logroot = tmp_path / "receipts"
    earlier = earlier_receipt(logroot, "aaaaaaaaaaaa", "20261110T010000Z", [stage()])
    ran, run = fake_run({})
    code, report, emitted = execute(
        tmp_path,
        jobs_of("fresh integration"),
        run=run,
        fingerprint=lambda: "abc",
        reuse_from=logroot,
    )
    assert code == 0 and ran == []
    assert report["stages"][0]["reused"] is True
    assert report["stages"][0]["reused_from"] == str(earlier)
    assert any(
        "passed on aaaaaaaaaaaa with identical inputs, reused" in line
        for line in emitted
    )


@pytest.mark.parametrize(
    "case",
    [
        "inputs changed",
        "earlier failed",
        "command changed",
        "not reusable",
        "docs only",
        "no reuse",
        "no fingerprint",
    ],
)
def test_nothing_is_reused_when_inputs_command_result_or_kind_differ(tmp_path, case):
    logroot = tmp_path / "receipts"
    name = "chromium journeys" if case == "not reusable" else "fresh integration"
    entry = stage(name=name)
    mode = "full"
    if case == "earlier failed":
        entry = stage(name=name, code=1)
    if case == "command changed":
        entry = stage(name=name, command="a different command")
    if case == "docs only":
        mode = "docs-only"
    earlier_receipt(logroot, "bbbbbbbbbbbb", "20261110T010000Z", [entry], mode=mode)
    ran, run = fake_run({})
    code, _, _ = execute(
        tmp_path,
        jobs_of(name),
        run=run,
        fingerprint=(lambda: None)
        if case == "no fingerprint"
        else (lambda: "other" if case == "inputs changed" else "abc"),
        reuse_from=None if case == "no reuse" else logroot,
    )
    assert code == 0 and ran == [name]


def test_the_newest_matching_receipt_wins_and_a_reused_stage_keeps_pointing_at_its_origin(
    tmp_path,
):
    logroot = tmp_path / "receipts"
    origin = earlier_receipt(logroot, "cccccccccccc", "20261101T010000Z", [stage()])
    earlier_receipt(
        logroot,
        "dddddddddddd",
        "20261105T010000Z",
        [stage(reused=True, reused_from=str(origin))],
    )
    hit = RUNNER["find_reusable"](
        logroot,
        "fresh integration",
        subprocess.list2cmdline(["fresh integration"]),
        "abc",
    )
    assert hit is not None and hit[0].parent.name.startswith("dddddddddddd")
    _ran, run = fake_run({})
    _, report, _ = execute(
        tmp_path,
        jobs_of("fresh integration"),
        run=run,
        fingerprint=lambda: "abc",
        reuse_from=logroot,
    )
    assert report["stages"][0]["reused_from"] == str(origin)


def test_a_stage_that_runs_records_its_inputs_so_a_later_commit_can_reuse_it(tmp_path):
    _ran, run = fake_run({})
    _, report, _ = execute(
        tmp_path,
        jobs_of("fresh integration", "chromium journeys"),
        run=run,
        fingerprint=lambda: "abc",
        reuse_from=tmp_path / "none",
    )
    assert report["stages"][0]["inputs"] == "abc"
    assert (
        "inputs" not in report["stages"][1]
    )  # browser stages never carry reusable inputs


def test_the_fingerprint_is_none_when_git_cannot_name_a_path(tmp_path):
    assert RUNNER["input_fingerprint"](("backend",), root=tmp_path) is None
    assert RUNNER["input_fingerprint"](RUNNER["REUSE_INPUTS"]) is not None


def test_the_machine_is_held_awake_only_on_macos_and_failure_to_do_so_is_harmless(
    monkeypatch,
):
    calls: list[list[str]] = []
    sys_module, shutil_module = RUNNER["sys"], RUNNER["shutil"]
    monkeypatch.setattr(shutil_module, "which", lambda name: "/usr/bin/caffeinate")
    monkeypatch.setattr(sys_module, "platform", "linux")
    RUNNER["hold_awake"](popen=lambda command, **kw: calls.append(command))
    assert calls == []
    monkeypatch.setattr(sys_module, "platform", "darwin")
    RUNNER["hold_awake"](popen=lambda command, **kw: calls.append(command))
    assert calls[0][:3] == ["caffeinate", "-dimsu", "-w"] and calls[0][3].isdigit()

    def broken(command, **kw):
        raise OSError("no caffeinate")

    RUNNER["hold_awake"](popen=broken)  # must not raise
    monkeypatch.setattr(shutil_module, "which", lambda name: None)
    calls.clear()
    RUNNER["hold_awake"](popen=lambda command, **kw: calls.append(command))
    assert calls == []


# --- #127 phase 2: classify a failing journey by running it again on its own ------------------------------------

RERUN_LOG = """
  ✓   1 [chromium] › e2e/a.spec.ts:10:1 › first journey (5.1s)
  ✘   2 [chromium] › e2e/a.spec.ts:10:1 › first journey (23.0s)
  ✓   3 [chromium] › e2e/a.spec.ts:10:1 › first journey (4.9s)
  ✘   4 [chromium] › e2e/b.spec.ts:20:3 › suite › always breaks (9.2s)
  ✘   5 [chromium] › e2e/b.spec.ts:20:3 › suite › always breaks (9.0s)
  ✘   6 [chromium] › e2e/b.spec.ts:20:3 › suite › always breaks (9.4s)
  ✓   7 [chromium] › e2e/c.spec.ts:5:1 › gone away (3.0s)
  ✓   8 [chromium] › e2e/c.spec.ts:5:1 › gone away (3.1s)
  ✓   9 [chromium] › e2e/c.spec.ts:5:1 › gone away (3.2s)
"""
FAILING = [
    ("chromium", "e2e/a.spec.ts", "first journey"),
    ("chromium", "e2e/b.spec.ts", "always breaks"),
    ("chromium", "e2e/c.spec.ts", "gone away"),
]


def test_failing_journeys_are_read_with_their_file_and_innermost_title():
    found = RUNNER["playwright_failures"](PLAYWRIGHT)
    assert found == [
        ("chromium", "e2e/a.spec.ts", "first journey"),
        ("webkit", "e2e/b.spec.ts", "nested name"),
    ]
    assert RUNNER["playwright_failures"]("nothing failed\n") == []


def test_the_rerun_command_selects_only_those_journeys_in_their_browser_a_few_times_each():
    command = RUNNER["rerun_command"]("npm", FAILING, 3)
    assert command[:5] == ["npm", "run", "e2e", "--", "--project=chromium"]
    assert "--repeat-each=3" in command
    pattern = command[command.index("-g") + 1]
    assert pattern.count("|") == 2 and "first" in pattern and "always" in pattern
    assert command[-3:] == ["e2e/a.spec.ts", "e2e/b.spec.ts", "e2e/c.spec.ts"]
    # Titles with regex characters are escaped, so they select exactly themselves.
    tricky = RUNNER["rerun_command"](
        "npm", [("webkit", "e2e/x.spec.ts", "a (b) [c] + d?")], 2
    )
    assert "\\(b\\)" in tricky[tricky.index("-g") + 1]


def test_each_rerun_is_counted_and_described():
    counts = RUNNER["count_reruns"](RERUN_LOG)
    assert counts[("e2e/a.spec.ts", "first journey")] == [2, 1]
    assert counts[("e2e/b.spec.ts", "always breaks")] == [0, 3]
    describe = RUNNER["describe_rerun"]
    assert describe(0, 3) == "fails every time: failed 3 of 3 reruns"
    assert describe(2, 1) == "intermittent: failed 1 of 3 reruns"
    assert describe(3, 0) == "could not reproduce: passed 3 of 3 reruns"
    assert describe(0, 0) == "not run again"


def test_classification_runs_the_failing_journeys_together_once():
    commands = []

    def run_rerun(command):
        commands.append(command)
        return RERUN_LOG

    result = RUNNER["classify_failures"](FAILING, "npm", run_rerun)
    assert len(commands) == 1
    assert result == {
        "chromium e2e/a.spec.ts › first journey": "intermittent: failed 1 of 3 reruns",
        "chromium e2e/b.spec.ts › always breaks": "fails every time: failed 3 of 3 reruns",
        "chromium e2e/c.spec.ts › gone away": "could not reproduce: passed 3 of 3 reruns",
    }


def classifier(seen):
    def classify(name, found):
        seen.append((name, found))
        return {title: "intermittent: failed 1 of 3 reruns" for _, _, title in found}

    return classify


def test_a_failed_browser_stage_is_classified_and_still_fails_the_gate(tmp_path):
    seen = []
    _ran, run = fake_run({"chromium journeys": 1}, {"chromium journeys": PLAYWRIGHT})
    code, report, emitted = execute(
        tmp_path, jobs_of("chromium journeys"), run=run, classify=classifier(seen)
    )
    assert code == 1  # a flake is reported as a flake and the gate still does not pass
    assert seen[0][0] == "chromium journeys"
    assert report["stages"][0]["classification"]
    assert any("intermittent" in line for line in emitted)


def test_classification_is_skipped_for_other_stages_for_mass_failures_and_for_a_slept_machine(
    tmp_path,
):
    seen = []
    _ran, run = fake_run({"chromium art": 1}, {"chromium art": PLAYWRIGHT})
    execute(tmp_path, jobs_of("chromium art"), run=run, classify=classifier(seen))
    assert seen == []
    many = "\n".join(
        f"  {n}) [chromium] › e2e/a.spec.ts:{n}:1 › test {n}" for n in range(1, 12)
    )
    _, run = fake_run({"chromium journeys": 1}, {"chromium journeys": many})
    _, report, _emitted = execute(
        tmp_path, jobs_of("chromium journeys"), run=run, classify=classifier(seen)
    )
    assert seen == []
    assert "11 journeys failed" in report["stages"][0]["classification"]["skipped"]
    _ran, run = fake_run({"chromium journeys": 1}, {"chromium journeys": PLAYWRIGHT})
    code, report, _ = execute(
        tmp_path,
        jobs_of("chromium journeys"),
        run=run,
        classify=classifier(seen),
        clock=jump(3000),
    )
    assert code == 75 and seen == [] and "classification" not in report["stages"][0]


def test_classification_can_be_left_out(tmp_path):
    seen = []
    _ran, run = fake_run({"chromium journeys": 1}, {"chromium journeys": PLAYWRIGHT})
    code, report, _ = execute(tmp_path, jobs_of("chromium journeys"), run=run)
    assert code == 1 and "classification" not in report["stages"][0] and seen == []


def test_the_canary_journeys_run_first_in_both_engines_and_the_rest_runs_each_journey_once():
    jobs = RUNNER["steps"]("python", "npm", False)
    names = [name for name, _, _ in jobs]
    commands = {name: command for name, _, command in jobs}
    for browser in ("chromium", "webkit"):
        assert commands[f"{browser} canary"][-2:] == [
            f"--project={browser}",
            "--set=canary",
        ]
        assert commands[f"{browser} journeys"][-2:] == [
            f"--project={browser}",
            "--set=rest",
        ]
        assert names.index(f"{browser} canary") < names.index(f"{browser} journeys")
    # Early, before the long database stages, so a bad change fails in minutes.
    assert names.index("webkit canary") < names.index("SQL suites")
    assert names.index("backend coverage") < names.index("chromium canary")


def test_the_fast_gate_has_no_canary_because_it_starts_no_services():
    names = [name for name, _, _ in RUNNER["steps"]("python", "npm", True)]
    assert not any("canary" in name or "journeys" in name for name in names)


def test_a_failed_canary_is_classified_like_the_journeys(tmp_path):
    seen = []
    _, run = fake_run({"chromium canary": 1}, {"chromium canary": PLAYWRIGHT})
    code, report, _ = execute(
        tmp_path, jobs_of("chromium canary"), run=run, classify=classifier(seen)
    )
    assert code == 1 and seen and report["stages"][0]["classification"]
