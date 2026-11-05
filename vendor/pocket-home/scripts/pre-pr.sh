#!/usr/bin/env bash
# Local verification only. Hosted CI stays disabled. --fast is insufficient for a PR.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -x backend/.venv/bin/python ]; then
  exec backend/.venv/bin/python scripts/pre_pr.py "$@"
elif [ -f backend/.venv/Scripts/python.exe ]; then
  exec backend/.venv/Scripts/python.exe scripts/pre_pr.py "$@"
else
  echo 'Create backend/.venv and install requirements-test.txt first.' >&2
  exit 1
fi
