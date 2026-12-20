#!/usr/bin/env bash
# Build Orca Box Studio packages into dist/.
# Usage:
#   ./build.sh              # build and verify only
#   ./build.sh --install    # also copy into the local OrcaSlicer plugin folder
#   ./build.sh --test       # run the unit tests after a successful build

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

INSTALL=0
RUN_TESTS=0

for arg in "$@"; do
  case "$arg" in
    --install) INSTALL=1 ;;
    --test) RUN_TESTS=1 ;;
    -h|--help)
      cat <<'EOF'
Build Orca Box Studio packages into dist/.

Usage:
  ./build.sh              build and verify only
  ./build.sh --install    also copy into the local OrcaSlicer plugin folder
  ./build.sh --test       run the unit tests after a successful build
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: ./build.sh [--install] [--test]" >&2
      exit 1
      ;;
  esac
done

find_python() {
  local candidate
  for candidate in "${PYTHON:-}" python3 python; do
    [[ -n "$candidate" ]] || continue
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
        printf '%s\n' "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

PYTHON_BIN="$(find_python)" || {
  echo "Python 3.12+ is required." >&2
  exit 1
}

if ! "$PYTHON_BIN" -c 'import numpy' 2>/dev/null; then
  echo "NumPy 1.26+ is required. Install it with: $PYTHON_BIN -m pip install 'numpy>=1.26'" >&2
  exit 1
fi

echo "Building with $PYTHON_BIN ($("$PYTHON_BIN" --version 2>&1))"

if [[ "$INSTALL" -eq 1 ]]; then
  "$PYTHON_BIN" -B -W error scripts/build_and_install.py
else
  "$PYTHON_BIN" -B -W error scripts/build_and_install.py --no-install
fi

if [[ "$RUN_TESTS" -eq 1 ]]; then
  echo "Running tests..."
  "$PYTHON_BIN" -B -W error -m unittest discover -s tests -v
fi

VERSION="$("$PYTHON_BIN" -c 'import tomllib; from pathlib import Path; print(tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["tool"]["orcaslicer"]["plugin"]["version"])')"

echo
echo "Build complete. Artifacts:"
echo "  dist/orca_box_generator.py"
echo "  dist/orca_box_generator_any.py"
echo "  dist/orca_box_generator-${VERSION}-py3-none-any.whl"

if [[ "$INSTALL" -eq 1 ]]; then
  echo "Installed into OrcaSlicer. Close and reopen OrcaSlicer to load the new bundle."
else
  echo "OrcaSlicer was not changed. Re-run with --install to copy the plugin locally."
fi
