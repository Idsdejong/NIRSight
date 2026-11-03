"""The import dialog: a file from outside ``data/bids`` becomes a recording of a dataset. It asks
for the dataset (or a new one), subject, run, age and, when nothing else has positions, an optode
file; the tab then imports and opens the recording."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.session.new_dataset_dialog import NewDatasetDialog
from fnirs_analyses.app.tabs.session.target_fields import TargetFields
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.import_form import (
    ImportFormView,
    TargetInputs,
    import_form_view,
)
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.session.dataset import SubjectFacts

NOTE = (
    "The file is copied (a .nirs file converted to SNIRF) into the dataset with its BIDS files; "
    "BIDS files next to it are ignored. An existing recording is never replaced."
)


class ImportDialog(QDialog):
    """Asks where ``file`` goes; ``inputs`` is the answer once accepted. ``facts`` reads a
    subject's facts and ``create`` makes a new dataset (name, task)."""

    def __init__(
        self,
        file: str,
        file_positions: bool,
        datasets: tuple[Path, ...],
        dataset: Path | None,
        *,
        facts: Callable[[Path, str], SubjectFacts],
        create: Callable[[str, str], Path],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import recording")
        self._file = file
        self._datasets = datasets
        self._create = create
        path = QLineEdit(file)
        path.setReadOnly(True)
        path.setFont(font(TOKENS.small_px, mono=True))
        path.setCursorPosition(len(file))
        self.datasets = ComboBox()
        self.datasets.currentIndexChanged.connect(self._choose_dataset)
        self.new_dataset = QPushButton("New dataset…")
        self.new_dataset.clicked.connect(self._new_dataset)
        row = QHBoxLayout()
        row.addWidget(self.datasets, 1)
        row.addWidget(self.new_dataset)
        self.fields = TargetFields(facts, file_positions=file_positions)
        self.fields.changed.connect(self._show)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button = self.buttons.addButton(
            "Import", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(label("File", tone="secondary", px=TOKENS.small_px))
        layout.addWidget(path)
        layout.addWidget(label("Dataset", tone="secondary", px=TOKENS.small_px))
        layout.addLayout(row)
        layout.addWidget(self.fields)
        layout.addWidget(label(NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        layout.addWidget(self.buttons)
        self.fields.set_dataset(dataset if dataset in datasets else next(iter(datasets), None))
        self._show()

    @property
    def inputs(self) -> TargetInputs:
        """Return the new recording as set."""
        return self.fields.inputs

    @property
    def view(self) -> ImportFormView:
        """Return the dialog's view."""
        fields = self.fields
        return import_form_view(self._file, self._datasets, fields.inputs.dataset, fields.view)

    def accept(self) -> None:
        if self.view.target.ready:
            super().accept()

    def _choose_dataset(self, index: int) -> None:
        if 0 <= index < len(self._datasets):
            self.fields.set_dataset(self._datasets[index])

    def _new_dataset(self) -> None:
        dialog = NewDatasetDialog(self._create, self)
        if dialog.exec() and dialog.dataset is not None:
            self._datasets = (*self._datasets, dialog.dataset.absolute())
            self.fields.set_dataset(self._datasets[-1])
            self._show()

    def _show(self) -> None:
        view = self.view
        with QSignalBlocker(self.datasets):
            if [self.datasets.itemText(i) for i in range(self.datasets.count())] != list(
                view.datasets
            ):
                self.datasets.clear()
                self.datasets.addItems(view.datasets)
            self.datasets.setCurrentIndex(view.dataset)
        self.import_button.setEnabled(view.target.ready)
