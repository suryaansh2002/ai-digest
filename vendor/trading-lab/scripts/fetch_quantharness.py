"""Download QuantHarness at the commit pinned in config.yaml (qh.repo_commit) into vendor/QuantHarness.

Replaces the git submodule: a submodule inside a repo that ai-digest vendors with `git subtree` would
leave an orphan gitlink there and can break Render's clone. GitHub's archive URL is addressed by the
commit SHA, and the extracted root directory name embeds it, which is checked before installing.
Idempotent: does nothing if the pinned commit is already present.

Usage:
    python scripts/fetch_quantharness.py [--dest DIR]
"""

from __future__ import annotations

import argparse
import io
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dest", default=str(ROOT / "vendor" / "QuantHarness"))
    args = parser.parse_args()

    qh = yaml.safe_load((ROOT / "config.yaml").read_text())["qh"]
    sha, repo = qh["repo_commit"], qh["repo"].rstrip("/")
    dest = Path(args.dest)
    marker = dest / ".commit"
    if marker.exists() and marker.read_text().strip() == sha:
        print(f"QuantHarness {sha[:7]} already at {dest}")
        return 0

    url = f"{repo}/archive/{sha}.tar.gz"
    print(f"Downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as resp:
        data = resp.read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        roots = {m.name.split("/", 1)[0] for m in tar.getmembers()}
        expected = f"{repo.rsplit('/', 1)[-1]}-{sha}"
        if roots != {expected}:
            raise SystemExit(f"Unexpected archive layout {roots}; expected {expected}")
        tmp = dest.parent / f".qh_tmp_{sha[:7]}"
        shutil.rmtree(tmp, ignore_errors=True)
        tar.extractall(tmp, filter="data")
    shutil.rmtree(dest, ignore_errors=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    (tmp / expected).rename(dest)
    shutil.rmtree(tmp, ignore_errors=True)
    marker.write_text(sha + "\n")
    print(f"QuantHarness {sha[:7]} installed at {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
