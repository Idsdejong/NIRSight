"""Train the sweep's chosen model, rest vs tapping, on an own-nirsport2 run and save it there.

The configuration is the RQ4 sweep's choice: the Sweep preset, 4 s windows, no label delay, the
mean and slope of HbO and HbR, logistic regression (C = 1), with balanced class weights because a
run has 4 cued rests against 20 taps. The rest class is the cued rest (``still``). The baseline
rule, processing rate and quality thresholds come from the dataset's ``nirsight.json``. A session
that predicts with the model needs the Sweep preset and the recording's rate and pairs. Prints the
windows per class, the trained span and the saved files. Exits 0 once saved, 1 when the name is
taken.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.processing.presets import SWEEP
from tools.datasets.own_nirsport2 import REST_VS_TAPPING
from tools.training.training import (
    TrainingItem,
    TrainingSetup,
    balanced_logistic_regression,
    fit,
    save_in_datasets,
    summary,
    training_windows,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "own-nirsport2"
RECORDING = "sub-01/nirs/sub-01_task-tapping_run-02_nirs.snirf"
UNTIL_SECONDS: float | None = None  # the last window end used; None: the whole run
NAME = "s01r2-sweep-lr-balanced"
SEED = 0


def main() -> int:
    """Train on the configured run and save the model; return 1 if the name is taken."""
    item = TrainingItem(DATASET / RECORDING, UNTIL_SECONDS)
    setup = TrainingSetup.from_dataset(DATASET, REST_VS_TAPPING, window=WindowSpec(4.0))
    setup = replace(setup, preset=SWEEP)
    windows = [training_windows(item.path, setup, item.until_seconds)]
    model = fit(
        windows, setup, NAME, "logistic_regression (balanced)", balanced_logistic_regression, SEED
    )
    try:
        paths = save_in_datasets(model, [item])
    except FileExistsError as error:
        print(f"error: {error}")
        return 1
    print(summary(model, windows, paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
