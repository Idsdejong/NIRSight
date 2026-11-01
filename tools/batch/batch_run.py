"""Compare classifiers on the finger tapping runs: train per subject, test on the last run.

For every label scheme, subject and candidate, a model is trained on the subject's earlier runs,
saved as a bundle and replayed on the last run through the live model, so its numbers are the
ones the app shows for that file and bundle. Prints a line per result and the output folder,
which holds settings.json, the features, folds.csv, predictions.csv, results.csv and the
bundles. Exits 0 once the batch is written.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from tools.batch.runner import run_batch
from tools.batch.settings import BatchRun, BatchSettings, Candidate
from tools.batch.tables import Result
from tools.datasets.finger_tapping import LABEL_SCHEMES, discover_runs, read_ages

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025"

# EDIT THESE CONSTANTS
PROTOCOL = REPO_ROOT / "protocols" / "finger_tapping_2025.json"
SUBJECTS: range | None = range(1, 4)  # None for every subject (S25 is always left out)
SCHEMES = ("rest vs tapping", "which finger")  # keys of LABEL_SCHEMES
CANDIDATES = (
    Candidate("lda", "lda"),
    Candidate("svm", "svm"),  # the linear SVM: the reference of the summary
    Candidate("logreg", "logreg"),
    Candidate("xgboost", "xgboost"),
)
REFERENCE = "svm"
EVALUATION = "last_run_held_out"  # train on a subject's earlier runs, test on the last
BASELINE: FirstSeconds | ProtocolBaseline = ProtocolBaseline()
WINDOW = WindowSpec(window_seconds=10.0, step_seconds=1.0, delay_seconds=5.0)
SEEDS = (0,)
WRITE_FEATURES = True
# Ages come from DATA / SubjectDemographics.xlsx. None for the rate uses each run's.
PROCESSING_SAMPLE_RATE_HZ: float | None = None
NAME = "s01-s03"
OUTPUT = REPO_ROOT / "outputs" / "analyses"


def main() -> int:
    """Run the configured classifier comparison and print the artifact folder."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    selected = [run for run in discover_runs(DATA) if SUBJECTS is None or run.subject in SUBJECTS]
    ages = read_ages(DATA, {run.subject for run in selected})
    runs = [
        BatchRun(
            f"S{run.subject:02d}",
            run.name,
            run.path,
            run.notes,
            ages[run.subject],
        )
        for run in selected
    ]
    settings = BatchSettings(
        name=NAME,
        protocol=load_protocol(PROTOCOL),
        tasks=tuple(Task.from_scheme(scheme, LABEL_SCHEMES[scheme]) for scheme in SCHEMES),
        candidates=CANDIDATES,
        evaluation=EVALUATION,
        reference=REFERENCE,
        baseline_rule=BASELINE,
        window=WINDOW,
        seeds=SEEDS,
        write_features=WRITE_FEATURES,
        processing_sample_rate_hz=PROCESSING_SAMPLE_RATE_HZ,
    )
    print(f"{len(runs)} runs, {len(SCHEMES)} schemes, {len(CANDIDATES)} candidates")
    folder = run_batch(settings, runs, OUTPUT, repo_root=REPO_ROOT, on_result=print_result)
    print(f"written to {folder}")
    return 0


def print_result(result: Result) -> None:
    """Print one candidate's held-out scores or its evaluation error."""
    head = f"{result.fold.group} · {result.task} · {result.candidate}"
    if len(SEEDS) > 1:
        head += f" · seed {result.seed}"
    scores = result.scores
    if scores is None:
        print(f"{head}: error: {result.error}")
        return
    accuracy = "–" if math.isnan(scores.balanced_accuracy) else f"{scores.balanced_accuracy:.2f}"
    print(
        f"{head}: bal. acc {accuracy} (chance {scores.chance:.2f}, {scores.n_scored} s) · "
        f"{scores.blocks_right} of {scores.blocks_completed} blocks"
    )


if __name__ == "__main__":
    raise SystemExit(main())
