# Development tools

Run these modules from the repository root after `uv sync --locked`. This installs the default
`dev` dependency group, which includes the `tools` group (workbook support via `openpyxl`). For
tools without test/lint dependencies, use `uv sync --locked --no-dev --group tools`.

| Directory | Responsibility |
|---|---|
| `datasets/` | Dataset discovery, exceptions, demographics, the Sport2 conversion to BIDS and the position presets |
| `turbosatori/` | Export and acquisition audits, the `.ntc` and GLM export readers and the GLM comparison; numerical compatibility code stays in `src/` |
| `diagnostics/` | UI rendering and measurements |

Training, batch and experiment tools were removed in M13.3 and will be re-added; see
[development tools](../docs/development/tools.md#training-and-batch-removed).

Edit the launchers' `# EDIT THESE CONSTANTS` blocks before a run. Use module invocation (`-m`)
so imports resolve from the checkout without modifying `PYTHONPATH`. Inputs and output paths
resolve relative to the repository, not the shell's working directory.

The program wheel excludes this package. Tools import shared code from `fnirs_analyses`; program
modules never import tools. Tool tests live in `tests/tools/`; shared test fixtures live in
`tests/conftest.py`.

## Audits and reviews

These preserve the reusable scripts previously stored beside ignored artifacts. They do not run
on import. Their inputs remain local; generated reports and images remain under `outputs/`.

| Command (`uv run python -m …`) | Required local inputs | New output |
|---|---|---|
| `tools.turbosatori.verify_exports` | Published S01/S03 inputs and the complete `data/raw/ts-exports` collection documented in the TS report | `outputs/turbosatori/export-audit/` |
| `tools.turbosatori.compare_glm` | The Sport2 `none` and `default` exports in `data/raw/comparison-data` | The Response GLM against TS's GLM results and AR orders, on the console |
| `tools.datasets.export_montages` | `data/bids/finger-tapping-2025` and `data/bids/sport2` | The position presets `data/montages/<name>_optodes.tsv` and `_coordsystem.json` |
| `tools.datasets.sport2_to_bids` | The original Sport2 dataset in `data/raw/Sport2FingerTapping` | `data/bids/sport2/` and a loss report on the console; validated when `bids-validator-deno` is installed |
| `tools.diagnostics.render_review` | S01R2 and the finger-tapping marker map; optional `QT_SCALE_FACTOR` | `outputs/diagnostics/theme-review/scale-<scale>/` |
| `tools.diagnostics.colour_spacing_review` | Same as theme review; optionally the original theme screenshot for comparison | `outputs/diagnostics/colour-spacing-review/` |

The reviews render the app without a model, since no tool trains one until training returns.
Existing reports in the original output folders remain historical evidence; new reports use the
folders above.

One-time data repair scripts in `outputs/sport2-trigger-import/` remain with their original
backups and hash manifests. They modify acquisition files and are not general audit tools.
Documentation-migration scratch scripts and dependency caches are also not maintained tools.
The standalone SNIRF-to-NIRS converter remains a supported headless utility at
`src/scripts/snirf-nirs.py`; streaming utilities retain their existing locations and entry
points.
