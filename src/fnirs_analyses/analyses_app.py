"""Open the app on a finger tapping recording: replay it with a protocol, a baseline rule and a
classifier bundle, and watch the classification live.

Train a bundle with tools/training/train_bundle.py first; a missing bundle shows a message. Another
file, protocol or bundle can be picked in the app. Exits with the app's exit code, or 1 when the
file or protocol can't be read.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from fnirs_analyses.app.main import run_app
from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.session.factory import FileSpec, find_lsl_spec, open_session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.file import MAX_SPEED  # noqa: F401 - for SPEED

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025"

# EDIT THESE CONSTANTS
FILE = DATA / "S01" / "S01R2_TRIM.nirs"  # never S25
STREAM: str | None = None  # e.g. "Aurora"; None replays FILE
STREAM_TIMEOUT_SECONDS = 2.0
PROTOCOL: Path | None = REPO_ROOT / "protocols" / "finger_tapping_2025.json"  # None: raw values
BASELINE: FirstSeconds | ProtocolBaseline = ProtocolBaseline()  # or FirstSeconds(20.0)
BUNDLE: Path | None = REPO_ROOT / "bundles" / "s01r1_lda_rest_vs_tapping"  # None: no model
SPEED = 1.0  # × real time: 1.0, 2.0, 10.0 or MAX_SPEED


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        source = (
            FileSpec(FILE, SPEED)
            if STREAM is None
            else find_lsl_spec(STREAM, STREAM_TIMEOUT_SECONDS)
        )
        if STREAM is not None:
            source = replace(source, record_to=str(REPO_ROOT / "recordings"))
        protocol = None if PROTOCOL is None else load_protocol(PROTOCOL)
        settings = SessionSettings(protocol=protocol, baseline_rule=BASELINE)
        runner = open_session(source, settings, bundle=BUNDLE)
    except (OSError, ValueError) as error:
        print(f"error: {error}")
        return 1
    folders = AppFolders(
        REPO_ROOT / "protocols",
        REPO_ROOT / "bundles",
        DATA,
        REPO_ROOT / "montages",
        REPO_ROOT / "recordings",
        REPO_ROOT / "presets",
    )
    return run_app(runner, source, folders)


if __name__ == "__main__":
    raise SystemExit(main())
