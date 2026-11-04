"""Test a dataset model on a Sport2 run, in a headless session of the program.

On the run the model was trained on, the session predicts and scores only after the trained span.
The replay runs at max speed with the dataset's ``nirsight.json`` settings. Prints the checks,
the first prediction and the scores. Exits 0 when the model ran, 1 when it never predicted.
"""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.session.dataset import model_path
from tools.training.evaluation import evaluate, report

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "sport2"
RECORDING = "sub-Sub12/nirs/sub-Sub12_task-Motor_run-01_nirs.snirf"
MODEL = "sub12-250s-xgboost"


def main() -> int:
    """Replay the configured run with the model and print the report."""
    status = evaluate(DATASET / RECORDING, model_path(DATASET, MODEL))
    print(report(status))
    return 0 if len(status.predictions) else 1


if __name__ == "__main__":
    raise SystemExit(main())
