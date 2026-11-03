"""Export only the recorded pre-area client into an owned browser source copy."""

import io
import stat
import subprocess
import zipfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
BASELINE_REVISION = "1ab17978bf76e6e0899cd1a099fdc90b9d5a02cc"
BASELINE_PATHS = (
    "frontend/src",
    "frontend/public",
    "frontend/index.html",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/tsconfig.json",
    "docs/GUIDE.md",
)


def export_baseline(directory: Path) -> None:
    result = subprocess.run(
        ["git", "archive", "--format=zip", BASELINE_REVISION, *BASELINE_PATHS],
        cwd=BACKEND.parent,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            "Recorded baseline unavailable; fetch full Git history first"
        )
    root = directory.resolve()
    with zipfile.ZipFile(io.BytesIO(result.stdout)) as archive:
        for entry in archive.infolist():
            path = Path(entry.filename)
            destination = (root / path).resolve()
            if (
                not destination.is_relative_to(root)
                or path.is_absolute()
                or ".." in path.parts
                or stat.S_ISLNK(entry.external_attr >> 16)
                or any(part.startswith(".env") for part in path.parts)
                or not any(
                    entry.filename.rstrip("/") == allowed
                    or entry.filename.startswith(allowed + "/")
                    or (entry.is_dir() and allowed.startswith(entry.filename))
                    for allowed in BASELINE_PATHS
                )
            ):
                raise RuntimeError("Unexpected file in baseline export")
            if entry.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(entry))
    if (root / "frontend/package-lock.json").read_text(encoding="utf-8") != (
        BACKEND.parent / "frontend/package-lock.json"
    ).read_text(encoding="utf-8"):
        raise RuntimeError("Baseline dependencies differ; use an isolated install")
