#!/bin/bash
# Development tool, macOS only: tries out code changes to Resin Style Supports in OrcaSlicer.
# To just use the plugin, install it through Orca instead (Plugins > Install local plugin).
#
# Replaces the copy of the plugin installed in Orca with the one in this folder, and updates the
# version in Orca's install record. It can't do the first install: Orca creates that record.
#
# Usage: ./deploy.sh              run the tests, then replace the installed copy (close Orca first)
#        ./deploy.sh --skip-tests replace it without running the tests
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
  echo "picking $SOURCE. This script only updates a plugin that's already installed." >&2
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
