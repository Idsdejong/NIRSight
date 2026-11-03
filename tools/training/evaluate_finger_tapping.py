"""Test a dataset model on a finger-tapping-2025 run, in a headless session of the program.

The replay runs at max speed with the dataset's ``nirsight.json`` settings. Prints the checks,
the first prediction and the scores. Exits 0 when the model ran, 1 when it never predicted.
"""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.session.dataset import model_path
from tools.training.evaluation import evaluate, report

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
RECORDING = "sub-01/nirs/sub-01_task-tapping_run-02_nirs.snirf"  # S01R2; never S25
MODEL = "s01r1-svm"


def main() -> int:
    """Replay the configured run with the model and print the report."""
    status = evaluate(DATASET / RECORDING, model_path(DATASET, MODEL))
    print(report(status))
    return 0 if len(status.predictions) else 1


if __name__ == "__main__":
    raise SystemExit(main())
