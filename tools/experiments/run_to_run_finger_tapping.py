"""Train on run 1 and test on run 2, for every finger-tapping-2025 subject with two or more runs.

Rest vs tapping, with the dataset's signal settings and the default model input. Prints each
subject's trial-locked balanced accuracy, its mean over t = 1–10 s and its values at
``TIMES_SECONDS``, then the mean, SD and 95 % CI of the subjects with at most ``MAX_BAD_PAIRS`` bad
pairs, of the others and of everyone. Writes nothing. S25 is in a dataset of its own, so it is not
read. Results: ``docs/development/experiments/run-to-run.md``.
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
TIMES_SECONDS = (3.0, 6.0, 10.0)  # since onset, besides the mean over t = 1–10 s


def main() -> int:
    """Run the experiment and print the results."""
    setup = TrainingSetup.from_dataset(DATASET, REST_VS_TAPPING)
    results = run_to_run(DATASET, setup, ALGORITHMS, SEED, TIMES_SECONDS)
    print(results_text(results, MAX_BAD_PAIRS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
