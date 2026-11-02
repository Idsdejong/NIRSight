"""Open the app on a recording of a BIDS dataset, with the dataset's settings and model, and watch
the classification live.

The settings (marker map, baseline rule, pipeline, quality thresholds, processing rate) and the
model come from the dataset's ``nirsight.json``; edits in the app are saved there. Another
recording or dataset can be opened in the Session tab. Exits with the app's exit code, or 1 when
the recording can't be read.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fnirs_analyses.app.main import run_app
from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.session.dataset import load_config
from fnirs_analyses.session.factory import FileSpec, open_session

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
RECORDING = "sub-01/nirs/sub-01_task-tapping_run-02_nirs.snirf"  # S01R2; never S25


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    source = FileSpec(DATASET / RECORDING)
    try:
        config = load_config(DATASET)
        runner = open_session(source, config.settings, model=config.model_file(DATASET))
    except (OSError, ValueError) as error:
        print(f"error: {error}")
        return 1
    return run_app(runner, source, AppFolders(REPO_ROOT / "data", REPO_ROOT / "recordings"))


if __name__ == "__main__":
    raise SystemExit(main())
