#!/usr/bin/env bash
# verify.sh [TEST-ID ...]: Kalens' definition of done (the workspace's docs/WORKFLOW.md).
#   With test IDs: the syntax check, then only the tests marked with those IDs.
#   Fails if an ID is in no test.
#   Without: make verify (what CI runs).
# Starts kalens-db (PostgreSQL on 5433) if it's stopped, so Docker must be running.
set -euo pipefail
cd "$(dirname "$0")"

for id in "$@"; do
  [[ "$id" =~ ^[A-Z]{3}-[0-9]{3}$ ]] || { echo "verify.sh: \"$id\" isn't a test ID (XXX-NNN)" >&2; exit 2; }
  grep -rqE "\b$id\b" tests || { echo "verify.sh: no test carries $id" >&2; exit 1; }
done

# .venv stores absolute paths: a moved checkout leaves it broken, so rebuild it.
.venv/bin/pytest --version >/dev/null 2>&1 || { rm -rf .venv; make install; }
make db-up

if [ $# -eq 0 ]; then
  exec make verify
fi
make lint
exec .venv/bin/pytest -v $(printf -- '--test-id %s ' "$@")
