"""The app's cross-tab pair selection; it never goes to the session engine."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QObject, Signal

from fnirs_analyses.app.views.pairs import PairSelection, follow


class SharedPairs(QObject):
    """Own one selection and emit only when its visible value changes."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._selection: PairSelection | None = None

    @property
    def selection(self) -> PairSelection:
        """Return the current selection, empty before initialization."""
        return self._selection or PairSelection()

    def set(self, selection: PairSelection) -> None:
        """Remember a user selection and emit only on a change."""
        previous = self.selection
        self._selection = selection
        if selection != previous:
            self.changed.emit()

    def follow(self, available: Sequence[str]) -> None:
        """Follow the available source pairs, choosing defaults on the first real source."""
        if available or self._selection is not None:
            self.set(follow(self._selection, available))
