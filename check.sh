#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python}"

if ! "$PYTHON_BIN" -c \
  "import alembic, fastapi, pydantic_settings, pytest, sqlalchemy" \
  >/dev/null 2>&1; then
  "$PYTHON_BIN" -m pip install -r requirements.txt
fi

echo "[1/5] harness drift guard"
"$PYTHON_BIN" scripts/harness_gc.py --check-links --check-features

echo "[2/5] Python compilation"
"$PYTHON_BIN" -m compileall -q app tests scripts

echo "[3/5] Python tests"
"$PYTHON_BIN" -m pytest -q

command -v npm >/dev/null 2>&1 || {
  echo "npm is required for frontend verification" >&2
  exit 1
}

pushd frontend >/dev/null
if [ ! -d node_modules ]; then
  npm install --no-audit --no-fund
fi

echo "[4/5] frontend typecheck"
npm run typecheck

echo "[5/5] frontend build"
npm run build
popd >/dev/null

echo "PASS all checks"
