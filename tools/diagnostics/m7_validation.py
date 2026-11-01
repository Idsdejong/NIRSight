"""M7 replay/UI development drive; artifacts stay under outputs/diagnostics/."""

from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fnirs_analyses.app.main import MainWindow, apply_theme
from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.app.views.signals.choice import SignalKind
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.session.commands import Pause, Seek, SetProtocol, SetSpeed
from fnirs_analyses.session.factory import FileSpec, open_session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import RunState


def main() -> int:
    """Repeat the M7 development drive and write fresh diagnostics."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    ROOT = Path(__file__).resolve().parents[2]
    OUT = ROOT / "outputs/diagnostics/m7-validation"
    OUT.mkdir(parents=True, exist_ok=True)
    DATA = ROOT / "data/NIRS-FingerTappingDataset_Published2025/S01"
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    settings = SessionSettings(
        load_protocol(ROOT / "protocols/finger_tapping_2025.json"), ProtocolBaseline()
    )
    source = FileSpec(DATA / "S01R1_TRIM.nirs", speed=2.0, start_seconds=130)
    window = MainWindow(
        open_session(source, settings),
        source,
        AppFolders(ROOT / "protocols", ROOT / "bundles", ROOT / "data"),
    )
    window.resize(1440, 960)
    window.show()
    window.show_tab("Signals")

    def wait_for(condition, timeout=15):
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() >= deadline:
                raise RuntimeError("Timed out driving app")
            QTest.qWait(5)

    def newest():
        return 0 if window.runner.latest is None else window.runner.latest.stream.newest_time or 0

    wait_for(lambda: newest() >= 130)
    QTest.qWait(600)
    assert window.runner.latest.stream.progress.speed == 2
    window.runner.submit(Pause())
    window.runner.submit(Seek(141))
    wait_for(lambda: newest() >= 140.8 and window.runner.latest.stream.state == RunState.PAUSED)
    window.runner.submit(SetSpeed(float("inf")))
    QTest.qWait(200)
    tab = window.tabs.currentWidget()
    window._pairs.set(
        select(PairSelection(), ("S2_D2", "S2_D4", "S1_D1", "S2_D1", "S13_D15", "S6_D4"))
    )
    QTest.qWait(100)
    window.grab().save(str(OUT / "signals.png"))
    panel = tab.plots.panels[0]
    point = panel.graph.getViewBox().mapViewToScene(
        __import__("PySide6.QtCore", fromlist=["QPointF"]).QPointF(118, 0)
    )
    pixel = panel.graph.mapFromScene(point)
    QCursor.setPos(panel.graph.viewport().mapToGlobal(pixel))
    QTest.mouseMove(panel.graph.viewport(), pixel)
    QTest.qWait(80)
    assert tab.plots.hover_box.isVisible()
    window.grab().save(str(OUT / "signals_hover.png"))
    tab.plots.hover_box.grab().save(str(OUT / "hover.png"))
    report = {
        "hover": repr(tab.plots.hover_box._view),
        "triggers": [[cell.text for cell in row.cells] for row in tab.triggers.view.table.rows],
        "stream": [repr(item) for item in tab.stream.definitions.view],
    }
    QTest.mouseMove(panel.graph.viewport(), QPoint(0, 0))
    for kind in (SignalKind.RAW, SignalKind.OD, SignalKind.HB):
        tab.sidebar.kinds[kind].click()
        assert tab.view.sidebar.kind == kind
    tab.sidebar.measures["hbt"].click()
    assert len(tab.plots.panels) == 3
    tab.sidebar.measures["hbt"].click()
    for index in range(5):
        tab.plots.window.button(index).click()
    tab.sidebar.pairs.all.click()
    assert len(window._pairs.selection.pairs) == 48
    tab.sidebar.pairs.none.click()
    assert not window._pairs.selection.pairs
    tab.sidebar.pairs.filter.setText("S2_")
    tab.sidebar.pairs.all.click()
    assert all(pair.startswith("S2_") for pair in window._pairs.selection.pairs)
    tab.sidebar.pairs.filter.clear()
    protocol = replace(
        settings.protocol,
        entries=tuple(
            replace(entry, name="renamed") if entry.value == 7 else entry
            for entry in settings.protocol.entries
        ),
    )
    window.runner.submit(SetProtocol(protocol))
    wait_for(lambda: window.runner.latest.settings.protocol == protocol)
    QTest.qWait(150)
    assert any("renamed" in mark.label for mark in tab.view.plots.panels[0].marks)
    window.runner.submit(SetProtocol(settings.protocol))
    window.show_tab("Quality")
    QTest.qWait(100)
    quality = window.tabs.currentWidget()
    assert [tile.number for tile in quality.view.counts] == ["47", "1", "0"]
    window.grab().save(str(OUT / "quality.png"))
    quality.table.row_activated.emit(0)
    assert "S3_D3" in window._pairs.selection.pairs
    quality.sidebar.change.click()
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Session"
    window.seek(60)
    wait_for(lambda: newest() >= 59.9 and window.runner.latest.stream.state == RunState.PAUSED)
    window.show_tab("Signals")
    QTest.qWait(150)
    assert tab.view.plots.panels[0].x_range[1] < 61
    report["seek_back_end"] = tab.view.plots.panels[0].x_range[1]
    window.close()

    # Measure a real runner at Max after initial widget/font setup, including every visible redraw.
    source = FileSpec(DATA / "S01R2_TRIM.nirs", speed=2.0, paused=True)
    window = MainWindow(
        open_session(source, settings),
        source,
        AppFolders(ROOT / "protocols", ROOT / "bundles", ROOT / "data"),
    )
    window.resize(1440, 960)
    window.show()
    window.show_tab("Signals")
    wait_for(lambda: window.runner.latest is not None)
    QTest.qWait(150)
    tab = window.tabs.currentWidget()
    tab.sidebar.pairs.all.click()
    tab.plots.window.button(4).click()
    QTest.qWait(100)
    gaps = []
    last = time.perf_counter()

    def pulse():
        nonlocal last
        current = time.perf_counter()
        gaps.append((current - last) * 1000)
        last = current

    timer = QTimer()
    timer.timeout.connect(pulse)
    timer.start(1)
    from fnirs_analyses.session.commands import Resume

    window.runner.submit(SetSpeed(float("inf")))
    window.runner.submit(Resume())
    wait_for(lambda: window.runner.latest.stream.state == RunState.FINISHED)
    QTest.qWait(200)
    timer.stop()
    report["performance"] = {
        "longest_gap_ms": max(gaps),
        "pulses": len(gaps),
        "samples": window.runner.latest.stream.n_samples,
        "pairs": len(window._pairs.selection.pairs),
        "window": tab.plots.view.panels[0].x_range,
    }
    window.grab().save(str(OUT / "all_whole_run.png"))
    window.close()
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
