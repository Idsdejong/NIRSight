"""Train an SVM, rest vs tapping, on a finger-tapping-2025 run and save it in the dataset.

The signal settings (preset, baseline rule, processing rate) come from the dataset's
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
    svm,
    training_windows,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
RECORDING = "sub-01/nirs/sub-01_task-tapping_run-01_nirs.snirf"  # S01R1; never S25
UNTIL_SECONDS: float | None = None  # the last window end used; None: the whole run
NAME = "s01r1-svm"
SEED = 0


def main() -> int:
    """Train on the configured run and save the model; return 1 if the name is taken."""
    item = TrainingItem(DATASET / RECORDING, UNTIL_SECONDS)
    setup = TrainingSetup.from_dataset(DATASET, REST_VS_TAPPING)
    windows = [training_windows(item.path, setup, item.until_seconds)]
    model = fit(windows, setup, NAME, "svm", svm, SEED)
    try:
        paths = save_in_datasets(model, [item])
    except FileExistsError as error:
        print(f"error: {error}")
        return 1
    print(summary(model, windows, paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
