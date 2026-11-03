"""Open the app with no session, as a new user sees it.

A recording of a dataset under ``data/bids`` is opened, a file imported or a stream connected in
the Session tab. The settings (marker map, baseline rule, pipeline, quality thresholds, processing
rate) and the model come from the dataset's ``nirsight.json``; edits in the app are saved there.
Exits with the app's exit code.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fnirs_analyses.app.main import run_app
from fnirs_analyses.app.tabs.base import AppFolders

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return run_app(AppFolders(REPO_ROOT / "data"))


if __name__ == "__main__":
    raise SystemExit(main())
