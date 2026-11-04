"""Compare models and presets on finger-tapping-2025, with each subject's last run held out.

Rest vs tapping and which finger, with the Reference and TS-inspired presets and four models, on the
dataset's signal settings and the default model input. S15 and S23 have one run, so nothing to hold
out; S25 is in a dataset of its own, so it is not read. Prints each subject's trial-locked balanced
accuracy, the summaries and the paired differences. Writes nothing. Results:
``docs/development/experiments/classifier-comparison.md`` and ``preset-comparison.md``.
"""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED
from tools.datasets.finger_tapping import REST_VS_TAPPING
from tools.experiments.last_run_held_out import last_run_held_out, results_text
from tools.training.training import logistic_regression, shrinkage_lda, svm, xgboost

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
FINGERS = ("thumb", "index", "middle", "ring", "little")
SCHEMES = {
    "rest vs tapping": REST_VS_TAPPING,
    "which finger": Classes(tuple((finger, (finger,)) for finger in FINGERS)),
}
PRESETS = (REFERENCE, TS_INSPIRED)
ALGORITHMS = {"lda": shrinkage_lda, "svm": svm, "logreg": logistic_regression, "xgboost": xgboost}
REFERENCE_ALGORITHM = "svm"  # what the other models are compared with, on the first preset
SEED = 0
TIMES_SECONDS = (3.0, 6.0, 10.0)  # since onset, besides the mean over t = 1–10 s
REPLAYS = 5  # combinations a session replays, chosen from the seed
ALWAYS_REPLAYED = (("01", "rest vs tapping", TS_INSPIRED.name, "lda"),)  # S01R1 → S01R2
N_JOBS = 4


def main() -> int:
    """Run the comparison and print the results."""
    scores = last_run_held_out(
        DATASET,
        SCHEMES,
        PRESETS,
        ALGORITHMS,
        seed=SEED,
        times_seconds=TIMES_SECONDS,
        replays=REPLAYS,
        always_replayed=ALWAYS_REPLAYED,
        n_jobs=N_JOBS,
    )
    print(results_text(scores, REFERENCE_ALGORITHM, PRESETS[0].name, SEED))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
