"""Replay a recording through the session engine without a GUI, printing one status line a second.

The settings and the model come from the dataset's ``nirsight.json``.

Each line shows the replay time, the run state, the backlog, the baseline, the quality flags and
the latest marker; with a model, also the model's warm-up or its prediction and scores. New
session messages (baseline found, flags frozen, first prediction, …) are printed above it. Exits
0 when replay finishes and 1 when the session fails.
"""

from __future__ import annotations

import time
from pathlib import Path

from fnirs_analyses.session.dataset import load_config
from fnirs_analyses.session.factory import FileSpec, open_session
from fnirs_analyses.session.snapshot import RunState, Snapshot
from fnirs_analyses.session.status_line import status_line
from fnirs_analyses.sources.file import MAX_SPEED  # noqa: F401 - for SPEED

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
RECORDING = "sub-01/nirs/sub-01_task-tapping_run-02_nirs.snirf"  # S01R2; never S25
SPEED = 10.0  # × real time: 1.0, 2.0, 10.0 or MAX_SPEED
PRINT_INTERVAL_SECONDS = 1.0

_ENDED = {RunState.FINISHED: 0, RunState.FAILED: 1}


def main() -> int:
    config = load_config(DATASET)
    source = FileSpec(DATASET / RECORDING, SPEED)
    printed = 0
    with open_session(source, config.settings, model=config.model_file(DATASET)) as runner:
        while True:
            time.sleep(PRINT_INTERVAL_SECONDS)
            snapshot = runner.latest
            if snapshot is not None:
                printed = _print(snapshot, printed)
            if runner.error is not None:
                print(f"error: {runner.error}")
                return 1
            if snapshot is not None and snapshot.stream.state in _ENDED:
                return _ENDED[snapshot.stream.state]


def _print(snapshot: Snapshot, printed: int) -> int:
    """Print the messages numbered above ``printed`` and the status line; return the last number."""
    for message in snapshot.messages:
        if message.number > printed:
            print(f"{message.level}: {message.text}")
            printed = message.number
    print(status_line(snapshot))
    return printed


if __name__ == "__main__":
    raise SystemExit(main())
