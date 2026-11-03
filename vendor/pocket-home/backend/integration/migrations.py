"""Select a real migration prefix for owned upgrade rehearsals, without Docker."""

import re
from pathlib import Path


def migration_files(directory: Path, *, through: str | None = None) -> list[Path]:
    files = sorted(directory.glob("*.sql"))
    versions: list[str] = []
    for path in files:
        match = re.fullmatch(r"(\d+)_[\w-]+\.sql", path.name)
        if match is None:
            raise ValueError(f"Invalid migration filename: {path.name}")
        version = match[1]
        if version in versions:
            raise ValueError(f"Duplicate migration version: {version}")
        versions.append(version)
    if through is None:
        return files
    if through not in versions:
        raise ValueError(f"Unknown migration baseline: {through}")
    return files[: versions.index(through) + 1]
