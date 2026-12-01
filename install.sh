#!/usr/bin/env bash
set -euo pipefail
umask 077

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    *)
      echo "usage: $0 [--dry-run]" >&2
      exit 2
      ;;
  esac
done

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_BIN="${TMU_BIN_DIR:-$HOME/bin}"
RC_FILE="${TMU_RC_FILE:-$HOME/.bashrc}"
MARKER="# >>> xlean-omega path >>>"
EXPORT_LINE="export PATH=\"$TARGET_BIN:\$PATH\""

if [ "$DRY_RUN" -eq 1 ]; then
  echo "[dry-run] would install from $REPO_ROOT to $TARGET_BIN (0700)"
  echo "[dry-run] would guard $RC_FILE with marker: $MARKER"
  exit 0
fi

mkdir -p "$TARGET_BIN"
if [ -f "$REPO_ROOT/bin/master" ]; then
  install -m 0700 "$REPO_ROOT/bin/master" "$TARGET_BIN/xlean-master"
elif [ -f "$REPO_ROOT/master.sh" ]; then
  install -m 0700 "$REPO_ROOT/master.sh" "$TARGET_BIN/xlean-master"
fi

touch "$RC_FILE"
chmod 0600 "$RC_FILE"
if ! grep -qF "$MARKER" "$RC_FILE"; then
  {
    printf '\n%s\n' "$MARKER"
    printf '%s\n' "$EXPORT_LINE"
    printf '# <<< xlean-omega path <<<\n'
  } >> "$RC_FILE"
fi
echo "installed to $TARGET_BIN (rc: $RC_FILE)"
