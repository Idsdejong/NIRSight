"""The Response sidebar's conditions table and GLM settings.

``ConditionsSection`` shows a ``ConditionsView`` and emits what was clicked; the tab turns it
into a choice or a ``SetResponse``. ``GlmSection`` shows the GLM's settings and emits new ones.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.response.conditions import WEIGHT_TEXT, ConditionsView
from fnirs_analyses.app.widgets.labels import label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton
from fnirs_analyses.session.snapshot import ResponseSettings

CONDITIONS_NOTE = (
    "Show: the condition's event average. Weight: its part in the contrast page tested on the "
    "map; a click cycles +, − and off. Rest is the GLM's baseline. Conjunction shows the "
    "smallest t over the pages."
)
GLM_NOTE = (
    "A constant is always fitted. The high-pass set has ⌊cutoff · run length⌋ sine and cosine "
    "pairs. Changing these refits; the weights only re-test the latest fit."
)
WEIGHT_WIDTH_PX = 44


class ConditionsSection(QWidget):
    """The conditions, the page row and conjunction; the signals carry what was clicked."""

    shown_toggled = Signal(str, bool)
    weight_clicked = Signal(str)
    page_moved = Signal(int)
    page_added = Signal()
    page_removed = Signal()
    conjunction_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(section_label("Conditions"))
        self._header = QHBoxLayout()
        self._header.addWidget(label("Show", tone="secondary", px=TOKENS.small_px), 1)
        self._header.addWidget(label("Weight", tone="secondary", px=TOKENS.small_px))
        layout.addLayout(self._header)
        self._grid = QGridLayout()
        self._grid.setVerticalSpacing(2)
        layout.addLayout(self._grid)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        layout.addWidget(self._note)
        pages = QHBoxLayout()
        self.previous = QToolButton()
        self.previous.setText("‹")
        self.next = QToolButton()
        self.next.setText("›")
        self.page = label(tone="secondary", px=TOKENS.small_px)
        pages.addWidget(self.previous)
        pages.addWidget(self.page, 1)
        pages.addWidget(self.next)
        layout.addLayout(pages)
        buttons = QHBoxLayout()
        self.add = QPushButton("Add page")
        self.add.setProperty("compact", True)
        self.remove = QPushButton("Remove")
        self.remove.setProperty("compact", True)
        buttons.addWidget(self.add)
        buttons.addWidget(self.remove)
        layout.addLayout(buttons)
        self.conjunction = QCheckBox("Conjunction")
        layout.addWidget(self.conjunction)
        layout.addWidget(label(CONDITIONS_NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        self.shown: dict[str, QCheckBox] = {}
        self.weights: dict[str, QToolButton] = {}
        self._rows: tuple[str, ...] = ()
        self._view: ConditionsView | None = None
        self.previous.clicked.connect(lambda: self.page_moved.emit(-1))
        self.next.clicked.connect(lambda: self.page_moved.emit(1))
        self.add.clicked.connect(self.page_added.emit)
        self.remove.clicked.connect(self.page_removed.emit)
        self.conjunction.clicked.connect(self.conjunction_toggled.emit)

    def update_view(self, view: ConditionsView) -> None:
        """Show ``view``, rebuilding the rows when the conditions change."""
        if view == self._view:
            return
        self._view = view
        values = tuple(row.value for row in view.rows)
        if values != self._rows:
            self._rebuild(view)
        for row in view.rows:
            check = self.shown[row.value]
            with QSignalBlocker(check):
                check.setChecked(row.shown)
            check.setText(row.label)
            if row.weight is not None:
                self.weights[row.value].setText(WEIGHT_TEXT[row.weight])
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))
        self.page.setText(view.page_text)
        self.previous.setEnabled(view.page > 0)
        self.next.setEnabled(view.page < view.n_pages - 1)
        self.remove.setEnabled(view.n_pages > 1)
        self.conjunction.setEnabled(view.n_pages > 1)
        with QSignalBlocker(self.conjunction):
            self.conjunction.setChecked(view.conjunction)

    def _rebuild(self, view: ConditionsView) -> None:
        while self._grid.count():
            widget = self._grid.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self.shown, self.weights = {}, {}
        for index, row in enumerate(view.rows):
            check = QCheckBox(row.label)
            check.clicked.connect(lambda checked, v=row.value: self.shown_toggled.emit(v, checked))
            self._grid.addWidget(check, index, 0)
            self.shown[row.value] = check
            if row.weight is None:
                rest = label("rest", tone="muted", px=TOKENS.small_px)
                self._grid.addWidget(rest, index, 1)
            else:
                button = QToolButton()
                button.setFixedWidth(WEIGHT_WIDTH_PX)
                button.setProperty("cell", True)
                button.clicked.connect(lambda _=False, v=row.value: self.weight_clicked.emit(v))
                self._grid.addWidget(button, index, 1)
                self.weights[row.value] = button
        self._grid.setColumnStretch(0, 1)
        self._rows = tuple(row.value for row in view.rows)


class GlmSection(QWidget):
    """The GLM's confounds, serial correlation and refit interval; ``settings_changed`` carries
    the new ``ResponseSettings``."""

    settings_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = ResponseSettings()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(section_label("GLM"))
        self.linear = QCheckBox("Linear trend")
        self.high_pass = QCheckBox("High-pass")
        self.serial = QCheckBox("Serial correlation (AR)")
        layout.addWidget(self.linear)
        layout.addWidget(self.high_pass)
        fields = QGridLayout()
        self.cutoff = _field(0.001, 1.0, 3, 0.001)
        self.run_length = _field(10.0, 7200.0, 0, 60.0)
        self.refit = _field(1.0, 300.0, 0, 1.0)
        for row, (text, field) in enumerate(
            (
                ("Cutoff (Hz)", self.cutoff),
                ("Run length (s)", self.run_length),
                ("Refit every (s)", self.refit),
            )
        ):
            fields.addWidget(label(text, tone="secondary", px=TOKENS.small_px), row, 0)
            fields.addWidget(field, row, 1)
        layout.addLayout(fields)
        layout.addWidget(self.serial)
        layout.addWidget(label(GLM_NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        for check, name in (
            (self.linear, "linear"),
            (self.high_pass, "high_pass"),
            (self.serial, "serial_correlation"),
        ):
            check.clicked.connect(lambda checked, n=name: self._emit(**{n: checked}))
        for field, name in (
            (self.cutoff, "high_pass_cutoff_hz"),
            (self.run_length, "expected_run_seconds"),
            (self.refit, "refit_seconds"),
        ):
            field.editingFinished.connect(lambda f=field, n=name: self._emit(**{n: f.value()}))

    def update_view(self, settings: ResponseSettings) -> None:
        """Show ``settings`` without emitting."""
        self._settings = settings
        for check, value in (
            (self.linear, settings.linear),
            (self.high_pass, settings.high_pass),
            (self.serial, settings.serial_correlation),
        ):
            with QSignalBlocker(check):
                check.setChecked(value)
        for field, value in (
            (self.cutoff, settings.high_pass_cutoff_hz),
            (self.run_length, settings.expected_run_seconds),
            (self.refit, settings.refit_seconds),
        ):
            with QSignalBlocker(field):
                field.setValue(value)
        self.cutoff.setEnabled(settings.high_pass)
        self.run_length.setEnabled(settings.high_pass or settings.linear)

    def _emit(self, **changes: object) -> None:
        settings = replace(self._settings, **changes)
        if settings != self._settings:
            self.update_view(settings)
            self.settings_changed.emit(settings)


def _field(low: float, high: float, decimals: int, step: float) -> QDoubleSpinBox:
    field = QDoubleSpinBox()
    field.setRange(low, high)
    field.setDecimals(decimals)
    field.setSingleStep(step)
    field.setKeyboardTracking(False)
    field.setFixedWidth(80)
    return field
