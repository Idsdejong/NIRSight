"""The fields of a new recording, shared by the import dialog and the stream capture: subject, run,
age and optode file, with where positions come from, the recording's name and what is missing.

The widget keeps the ``TargetInputs`` and reads the dataset's facts for them again when the dataset
or the subject changes (``facts``, normally ``session.dataset.subject_facts``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QSpinBox,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.import_form import (
    TargetInputs,
    TargetView,
    subject_valid,
    target_view,
)
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.session.dataset import SubjectFacts

MAX_RUN = 99
MAX_AGE = 120
AGE_UNSET = 0  # the age field's lowest value, shown as "not set"
OPTODES_FILTER = "Optode positions (*optodes.tsv)"


class TargetFields(QWidget):
    """Subject, run, age and optode file of a new recording; ``changed`` follows every edit."""

    changed = Signal()

    def __init__(
        self,
        facts: Callable[[Path, str], SubjectFacts],
        *,
        file_positions: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._facts_of = facts
        self._file_positions = file_positions
        self._inputs = TargetInputs()
        self._facts: SubjectFacts | None = None
        self._error: str | None = None
        self.subject = QLineEdit()
        self.subject.setPlaceholderText("01")
        self.subject.textEdited.connect(self._subject_edited)
        self.run = QSpinBox()
        self.run.setRange(1, MAX_RUN)
        self.run.valueChanged.connect(lambda run: self._edit(run=run))
        self.age = QSpinBox()
        self.age.setRange(AGE_UNSET, MAX_AGE)
        self.age.setSpecialValueText("not set")
        self.age.setSuffix(" years")
        self.age.valueChanged.connect(lambda age: self._edit(age=None if age == AGE_UNSET else age))
        self._age_note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self._positions = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.optodes = QLineEdit()
        self.optodes.setReadOnly(True)
        self.optodes.setFont(font(TOKENS.small_px, mono=True))
        self.choose_optodes = QPushButton("Choose…")
        self.choose_optodes.clicked.connect(self._choose_optodes)
        self.clear_optodes = QPushButton("Clear")
        self.clear_optodes.clicked.connect(lambda: self._edit(optodes=""))
        self._optodes_row = QWidget()
        optodes = QHBoxLayout(self._optodes_row)
        optodes.setContentsMargins(0, 0, 0, 0)
        optodes.addWidget(self.optodes, 1)
        optodes.addWidget(self.choose_optodes)
        optodes.addWidget(self.clear_optodes)
        self._name = label(px=TOKENS.small_px, mono=True)
        self.problem = label(px=TOKENS.small_px, wrap=True)
        self.problem.setStyleSheet(f"color: {TOKENS.warning};")
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Subject", self.subject)
        form.addRow("Run", self.run)
        form.addRow("Age", self.age)
        form.addRow("", self._age_note)
        form.addRow("Positions", self._positions)
        form.addRow("", self._optodes_row)
        form.addRow("Recording", self._name)
        form.addRow(self.problem)
        self._show()

    @property
    def inputs(self) -> TargetInputs:
        """Return the fields as set, with the run shown."""
        return replace(self._inputs, run=self.view.run)

    @property
    def facts(self) -> SubjectFacts | None:
        """Return the dataset's facts for the subject, or None until they are known."""
        return self._facts

    @property
    def view(self) -> TargetView:
        """Return the fields' view."""
        return target_view(
            self._inputs, self._facts, file_positions=self._file_positions, error=self._error
        )

    def set_dataset(self, dataset: Path | None) -> None:
        """Make the recording in ``dataset``, at its next free run."""
        if dataset != self._inputs.dataset:
            self._inputs = replace(self._inputs, dataset=dataset, run=None)
            self.refresh()

    def refresh(self) -> None:
        """Read the dataset's facts again (after a recording was added) and show them."""
        inputs = self._inputs
        self._facts, self._error = None, None
        if inputs.dataset is not None and subject_valid(inputs.subject):
            try:
                self._facts = self._facts_of(inputs.dataset, inputs.subject)
            except (OSError, ValueError) as error:
                self._error = str(error)
        self._show()
        self.changed.emit()

    def _subject_edited(self, subject: str) -> None:
        self._inputs = replace(self._inputs, subject=subject.strip(), run=None)
        self.refresh()

    def _edit(self, **fields: object) -> None:
        self._inputs = replace(self._inputs, **fields)
        self._show()
        self.changed.emit()

    def _choose_optodes(self) -> None:
        start = "" if self._inputs.dataset is None else str(self._inputs.dataset)
        path = QFileDialog.getOpenFileName(self, "Optode positions", start, OPTODES_FILTER)[0]
        if path:
            self._edit(optodes=path)

    def _show(self) -> None:
        view = self.view
        with QSignalBlocker(self.run):
            self.run.setValue(view.run)
        self.age.setEnabled(view.age_enabled)
        with QSignalBlocker(self.age):
            age = self._facts.age if not view.age_enabled and self._facts else self._inputs.age
            self.age.setValue(AGE_UNSET if age is None else age)
        self._age_note.setText(view.age_note)
        self._positions.setText(view.positions)
        self._optodes_row.setVisible(view.asks_optodes)
        self.optodes.setText(self._inputs.optodes)
        self.optodes.setToolTip(self._inputs.optodes)
        self.clear_optodes.setEnabled(bool(self._inputs.optodes))
        self._name.setText(view.name or "–")
        self.problem.setText(view.problem)
        self.problem.setVisible(bool(view.problem))
