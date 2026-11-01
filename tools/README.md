# Development tools

Run these modules from the repository root after `uv sync --locked`. This installs the default
`dev` dependency group, which includes the `tools` group (workbook support via `openpyxl`). For
tools without test/lint dependencies, use `uv sync --locked --no-dev --group tools`.

| Directory | Responsibility |
|---|---|
| `training/` | Run preparation, model factories/fitting and bundle creation |
| `batch/` | Evaluation folds, replay orchestration, batch execution, tables and summaries |
| `experiments/` | Particular comparisons and their settings |
| `datasets/` | Dataset discovery, label schemes and demographics |
| `turbosatori/` | Export and acquisition audits; numerical compatibility code stays in `src/` |
| `diagnostics/` | UI rendering, measurements and development validation drives |

```powershell
uv run python -m tools.training.train_bundle
uv run python -m tools.batch.batch_run
uv run python -m tools.experiments.compare_presets
```

Edit the launchers' `# EDIT THESE CONSTANTS` blocks before a run. Use module invocation (`-m`)
so imports resolve from the checkout without modifying `PYTHONPATH`. Inputs and output paths
resolve relative to the repository, not the shell's working directory. The detailed contracts,
settings and outputs are in [development tools](../docs/development/tools.md).

The program wheel excludes this package. Tools import shared processing, feature computation,
bundle contracts, inference and scoring from `fnirs_analyses`; program modules never import tools.
Model files hold third-party estimators, so an installed program can load tool-trained bundles
without this checkout. Tool tests live in `tests/tools/`; shared test fixtures live in
`tests/conftest.py`.

## Audits and reviews

These preserve the reusable scripts previously stored beside ignored artifacts. They do not run
on import. Their inputs remain local; generated reports and images remain under `outputs/`.

| Command (`uv run python -m …`) | Required local inputs | New output |
|---|---|---|
| `tools.turbosatori.verify_exports` | Published S01/S03 inputs and the complete `data/ts-exports` collection documented in the TS report | `outputs/turbosatori/export-audit/` |
| `tools.turbosatori.audit_sport2` | `data/Sport2FingerTapping` with its BIDS sidecars | `outputs/turbosatori/sport2-audit.json` |
| `tools.diagnostics.render_review` | S01R2, its protocol and the S01R1 reference bundle; optional `QT_SCALE_FACTOR` | `outputs/diagnostics/theme-review/scale-<scale>/` |
| `tools.diagnostics.colour_spacing_review` | Same as theme review; optionally the original theme screenshot for comparison | `outputs/diagnostics/colour-spacing-review/` |
| `tools.diagnostics.m7_validation` | S01R1/R2 and the protocol | `outputs/diagnostics/m7-validation/` |
| `tools.diagnostics.m8_validation` | S01 data, reference bundle and montage; Windows LSL replay utility | `outputs/diagnostics/m8-validation/` |

The M7/M8 drives exercise private widget interfaces and time-sensitive behavior; they are
development harnesses, not supported program commands or benchmark guarantees. The M8 drive
starts a separate LSL replay process and records its stream. Existing reports in the original
output folders remain historical evidence. New reports use the folders above.

Theme/palette rendering and M8 require a bundle with the current preset format. Select it using
`BUNDLE` in `render_review.py` or `m8_validation.py`; palette review uses the shared renderer's
setting. Retrain into a new folder if a local historical bundle uses an unsupported preset format.

One-time data repair scripts in `outputs/sport2-trigger-import/` remain with their original
backups and hash manifests. They modify acquisition files and are not general audit tools.
Documentation-migration scratch scripts and dependency caches are also not maintained tools.
The standalone SNIRF-to-NIRS converter remains a supported headless utility at
`src/scripts/snirf-nirs.py`; streaming utilities and the deprecated offline package retain
their existing locations and entry points.
