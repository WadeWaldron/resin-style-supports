#!/bin/bash
# Copies the Resin Style Supports plugin from this folder into Orca Slicer.
# Usage: ./deploy.sh              run the tests, then deploy (close Orca first)
#        ./deploy.sh --skip-tests deploy without running the tests
# The plugin has to have been installed once through Orca (Plugins > Install local plugin),
# so Orca has its install record. After that, this script replaces the file and updates the version.
set -euo pipefail

NAME="resin_style_supports"
PLUGIN_DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$PLUGIN_DIR/$NAME.py"
TESTS="$PLUGIN_DIR/test_$NAME.py"
INSTALL_DIR="$HOME/Library/Application Support/OrcaSlicer/orca_plugins/$NAME.py"
STATE="$INSTALL_DIR/.install_state.json"

if pgrep -qi "orcaslicer"; then
  echo "Orca Slicer is running. Close it first, then run this again." >&2
  exit 1
fi

if [[ ! -f "$STATE" ]]; then
  echo "The plugin isn't installed in Orca yet. Install it once with Plugins > Install local plugin," >&2
  echo "picking $SOURCE, then use this script for updates." >&2
  exit 1
fi

version=$(sed -n 's/^# version = "\(.*\)"$/\1/p' "$SOURCE")
[[ -n "$version" ]] || { echo "Couldn't read the version from $SOURCE" >&2; exit 1; }

if [[ "${1:-}" != "--skip-tests" ]]; then
  echo "Running tests..."
  uv run --no-project --with shapely --with numpy python -I "$TESTS" | tail -1
  rm -rf "$PLUGIN_DIR/__pycache__"
fi

installed=$(jq -r '.installed_version' "$STATE")
cp "$SOURCE" "$INSTALL_DIR/$NAME.py"
jq --arg v "$version" '.installed_version = $v' "$STATE" > "$STATE.tmp" && mv "$STATE.tmp" "$STATE"

echo "Deployed Resin Style Supports $version (was $installed) to Orca Slicer."
