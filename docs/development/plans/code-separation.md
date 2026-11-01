# Program and tooling code separation

Accepted on 2026-10-30; implemented as migration step 2 on 2026-10-31, after the documentation
separation. This record describes the resulting paths and the checks for the boundary.

## Implemented layout

```text
src/
  fnirs_analyses/       GUI, engine, supported headless replay and shared runtime algorithms
  fnirs_streaming/      supported LSL utilities
  fnirs_offline/        retained deprecated package and entry point
  scripts/             supported standalone SNIRF-to-NIRS converter
tools/
  training/            training entry points and training-only support
  batch/               batch execution, evaluation orchestration and report generation
  experiments/         particular comparisons and their settings
  turbosatori/         replication, export audits and comparison utilities
  diagnostics/         profiling and UI/development checks
  datasets/            dataset-specific discovery, metadata and experiment helpers
docs/
  program/             current behavior, architecture, methods and choices
  development/         workflows, plans, experiments and evidence
tests/                 runtime and tool tests
outputs/               generated artifacts, ignored
```

## Boundary

Training and batch runs live in `tools/`, including their dataset-specific launchers and
reusable orchestration. Shared processing, window/feature computation, bundle contracts,
inference and scoring remain in program code. Tools import program code; the program must
not import tools. Supported headless replay remains part of the program.

Preserve maintained streaming utilities. `fnirs_offline` is deprecated but still packaged and
has an entry point; changing its status is a separate deliberate decision, not an incidental
effect of this migration. The TS-compatible algorithms used by presets stay in `processing/`;
the audit and reproduction harnesses belong in tools.

## Caller inventory and moves

The paths in the left column are the former locations, relative to `src/fnirs_analyses/`
unless otherwise specified. There are no compatibility wrappers that make runtime depend on tools.

| Former location | Current location | Callers and reason |
|---|---|---|
| `train_bundle.py` | `tools/training/train_bundle.py` | Training launcher and reference-test fixture |
| `classify/training.py` | `tools/training/training.py` | Training launcher, batch runner and test fixtures; no runtime callers |
| `classify/runs.py` | `tools/training/runs.py` | Training preparation and evaluation; supported headless replay uses Session instead |
| `classify/models.py` factories/fitting | `tools/training/models.py` | Training and candidate validation; `classify/models.py` retains inference protocol and supported identifiers for bundle loading |
| `classify/evaluation.py` | `tools/batch/evaluation.py` | Folds, batch replay and report orchestration; numerical scoring stays in `classify/scoring.py` |
| `batch/*.py` | `tools/batch/*.py` | Batch-only inputs, settings, runner, tables and summaries |
| `batch_run.py` | `tools/batch/batch_run.py` | Dataset-specific batch launcher |
| `compare_presets.py` | `tools/experiments/compare_presets.py` | M10.4 experiment settings and output summaries |
| `datasets/*.py` | `tools/datasets/*.py` | Dataset discovery, label schemes and ages for tool launchers/tests |
| `tests/fnirs_analyses/batch/`, `datasets/` | `tests/tools/batch/`, `datasets/` | Tests follow their tools |
| `tests/fnirs_analyses/classify/test_{training,runs,models,reference_run}.py` | `tests/tools/training/` | Training-specific tests |
| `tests/fnirs_analyses/classify/test_evaluation.py` | `tests/tools/batch/test_evaluation.py` | Evaluation tests |
| `tests/fnirs_analyses/conftest.py` | `tests/conftest.py` | Shared fixtures and data/LSL marker behavior apply to both suites |

Promoted reproducible harnesses, with original ignored artifacts retained:

| Original script | Versioned tool |
|---|---|
| `outputs/m10-4-export-audit/verify_exports.py` | `tools/turbosatori/verify_exports.py` |
| `outputs/turbosatori-diagnostics/audit_sport2.py` | `tools/turbosatori/audit_sport2.py` |
| `outputs/theme-review/render_review.py` | `tools/diagnostics/render_review.py` |
| `outputs/colour-spacing-review/review.py` | `tools/diagnostics/colour_spacing_review.py` |
| `outputs/m7_validation/drive.py` | `tools/diagnostics/m7_validation.py` |
| `outputs/m8_validation/drive.py` | `tools/diagnostics/m8_validation.py` |

Imports no longer run these harnesses. Palette review calls the shared renderer directly instead
of rewriting and executing its source. New audit output goes to `outputs/turbosatori/` and review
output to `outputs/diagnostics/`, preserving the original evidence folders. One-time trigger
repairs remain with their backup/hash manifests under `outputs/sport2-trigger-import/`;
documentation migration scratch code and cached dependencies are not maintained tooling.

## Commands, dependencies and packaging

Run from the checkout root, using modules so the `tools` package resolves:

```powershell
uv sync --locked
uv run python -m tools.training.train_bundle
uv run python -m tools.batch.batch_run
uv run python -m tools.experiments.compare_presets
```

Launcher root calculations still resolve the checkout correctly: both their old and new files
are two directory levels below it. Protocol, dataset, bundle and output locations are unchanged.
`openpyxl` moved from runtime requirements to the `tools` dependency group, which `dev` includes.
Runtime estimator dependencies remain because joblib bundles need them when loading. Wheel
packages are explicitly limited to the three program packages; no repository tools are included.
Tool tests check factory identifiers against the runtime's supported identifiers.

See [tools](../../../tools/README.md) for all audit commands and required local inputs, and
[architecture](../../program/architecture.md#layers) for the enforced import directions.

## Migration checklist

- [x] Inventory callers and classify runtime, shared and tooling-only responsibilities.
- [x] Move training, batch, experiment and dataset tooling; retain one copy of shared algorithms.
- [x] Preserve useful audit/review scripts currently under ignored `outputs/` in versioned tools.
- [x] Update imports, launcher commands and `Path(__file__).parents[...]` assumptions together.
- [x] Update package/dependency configuration, layer guards and dataset guards for the boundary.
- [x] Preserve predictions, scores, serialized formats and reproducibility; run affected tests.
- [x] Check installed-package contents and update all documentation paths to the actual moves.

## Verification

The migration captured a baseline before moving code, then repeated it afterward. LDA, SVM,
logistic regression and XGBoost produced exactly equal prediction arrays, scores and bundle
metadata. All ten synthetic batch artifacts (tables, summaries, settings and bundle JSON) were
byte-identical. Previously saved bundles remained loadable. This is a relocation check, not a
new scientific experiment; the earlier result tables and validation limits remain unchanged.

Additional checks on 2026-10-31:

- Full local suite: 1,433 passed initially; five environment-sensitive tests failed. Two
  provenance checks passed when their temporary folder was outside the Git checkout; three LSL
  discovery checks passed with an isolated `KnownPeers = {127.0.0.1}` configuration. The lab's
  existing `lsl_api.cfg` was left unchanged. All nine newly added import checks also passed:
  1,447 collected tests are covered by the full run and targeted reruns.
- All 27 relocated source/test files retain their executable bodies apart from imports and
  docstrings. All seven model construction/fitting function bodies are unchanged.
- Built and installed the wheel into an isolated scratch target. All 173 analysis modules
  imported with `tools`, `tests` and `openpyxl` blocked; eight pre/post-migration batch bundles
  replayed through the installed Session with exactly equal probabilities. `gratzer.tsv`, the
  streaming package and the deprecated offline package/entry point remain available.
- Both TS/Sport2 audits ran successfully. The shared theme/palette renderer produced all six
  tabs, five control states and layout measurements. M7's replay/UI drive completed. M8's LSL
  recording drive replayed 166 samples and matched all 12 saved predictions exactly. These are
  harness smoke checks; they do not replace the earlier timing or scientific result records.
- The UI drives used a fresh S01R1 bundle in ignored scratch output. The checkout's existing
  default bundle contains an older, already-unsupported preset format and was left untouched;
  the renderer and M8 drive expose a `BUNDLE` constant for selecting a current bundle.
- Ruff, changed-file formatting, lockfile consistency, whitespace and 233 local documentation
  links passed. All nine design assets and the 51 original milestone task statuses are retained.
