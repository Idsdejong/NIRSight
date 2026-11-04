"""Train XGBoost, rest vs tapping, on the start of a Sport2 run and save it in the dataset.

Only windows that end by ``UNTIL_SECONDS`` are used, so the rest of the run is held out: a session
replaying it predicts only after the trained span. The signal settings come from the dataset's
``nirsight.json``. Prints the windows per class, the trained span and the saved files. Exits 0
once saved, 1 when the name is taken.
"""

from __future__ import annotations

from pathlib import Path

from tools.datasets.finger_tapping import REST_VS_TAPPING
from tools.training.training import (
    TrainingItem,
    TrainingSetup,
    fit,
    save_in_datasets,
    summary,
    training_windows,
    xgboost,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "sport2"
RECORDING = "sub-Sub12/nirs/sub-Sub12_task-Motor_run-01_nirs.snirf"
UNTIL_SECONDS: float | None = 250.0  # the last window end used; None: the whole run
NAME = "sub12-250s-xgboost"
SEED = 0


def main() -> int:
    """Train on the configured run's start and save the model; return 1 if the name is taken."""
    item = TrainingItem(DATASET / RECORDING, UNTIL_SECONDS)
    setup = TrainingSetup.from_dataset(DATASET, REST_VS_TAPPING)
    windows = [training_windows(item.path, setup, item.until_seconds)]
    model = fit(windows, setup, NAME, "xgboost", xgboost, SEED)
    try:
        paths = save_in_datasets(model, [item])
    except FileExistsError as error:
        print(f"error: {error}")
        return 1
    print(summary(model, windows, paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
