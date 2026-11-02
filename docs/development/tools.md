# Development tools

Dataset helpers, Turbo-Satori audits and diagnostics live in `tools/` under the accepted
[repository boundary](../program/decisions.md#repository-separation-2026-10-30). Run them as
modules from the checkout root after `uv sync --locked` (default `dev` includes the `tools`
dependency group). For tooling without test/lint packages, use
`uv sync --locked --no-dev --group tools`. The program wheel excludes tools and workbook support.
The commands, inputs and outputs are listed in the [tools README](../../tools/README.md).

## Training and batch (removed)

Training, batch evaluation and the preset comparison were deleted in M13.3 (2026-11-02), as part
of [dataset-owned BIDS experiments](plans/bids-datasets.md). They will be re-added against the
new model format. Until then no tool fits a model; tests fit a small LDA bundle themselves
(`tests/fnirs_analyses/helpers.synthetic_bundle`).

The deleted code (`tools/training/`, `tools/batch/`, `tools/experiments/`, their tests and the
M7/M8 validation drives) and this document's description of it are in commit `0ccb1cf`. The
results it produced stay in [classifier comparison](experiments/classifier-comparison.md),
[preset comparison](experiments/preset-comparison.md) and the
[reference run](experiments/reference-run.md).

## Dataset helpers

`tools/datasets/finger_tapping.py` holds what is specific to the
[finger-tapping dataset](datasets/finger-tapping-2025.md): run discovery (`discover_runs`,
`find_run`), the runs' documented exceptions, and the participants' ages from the dataset's
demographics workbook (`read_ages`, which refuses missing or invalid ages).
