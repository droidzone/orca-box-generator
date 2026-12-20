#!/usr/bin/env bash
# Build Orca Box Studio packages into dist/.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

usage() {
  cat <<'EOF'
Build Orca Box Studio packages into dist/.

Usage:
  ./build.sh                 show this help
  ./build.sh --build         bump patch version, then build and verify
  ./build.sh --install       bump, build, then copy into the local OrcaSlicer plugin folder
  ./build.sh --test          bump, build, then run the unit tests
  ./build.sh --help          show this help

Each build increments the plugin patch version, for example 1.4.5 → 1.4.6.

Flags can be combined, for example:
  ./build.sh --install --test
EOF
}

BUILD=0
INSTALL=0
RUN_TESTS=0

if [[ $# -eq 0 ]]; then
  usage
  exit 0
fi

for arg in "$@"; do
  case "$arg" in
    --build) BUILD=1 ;;
    --install) INSTALL=1; BUILD=1 ;;
    --test) RUN_TESTS=1; BUILD=1 ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ "$BUILD" -eq 0 ]]; then
  usage
  exit 0
fi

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

VERSION_FILES=(
  pyproject.toml
  scripts/build_and_install.py
  src/box_studio/__init__.py
  src/box_studio/plugin_main.py
)
VERSION_BACKUP="$(mktemp -d)"
restore_version_files() {
  local file
  for file in "${VERSION_FILES[@]}"; do
    cp "$VERSION_BACKUP/$(basename "$file")" "$file"
  done
}
trap 'rm -rf "$VERSION_BACKUP"' EXIT

for file in "${VERSION_FILES[@]}"; do
  cp "$file" "$VERSION_BACKUP/$(basename "$file")"
done

NEW_VERSION="$("$PYTHON_BIN" - <<'PY'
import re
import tomllib
from pathlib import Path

root = Path(".")
pyproject_path = root / "pyproject.toml"
data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
current = str(data["tool"]["orcaslicer"]["plugin"]["version"]).strip()
match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", current)
if not match:
    raise SystemExit(f"Plugin version must be X.Y.Z, got {current!r}")
new = f"{match.group(1)}.{match.group(2)}.{int(match.group(3)) + 1}"

updates = {
    pyproject_path: (
        re.compile(r'(?m)^version = "[^"]+"'),
        f'version = "{new}"',
    ),
    root / "scripts" / "build_and_install.py": (
        re.compile(r'DEFAULT_PLUGIN_VERSION = "[^"]+"'),
        f'DEFAULT_PLUGIN_VERSION = "{new}"',
    ),
    root / "src" / "box_studio" / "__init__.py": (
        re.compile(r'__version__ = "[^"]+"'),
        f'__version__ = "{new}"',
    ),
    root / "src" / "box_studio" / "plugin_main.py": (
        re.compile(re.escape(f'"{current}"')),
        f'"{new}"',
    ),
}

for path, (pattern, replacement) in updates.items():
    text = path.read_text(encoding="utf-8")
    updated, count = pattern.subn(replacement, text)
    if count < 1:
        raise SystemExit(f"Could not update version in {path}")
    path.write_text(updated, encoding="utf-8")

print(f"{current} -> {new}")
PY
)"

echo "Plugin version: $NEW_VERSION"

if [[ "$INSTALL" -eq 1 ]]; then
  if ! "$PYTHON_BIN" -B -W error scripts/build_and_install.py; then
    restore_version_files
    exit 1
  fi
else
  if ! "$PYTHON_BIN" -B -W error scripts/build_and_install.py --no-install; then
    restore_version_files
    exit 1
  fi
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
