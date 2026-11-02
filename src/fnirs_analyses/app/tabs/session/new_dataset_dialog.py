"""The New dataset… dialog: a name and the task label for new recordings."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.labels import label

NOTE = "The dataset goes into data/bids/<name>. The task names new recordings (letters and digits)."


class NewDatasetDialog(QDialog):
    """Asks for a name and a task and calls ``create`` with them on OK; an error keeps the dialog
    open and shows why. ``dataset`` is the new dataset after it is accepted."""

    def __init__(self, create: Callable[[str, str], Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New dataset")
        self._create = create
        self.dataset: Path | None = None
        self.name = QLineEdit()
        self.task = QLineEdit()
        self.task.setPlaceholderText("motor")
        layout = QFormLayout(self)
        layout.addRow("Name", self.name)
        layout.addRow("Task", self.task)
        layout.addRow(label(NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        self.error = label(px=TOKENS.small_px, wrap=True)
        self.error.setStyleSheet(f"color: {TOKENS.bad};")
        self.error.hide()
        layout.addRow(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self) -> None:
        try:
            self.dataset = self._create(self.name.text().strip(), self.task.text().strip())
        except (OSError, ValueError) as error:
            self.error.setText(str(error))
            self.error.show()
            return
        super().accept()
