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
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BACKOFF_S = (5, 15, 30, 60)       # a GitHub 504 failed a Render build on 2026-11-08; retry before giving up


def download(repo: str, sha: str) -> bytes:
    """Try GitHub's archive, codeload and API tarball URLs (all addressed by SHA), with backoff between rounds."""
    owner_repo = repo.split("github.com/", 1)[-1]
    urls = [f"{repo}/archive/{sha}.tar.gz", f"https://codeload.github.com/{owner_repo}/tar.gz/{sha}",
            f"https://api.github.com/repos/{owner_repo}/tarball/{sha}"]
    last: Exception | None = None
    for attempt in range(len(BACKOFF_S) + 1):
        for url in urls:
            print(f"Downloading {url}", flush=True)
            try:
                with urllib.request.urlopen(url, timeout=120) as resp:
                    return resp.read()
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last = exc
                print(f"  failed: {exc}", flush=True)
        if attempt < len(BACKOFF_S):
            print(f"Retrying in {BACKOFF_S[attempt]} s", flush=True)
            time.sleep(BACKOFF_S[attempt])
    raise SystemExit(f"Could not download QuantHarness {sha[:7]}: {last}")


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

    data = download(repo, sha)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        roots = {m.name.split("/", 1)[0] for m in tar.getmembers()}
        # archive/codeload name the root <repo>-<full sha>; the API tarball names it <owner>-<repo>-<short sha>.
        if len(roots) != 1 or not (root := next(iter(roots))).endswith((sha, sha[:7])):
            raise SystemExit(f"Unexpected archive layout {roots}; expected a root ending in {sha[:7]}")
        expected = root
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
