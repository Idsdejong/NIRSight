"""The Experiment tab's setup controls: dataset, design, draw, where cues show, the trigger
stream and the recording's state. The tab reads the controls and wires their signals."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QLineEdit, QSpinBox

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.experiment import SetupView
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton
from fnirs_analyses.app.widgets.status import StatusList

MAX_SEED = 2**31 - 1
MAX_RUN = 99
TEST_VALUE = 255


class ExperimentSidebar(QFrame):
    """The setup controls; ``update_view`` shows a ``SetupView``."""

    def __init__(self) -> None:
        super().__init__()
        column = sidebar_layout(self)
        small = TOKENS.small_px

        column.addWidget(section_label("Dataset"))
        self.dataset = ComboBox()
        column.addWidget(self.dataset)

        column.addWidget(section_label("Design"))
        self.design = ComboBox()
        column.addWidget(self.design)
        self.summary = label(tone="muted", px=small, mono=True, wrap=True)
        column.addWidget(self.summary)
        self.reload = PushButton("Reload designs")
        self.reload.setToolTip("Read the dataset's stimulus.json again")
        column.addWidget(self.reload)

        column.addWidget(section_label("Draw"))
        grid = QGridLayout()
        self.seed = _spin(0, MAX_SEED, 1)
        self.run = _spin(1, MAX_RUN, 1)
        self.runs = _spin(1, MAX_RUN, 3)
        for row, (text, field) in enumerate(
            (("Seed", self.seed), ("Run", self.run), ("Runs in session", self.runs))
        ):
            grid.addWidget(label(text, tone="secondary", px=small), row, 0)
            grid.addWidget(field, row, 1)
        grid.setColumnStretch(1, 1)
        column.addLayout(grid)
        self.balanced = PushButton("Next balanced seed")
        self.balanced.setToolTip(
            "The next seed whose runs in the session have every ordered pair of conditions"
        )
        column.addWidget(self.balanced)
        self.balance = label(tone="muted", wrap=True, px=small)
        column.addWidget(self.balance)

        column.addWidget(section_label("Show cues on"))
        self.screen = ComboBox()
        column.addWidget(self.screen)

        column.addWidget(section_label("Trigger stream"))
        self.stream_name = QLineEdit()
        self.stream_name.setToolTip("Must equal the recorder's Trigger In name exactly")
        column.addWidget(self.stream_name)
        self.open = PushButton("Open")
        column.addWidget(self.open)
        self.stream = StatusList()
        column.addWidget(self.stream)
        test = QGridLayout()
        self.test_value = _spin(1, 255, TEST_VALUE)
        test.addWidget(label("Test value", tone="secondary", px=small), 0, 0)
        test.addWidget(self.test_value, 0, 1)
        test.setColumnStretch(1, 1)
        column.addLayout(test)
        self.test = PushButton("Send test trigger")
        column.addWidget(self.test)
        self.test_note = label(tone="muted", wrap=True, px=small)
        column.addWidget(self.test_note)

        column.addWidget(section_label("Recording"))
        self.recording = StatusList()
        column.addWidget(self.recording)
        column.addWidget(
            label(
                "Subject and run are set on the Session tab, where Connect starts the capture.",
                tone="muted",
                wrap=True,
                px=small,
            )
        )
        column.addStretch(1)
        self._view: SetupView | None = None

    def set_datasets(self, names: Sequence[str], chosen: str | None) -> None:
        """List ``names`` and select ``chosen`` (none for None), without emitting a change."""
        _set_items(self.dataset, names, chosen)

    def set_screens(self, names: Sequence[str], chosen: int) -> None:
        """List where cues can show (this tab first) and select index ``chosen``."""
        items = list(names)
        _set_items(self.screen, items, items[min(chosen, len(items) - 1)])

    def set_stream(self, opened: bool) -> None:
        """Lock the stream name while the outlet is open, and label the button Open or Close."""
        self.stream_name.setEnabled(not opened)
        self.open.setText("Close" if opened else "Open")

    def update_view(self, view: SetupView) -> None:
        """Show the designs, the draw's summary and balance, and the state lines."""
        if view == self._view:
            return
        self._view = view
        _set_items(self.design, view.designs, view.design)
        self.design.setEnabled(bool(view.designs))
        self.summary.setText(view.summary)
        self.balance.setText(view.balance)
        self.balanced.setEnabled(view.balance_enabled)
        self.stream.update_view((view.stream,))
        self.test.setEnabled(view.test_enabled)
        self.test_note.setText(view.test_note)
        self.recording.update_view(view.recording)


def _spin(low: int, high: int, value: int) -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(low, high)
    spin.setValue(value)
    return spin


def _set_items(combo: QComboBox, items: Sequence[str], chosen: str | None) -> None:
    combo.blockSignals(True)
    try:
        if [combo.itemText(index) for index in range(combo.count())] != list(items):
            combo.clear()
            combo.addItems(list(items))
        combo.setCurrentIndex(-1 if chosen is None else combo.findText(chosen))
    finally:
        combo.blockSignals(False)
