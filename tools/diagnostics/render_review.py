"""Render local, offscreen theme review artifacts at the requested Qt scale."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QLineEdit,
    QWidget,
)

from fnirs_analyses.app.main import MainWindow, apply_theme
from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs.base import AppFolders
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.session.factory import FileSpec, open_session
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.settings import SessionSettings

ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
BUNDLE = ROOT / "bundles/s01r1_lda_rest_vs_tapping"


def render_review(
    output: Path | None = None,
    after_tabs: Callable[[QApplication, MainWindow, SessionRunner, Path], None] | None = None,
) -> int:
    """Render tabs and control states, optionally measuring the same open review window."""
    SCALE = os.environ.get("QT_SCALE_FACTOR", "1")
    OUT = output or ROOT / "outputs/diagnostics/theme-review" / f"scale-{SCALE}"
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    source = FileSpec(
        ROOT / "data/NIRS-FingerTappingDataset_Published2025/S01/S01R2_TRIM.nirs",
        start_seconds=215,
        paused=True,
    )
    settings = SessionSettings(
        load_protocol(ROOT / "protocols/finger_tapping_2025.json"), ProtocolBaseline()
    )
    runner = open_session(source, settings, bundle=BUNDLE)
    folders = AppFolders(
        ROOT / "protocols", ROOT / "bundles", ROOT / "data", ROOT / "montages", ROOT / "recordings"
    )
    window = MainWindow(runner, source, folders, interval_ms=10)
    window.resize(1440, 960)
    window.show()
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        app.processEvents()
        latest = runner.latest
        if (
            latest is not None
            and latest.stream.newest_time is not None
            and latest.stream.newest_time >= 214
        ):
            break
        time.sleep(0.01)
    else:
        window.close()
        raise RuntimeError("Replay did not reach the requested review position")
    window._timer.stop()
    window._tick()
    shots = []
    for name in TABS:
        window.show_tab(name)
        app.processEvents()
        if app.focusWidget() is not None:
            app.focusWidget().clearFocus()
        app.processEvents()
        image = window.grab().toImage()
        assert image.save(str(OUT / f"{name.lower()}.png"))
        shots.append(image)

    sheet = QImage(1440, 1000, QImage.Format.Format_RGB32)
    sheet.fill(TOKENS.bg_page)
    painter = QPainter(sheet)
    for index, (name, image) in enumerate(zip(TABS, shots, strict=True)):
        x, y = (index % 3) * 480, (index // 3) * 500
        painter.setPen(TOKENS.text)
        painter.drawText(x + 12, y + 24, name)
        preview = image.scaled(
            480, 320, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        preview.setDevicePixelRatio(1)
        painter.drawImage(x, y + 36, preview)
    painter.end()
    sheet.save(str(OUT / "all-tabs.png"))

    if after_tabs is not None:
        after_tabs(app, window, runner, OUT)

    gallery = QWidget()
    layout = QGridLayout(gallery)
    layout.addWidget(QLabel("Control states: outlined actions stay dark"), 0, 0, 1, 2)
    pause = QToolButton()
    pause.setText("Pause")
    pause.setProperty("emphasis", True)
    pause.setFixedSize(120, 36)
    ordinary = QPushButton("Restart")
    primary = QPushButton("Primary action")
    primary.setProperty("primary", True)
    segments = Segmented(("1x", "2x", "Max"))
    segments.set_selected(1)
    line = QLineEdit("Filter pairs")
    for row, (text, widget) in enumerate(
        [
            ("Transport", pause),
            ("Ordinary action", ordinary),
            ("Primary", primary),
            ("Selected segment", segments),
            ("Input", line),
        ],
        1,
    ):
        layout.addWidget(QLabel(text), row, 0)
        layout.addWidget(widget, row, 1)
    gallery.resize(520, 320)
    gallery.show()
    app.processEvents()
    if app.focusWidget() is not None:
        app.focusWidget().clearFocus()
    for state in ("normal", "hover", "pressed", "focus", "disabled"):
        if state == "hover":
            QTest.mouseMove(pause, pause.rect().center())
        elif state == "pressed":
            QTest.mousePress(pause, Qt.MouseButton.LeftButton, pos=pause.rect().center())
        elif state == "focus":
            QTest.mouseRelease(pause, Qt.MouseButton.LeftButton, pos=pause.rect().center())
            line.setFocus(Qt.FocusReason.TabFocusReason)
        elif state == "disabled":
            gallery.setEnabled(False)
        app.processEvents()
        assert gallery.grab().save(str(OUT / f"controls-{state}.png"))
    gallery.close()
    window.close()
    app.processEvents()
    print(f"Rendered six tabs and five control states at {SCALE}x to {OUT}")

    return 0


def main() -> int:
    """Render the review with the configured Qt scale and output folder."""
    return render_review()


if __name__ == "__main__":
    raise SystemExit(main())
