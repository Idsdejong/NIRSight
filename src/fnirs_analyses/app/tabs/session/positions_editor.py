"""The Edit on map dialog ("Positions of sub-01"): choose a channel on the map or in the table,
type its distance, preview it on the moved optode's other channels and apply it with Enter;
Scale all sizes every patch. ``montage`` is the draft once accepted (Save)."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.positions_editor import (
    EditorState,
    EditorView,
    applied,
    chosen,
    editor_view,
    reset,
    scaled_to,
    start,
)
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.montage_map import MontageMap
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.app.widgets.table import Table
from fnirs_analyses.core.montage import End, Montage

ENDS = (End.SOURCE, End.DETECTOR)
MIN_MM = 1.0
MAX_MM = 200.0
DEFAULT_SCALE_MM = 30.0


class PositionsEditor(QDialog):
    """Edit ``montage``'s channel distances for ``pairs``; ``montage`` holds the draft."""

    def __init__(
        self,
        montage: Montage,
        pairs: tuple[str, ...],
        subject: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._state = start(montage, pairs)
        self._subject = subject
        self._view: EditorView | None = None
        self.resize(1100, 640)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(label(editor_view(self._state, subject).note, tone="muted", wrap=True))
        row = QHBoxLayout()
        self.map = MontageMap()
        self.map.setFixedHeight(420)
        self.table = Table(selectable=True, max_rows=13)
        row.addWidget(self.map, 3)
        row.addWidget(self.table, 2)
        layout.addLayout(row)
        edit = QHBoxLayout()
        self.channel = label(px=TOKENS.small_px, mono=True)
        self.distance = _mm_field()
        self.end = Segmented(("Move source", "Move detector"))
        self.apply_button = QPushButton("Apply")
        edit.addWidget(self.channel)
        edit.addWidget(self.distance)
        edit.addWidget(label("mm", tone="secondary", px=TOKENS.small_px))
        edit.addWidget(self.end)
        edit.addWidget(self.apply_button)
        edit.addStretch(1)
        self.scale = _mm_field()
        self.scale.setValue(DEFAULT_SCALE_MM)
        self.scale_button = QPushButton("Scale all")
        edit.addWidget(label("Median", tone="secondary", px=TOKENS.small_px))
        edit.addWidget(self.scale)
        edit.addWidget(label("mm", tone="secondary", px=TOKENS.small_px))
        edit.addWidget(self.scale_button)
        layout.addLayout(edit)
        self.preview = label(px=TOKENS.small_px, wrap=True)
        self.warnings = label(px=TOKENS.small_px, wrap=True)
        self.warnings.setStyleSheet(f"color: {TOKENS.warning};")
        layout.addWidget(self.preview)
        layout.addWidget(self.warnings)
        buttons = QHBoxLayout()
        self.reset_button = QPushButton("Reset")
        self.cancel_button = QPushButton("Cancel")
        self.save_button = QPushButton("Save")
        self.save_button.setProperty("primary", True)
        for button in (self.apply_button, self.scale_button, self.reset_button, self.save_button):
            button.setAutoDefault(False)  # Enter applies a distance; it never saves
        buttons.addWidget(self.reset_button)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self.map.channel_clicked.connect(self._choose)
        self.table.row_activated.connect(lambda row: self._choose(self._state.pairs[row]))
        self.distance.setKeyboardTracking(True)  # each keystroke previews
        self.distance.valueChanged.connect(self._type)
        self.distance.lineEdit().returnPressed.connect(self._apply)
        self.apply_button.clicked.connect(self._apply)
        self.end.selected.connect(lambda index: self._set(replace(self._state, end=ENDS[index])))
        self.scale_button.clicked.connect(
            lambda: self._set(scaled_to(self._state, self.scale.value()))
        )
        self.reset_button.clicked.connect(lambda: self._set(reset(self._state)))
        self.cancel_button.clicked.connect(self.reject)
        self.save_button.clicked.connect(self.accept)
        self._show()

    @property
    def montage(self) -> Montage:
        """Return the draft."""
        return self._state.draft

    @property
    def state(self) -> EditorState:
        """Return the editor's state, for tests."""
        return self._state

    @property
    def view(self) -> EditorView | None:
        """Return the view shown."""
        return self._view

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self._apply()  # a dialog's Enter would otherwise accept it: Save
            return
        super().keyPressEvent(event)

    def _choose(self, pair: str) -> None:
        self._set(chosen(self._state, pair))

    def _type(self, value: float) -> None:
        if self._state.pair:
            self._set(replace(self._state, typed=value))

    def _apply(self) -> None:
        self._set(applied(self._state))

    def _set(self, state: EditorState) -> None:
        self._state = state
        self._show()

    def _show(self) -> None:
        view = editor_view(self._state, self._subject)
        self._view = view
        self.setWindowTitle(view.title)
        self.map.update_view(view.map)
        self.table.update_view(view.table)
        self.channel.setText(view.pair or "No channel chosen")
        for widget in (self.distance, self.end, self.apply_button):
            widget.setEnabled(bool(view.pair))
        with QSignalBlocker(self.distance):
            typed = self._state.typed
            self.distance.setValue(typed if typed is not None else view.distance or MIN_MM)
        self.end.set_selected(ENDS.index(view.end))
        self.preview.setText(view.preview)
        self.preview.setVisible(bool(view.preview))
        self.warnings.setText(view.warnings)
        self.warnings.setVisible(bool(view.warnings))
        self.reset_button.setEnabled(view.changed)
        self.save_button.setEnabled(view.changed)


def _mm_field() -> QDoubleSpinBox:
    field = QDoubleSpinBox()
    field.setRange(MIN_MM, MAX_MM)
    field.setDecimals(1)
    field.setSingleStep(0.5)
    field.setKeyboardTracking(False)
    field.setFixedWidth(80)
    return field
