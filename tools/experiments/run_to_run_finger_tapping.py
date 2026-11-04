"""Train on run 1 and test on run 2, for every finger-tapping-2025 subject with two or more runs.

Rest vs tapping, with the dataset's signal settings and the default model input. Prints each
subject's per-second balanced accuracy, labelled with its delay, then the mean, SD and 95 % CI of
the subjects with at most ``MAX_BAD_PAIRS`` bad pairs, of the others and of everyone. Writes
nothing. S25 is in a dataset of its own, so it is not read. Results:
``docs/development/experiments/run-to-run.md``.
"""

from __future__ import annotations

from pathlib import Path

from tools.datasets.finger_tapping import REST_VS_TAPPING
from tools.experiments.run_to_run import results_text, run_to_run
from tools.training.training import TrainingSetup, shrinkage_lda, svm, xgboost

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
MAX_BAD_PAIRS = 2  # in run 1 and in run 2
ALGORITHMS = {"lda": shrinkage_lda, "svm": svm, "xgboost": xgboost}  # differences: from the first
SEED = 0


def main() -> int:
    """Run the experiment and print the results."""
    setup = TrainingSetup.from_dataset(DATASET, REST_VS_TAPPING)
    results = run_to_run(DATASET, setup, ALGORITHMS, SEED)
    print(results_text(results, MAX_BAD_PAIRS, setup.window.delay_seconds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
