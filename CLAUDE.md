# CLAUDE.md

Resin Style Supports: an OrcaSlicer slicing-pipeline plugin that adds resin-style point supports (thin pins with tapered tips) to FDM prints. Single file: `resin_style_supports.py`.

## Files

* `resin_style_supports.py`: the plugin. PEP 723 header with name, version and dependencies; Orca uses the file name as the plugin ID, so don't rename it.

* `test_resin_style_supports.py`: test harness. Stubs the `orca` module, builds synthetic layers and checks contact placement and routing.

* `resin_style_supports_design.md`: design doc. Design changes go here first, then into the code.

* `docs/placement/`: the design doc's diagrams, drawn by `draw_expected.py` from the design rules, not from the plugin. Redraw them when a rule or a setting they show changes.

* `deploy.sh`: runs the tests and copies the plugin into Orca's plugin folder (macOS: `~/Library/Application Support/OrcaSlicer/orca_plugins/resin_style_supports.py/`), updating the installed version in `.install_state.json`.

## Commands

* Tests: `uv run --no-project --with shapely --with numpy python -I test_resin_style_supports.py`. Remove `__pycache__` afterwards. The model runs use fixed settings (`BASELINE` in the harness), not the plugin's defaults, so counts stay comparable across versions; don't change it casually.

* Deploy: `./deploy.sh` (Orca must be closed; the plugin must have been installed once through Orca).

## Conventions

* Bump `# version` in the plugin header for each change, and keep README.md and the design doc in step with the code.

* Setting names follow Orca's terms where one exists, but all values live in the plugin's own config; it reads no Orca support settings except Enable support (must be off). Changing a setting's meaning or units needs a new config key, so old saved values can't be misread.

* Licensed AGPL-3.0-only (fork of Gartov's Resin Supports). Keep all copyright notices.
