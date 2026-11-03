"""Frozen client exports cannot follow links, read dotenv or escape the owned copy."""

import io
import stat
import subprocess
import sys
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from integration.browser_baseline import BACKEND, BASELINE_REVISION, export_baseline


def test_exporter_import_does_not_require_database_test_dependencies():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import builtins
original = builtins.__import__
def guarded(name, *args, **kwargs):
    if name == 'psycopg' or name.startswith('psycopg.'):
        raise ImportError('Database packages are unavailable in the unit-test job')
    return original(name, *args, **kwargs)
builtins.__import__ = guarded
import integration.browser_baseline
""",
        ],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def archive_result(monkeypatch, extra=None, lock=None):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("frontend/src/main.tsx", "frozen client")
        archive.writestr("docs/GUIDE.md", "frozen guide")
        archive.writestr(
            "frontend/package-lock.json",
            lock
            if lock is not None
            else (BACKEND.parent / "frontend/package-lock.json").read_bytes(),
        )
        if extra is not None:
            info = zipfile.ZipInfo(extra)
            if extra.endswith("link.ts"):
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "unexpected")
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout=data.getvalue()))
    monkeypatch.setattr("integration.browser_baseline.subprocess.run", run)
    return run


def test_exports_the_fixed_revision_and_only_explicit_client_paths(
    monkeypatch, tmp_path
):
    run = archive_result(monkeypatch)
    export_baseline(tmp_path)
    assert (tmp_path / "frontend/src/main.tsx").read_text() == "frozen client"
    assert run.call_args.args[0][:4] == [
        "git",
        "archive",
        "--format=zip",
        BASELINE_REVISION,
    ]
    assert ".env" not in run.call_args.args[0]


@pytest.mark.parametrize(
    "name",
    [
        "../escape.txt",
        "frontend/.env.local",
        "frontend/src/.env.local",
        "backend/private.txt",
        "frontend/src/../../backend/private.txt",
        "frontend/src/link.ts",
    ],
)
def test_refuses_unexpected_export_entries(monkeypatch, tmp_path, name):
    archive_result(monkeypatch, extra=name)
    with pytest.raises(RuntimeError, match="Unexpected file"):
        export_baseline(tmp_path)
    assert not (tmp_path.parent / "escape.txt").exists()


def test_refuses_reusing_dependencies_for_a_different_lock(monkeypatch, tmp_path):
    archive_result(monkeypatch, lock="different dependency lock")
    with pytest.raises(RuntimeError, match="dependencies differ"):
        export_baseline(tmp_path)


def test_missing_history_fails_without_exporting_anything(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "integration.browser_baseline.subprocess.run",
        Mock(return_value=SimpleNamespace(returncode=128)),
    )
    with pytest.raises(RuntimeError, match="fetch full Git history"):
        export_baseline(tmp_path)
    assert list(tmp_path.iterdir()) == []
