"""Replay a recording through the session engine without a GUI, printing one status line a second.

Each line shows the replay time, the run state, the backlog, the baseline, the quality flags and
the latest trigger; with a bundle, also the model's warm-up or its prediction and scores. New
session messages (baseline found, flags frozen, first prediction, …) are printed above it. Train a
bundle with train_bundle.py first. Exits 0 when the recording has been replayed and 1 when the
session fails.
"""

from __future__ import annotations

import time
from pathlib import Path

from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.formats import read_recording
from fnirs_analyses.session.commands import LoadBundle
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import RunState, Snapshot
from fnirs_analyses.session.status_line import status_line
from fnirs_analyses.sources.file import MAX_SPEED, FileSource  # noqa: F401 - for SPEED
from fnirs_analyses.sources.reader import SourceReader

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
FILE = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025" / "S01" / "S01R2_TRIM.nirs"
BUNDLE: Path | None = REPO_ROOT / "bundles" / "s01r1_lda_rest_vs_tapping"  # None: no model
PROTOCOL: Path | None = REPO_ROOT / "protocols" / "finger_tapping_2025.json"  # None: raw values
BASELINE: FirstSeconds | ProtocolBaseline = ProtocolBaseline()  # or FirstSeconds(20.0)
SPEED = 10.0  # × real time: 1.0, 2.0, 10.0 or MAX_SPEED
PRINT_INTERVAL_SECONDS = 1.0

_ENDED = {RunState.FINISHED: 0, RunState.FAILED: 1}


def main() -> int:
    recording = read_recording(FILE)
    protocol = None if PROTOCOL is None else load_protocol(PROTOCOL)
    source = FileSource(recording, speed=SPEED)
    reader = SourceReader(source)
    session = Session(
        reader, SessionSettings(protocol=protocol, baseline_rule=BASELINE), transport=source
    )
    reader.start()
    printed = 0
    runner = SessionRunner(session)
    if BUNDLE is not None:
        runner.submit(LoadBundle(BUNDLE))  # before the first step, so even a fast replay runs it
    with runner:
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
