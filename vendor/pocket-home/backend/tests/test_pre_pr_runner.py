"""The local gate must retain every suite and never overlap upgrade projects."""

import io
import runpy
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
