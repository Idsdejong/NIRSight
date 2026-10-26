"""Interactive terminal monitor for a live fNIRS LSL stream.

Pick source–detector pairs and wavelengths, switch between raw intensity and
optical density, check per-channel signal quality, and see the triggers of a
marker stream next to the data. LSL serves every inlet
independently, so this can run while Turbo-Satori reads the same stream.
Run it in Windows Terminal; the footer lists the keys.
"""

from __future__ import annotations

from fnirs_analyses.monitor.app import MonitorApp
from fnirs_analyses.realtime.source import LslSource

# EDIT THESE CONSTANTS
STREAM_NAME = "Aurora"
STREAM_TYPE = "NIRS"
SOURCE_ID = None
CONNECTION_TIMEOUT_SECONDS = 5.0
REFRESH_MS = 250
DEFAULT_WINDOW_SECONDS = 60
MAX_WINDOW_SECONDS = 300  # longest window the +/- keys reach; sizes the buffers
INITIAL_PAIRS = 1  # how many source–detector pairs are selected at start
MARKER_STREAM_NAME = None  # None takes the trigger stream on the data stream's host
MARKER_STREAM_TYPE = "Markers"  # None ignores triggers
TRIGGER_LABELS: dict[int, str] = {}  # names shown next to trigger values, e.g. {1: "rest"}


def main() -> int:
    app = MonitorApp(
        lambda: LslSource.connect(
            STREAM_NAME,
            STREAM_TYPE,
            SOURCE_ID,
            CONNECTION_TIMEOUT_SECONDS,
            marker_name=MARKER_STREAM_NAME,
            marker_type=MARKER_STREAM_TYPE,
        ),
        refresh_ms=REFRESH_MS,
        window_seconds=DEFAULT_WINDOW_SECONDS,
        max_window_seconds=MAX_WINDOW_SECONDS,
        initial_pairs=INITIAL_PAIRS,
        trigger_labels=TRIGGER_LABELS,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
