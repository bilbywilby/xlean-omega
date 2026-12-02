#!/usr/bin/env bash
set -euo pipefail
umask 077

REPO_DIR="${1:-$HOME/projects/xlean-omega}"
TMP_ROOT="${TMPDIR:-$HOME/.tmp}"
mkdir -p "$TMP_ROOT"
export TMPDIR="$TMP_ROOT"
export COVERAGE_FILE="$TMP_ROOT/.coverage"
export MASTER_DASHBOARD_TOKEN="${MASTER_DASHBOARD_TOKEN:-devtoken}"

trap 'rm -f "$COVERAGE_FILE"' EXIT

cd "$REPO_DIR"

echo "[1/4] Running flake8 lint checks..."
if command -v flake8 >/dev/null 2>&1; then
  if [ -f "$REPO_DIR/.flake8" ]; then
    flake8 --config="$REPO_DIR/.flake8" .
  else
    flake8 .
  fi
else
  python3 -m flake8 .
fi

echo "[2/4] Running CUI, GUI/CUI, and pytest coverage checks..."
for test_script in \
  "$REPO_DIR/.tmp/test_tmu_cui_run_logs.py" \
  "$HOME/.tmp/test_tmu_cui_run_logs.py" \
  "$REPO_DIR/test_tmu_gui_cui.py" \
  "$HOME/test_tmu_gui_cui.py"
do
  if [ -f "$test_script" ]; then
    test_dir="$(dirname "$test_script")"
    test_base="$(basename "$test_script")"
    python3 -m unittest discover -s "$test_dir" -p "$test_base" -v
  fi
done

if [ -d "$REPO_DIR/tests" ]; then
  if python3 - << 'PYEOF' >/dev/null 2>&1
import importlib.util
raise SystemExit(0 if importlib.util.find_spec("pytest_cov") else 1)
PYEOF
  then
    COV_TARGET="src"
    [ -d "$REPO_DIR/src" ] || COV_TARGET="."
    PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}" \
      pytest --cov="$COV_TARGET" --cov-report=term-missing
  else
    PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}" \
      pytest
  fi
fi

echo "[3/4] Running repo_verify.py checks if present..."
if [ -f "$REPO_DIR/scripts/repo_verify.py" ]; then
  python3 "$REPO_DIR/scripts/repo_verify.py" manifest-write
  python3 "$REPO_DIR/scripts/repo_verify.py" manifest-check
elif [ -f "$REPO_DIR/MANIFEST.sha256" ]; then
  echo "[4/4] Verifying MANIFEST.sha256 via sha256sum..."
  sha256sum -c "$REPO_DIR/MANIFEST.sha256"
else
  echo "No scripts/repo_verify.py or MANIFEST.sha256 found in $REPO_DIR" >&2
  exit 1
fi
