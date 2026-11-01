"""M8 LSL/recording development drive against a separately launched replay stream."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fnirs_analyses.app.main import MainWindow, apply_theme
from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.tabs.signals import SignalsTab
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from fnirs_analyses.recorder import Recorder
from fnirs_analyses.session.factory import FileSpec, open_session
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import RunState

ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
BUNDLE = ROOT / "bundles/s01r1_lda_rest_vs_tapping"


def main() -> int:
    """Repeat the M8 development drive and write fresh diagnostics."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    slow = []
    profile_start = time.perf_counter()

    def instrument(cls, method):
        original = getattr(cls, method)

        def wrapped(self, *args, **kwargs):
            start = time.perf_counter()
            try:
                return original(self, *args, **kwargs)
            finally:
                duration = time.perf_counter() - start
                if duration > 0.003:
                    slow.append(
                        (
                            time.perf_counter() - profile_start,
                            cls.__name__ + "." + method,
                            duration * 1000,
                        )
                    )

        setattr(cls, method, wrapped)

    for cls, method in (
        (MainWindow, "_tick"),
        (SessionTab, "update_snapshot"),
        (SignalsTab, "update_snapshot"),
        (Session, "step"),
        (Recorder, "__init__"),
        (SnirfWriter, "__init__"),
    ):
        instrument(cls, method)

    OUT = ROOT / "outputs/diagnostics/m8-validation"
    OUT.mkdir(parents=True, exist_ok=True)
    log = (OUT / "replay_stream.log").open("wb")
    process = subprocess.Popen(
        [sys.executable, "src/fnirs_streaming/replay_stream.py"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    settings = SessionSettings(
        load_protocol(ROOT / "protocols/finger_tapping_2025.json"), ProtocolBaseline()
    )
    source = FileSpec(
        ROOT / "data/NIRS-FingerTappingDataset_Published2025/S01/S01R1_TRIM.nirs", paused=True
    )
    folders = AppFolders(
        ROOT / "protocols", ROOT / "bundles", ROOT / "data", ROOT / "montages", OUT / "recordings"
    )
    window = MainWindow(open_session(source, settings, bundle=BUNDLE), source, folders)
    window.resize(1440, 960)
    window.show()
    report = {}

    def wait_for(condition, timeout=15):
        if condition():
            return
        loop = QEventLoop()
        poll = QTimer()
        poll.setInterval(5)
        deadline = time.monotonic() + timeout
        failure = []

        def check():
            try:
                if condition():
                    loop.quit()
                elif time.monotonic() >= deadline:
                    failure.append(RuntimeError("Timed out driving M8 app"))
                    loop.quit()
                elif process.poll() is not None:
                    failure.append(RuntimeError("Replay stream exited"))
                    loop.quit()
            except Exception as error:
                failure.append(error)
                loop.quit()

        poll.timeout.connect(check)
        poll.start()
        loop.exec()
        poll.stop()
        if failure:
            raise failure[0]

    def newest():
        return (
            0.0 if window.runner.latest is None else window.runner.latest.stream.newest_time or 0.0
        )

    measuring = False
    last = None
    gaps = []

    def tick():
        nonlocal last
        now = time.perf_counter()
        if measuring and last is not None:
            gaps.append(now - last)
            if now - last > 0.03:
                print(
                    "long gap",
                    round((now - last) * 1000, 2),
                    "at",
                    round(now - profile_start, 2),
                    flush=True,
                )
        last = now

    timer = QTimer()
    timer.setInterval(1)
    timer.timeout.connect(tick)
    timer.start()

    try:
        wait_for(lambda: window.runner.latest is not None)
        window.show_tab("Session")
        tab = window.tabs.currentWidget()
        tab.sidebar.kinds.button(1).click()
        for _ in range(4):
            wait_for(lambda: not tab._results.searching)
            if any(s.name == "Aurora" for s in tab._results.streams):
                break
            tab.streams.discover_button.click()
        data_row = next(k for k, s in enumerate(tab._results.streams) if s.name == "Aurora")
        tab.streams.table.row_activated.emit(data_row)
        assert tab._view.recording.checked
        tab.recording.checkbox.click()  # Exercise starting recording mid-session.
        start = time.perf_counter()
        tab.streams.connect_button.click()
        report["connect_ms"] = (time.perf_counter() - start) * 1000
        wait_for(
            lambda: window.runner.latest is not None and window.runner.latest.source.kind == "lsl"
        )
        wait_for(lambda: tab._view is not None and tab._view.source.kind == "LSL stream")
        montage_row = next(
            k
            for k, c in enumerate(tab._view.montage.choices)
            if c.file is not None and c.file.path.name == "finger_tapping_2025.json"
        )
        tab.montage.combo.activated.emit(montage_row)
        wait_for(lambda: window.runner.latest.settings.montage is not None)
        measuring = True
        last = None
        process.stdin.write(b"\n")
        process.stdin.flush()
        wait_for(lambda: newest() >= 5, timeout=15)
        tab.recording.checkbox.click()
        wait_for(lambda: window.runner.latest.recording is not None)
        report["recording_start_seconds"] = newest()
        assert window.runner.latest.recording.samples == window.runner.latest.stream.n_samples
        wait_for(lambda: newest() >= 35, timeout=40)
        wait_for(
            lambda: (
                window.runner.latest.model is not None
                and len(window.runner.latest.model.predictions) > 0
            )
        )
        window.show_tab("Signals")
        window.header.stream_transport.pause_button.click()
        frozen = window.tabs.currentWidget()._snapshot
        assert frozen is window._frozen
        wait_for(lambda: newest() >= 38)
        assert window.tabs.currentWidget()._snapshot is frozen
        assert window.header.view.transport.frozen
        report["frozen_seconds"] = frozen.stream.newest_time
        report["live_while_frozen_seconds"] = newest()
        measuring = False
        window.grab().save(str(OUT / "signals_frozen.png"))
        window.show_tab("Session")
        assert window.tabs.currentWidget()._snapshot.stream.newest_time > frozen.stream.newest_time
        window.grab().save(str(OUT / "session_lsl.png"))
        window.header.stream_transport.grab().save(str(OUT / "transport_recording.png"))
        window.header.stream_transport.pause_button.click()
        measuring = True
        last = None
        wait_for(lambda: newest() >= 42)
        status = window.runner.latest.recording
        folder = Path(status.folder)
        tab = window.tabs.currentWidget()
        tab.recording.checkbox.click()
        wait_for(lambda: window.runner.latest.recording is None)
        report["recorded_seconds"] = status.seconds
        report["recorded_samples"] = status.samples
        report["longest_live_gap_ms"] = max(gaps) * 1000
        report["slow_calls"] = sorted(slow, key=lambda row: row[2], reverse=True)[:30]
        measuring = False
        window.grab().save(str(OUT / "session_stopped.png"))
        window.open_source(FileSpec(folder / "recording.snirf", speed=float("inf")))
        wait_for(
            lambda: (
                window.runner.latest is not None
                and window.runner.latest.stream.state is RunState.FINISHED
            )
        )
        found = window.runner.latest
        with next(folder.glob("model_*/predictions.csv")).open(
            newline="", encoding="utf-8"
        ) as file:
            rows = list(csv.DictReader(file))
        classes = found.model.bundle.classes.names
        expected = np.array([[float(r[f"P({c})"]) for c in classes] for r in rows])
        np.testing.assert_array_equal(found.model.predictions.probabilities, expected)
        np.testing.assert_array_equal(
            found.model.predictions.ends, np.array([float(r["end_seconds"]) for r in rows])
        )
        assert found.taps["raw"].times[0] == 0.0
        report["predictions_exact"] = len(rows)
        report["replayed_samples"] = found.stream.n_samples
        report["recording_folder"] = str(folder)
        window.show_tab("Classify")
        QTest.qWait(150)
        window.grab().save(str(OUT / "recording_replayed.png"))
        (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
    finally:
        (OUT / "profile.json").write_text(json.dumps(slow, indent=2), encoding="utf-8")
        timer.stop()
        window.close()
        process.terminate()
        process.wait(timeout=10)
        log.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
