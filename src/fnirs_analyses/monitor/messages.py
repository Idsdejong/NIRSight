"""Messages that panels send to the app, which owns all state changes."""

from __future__ import annotations

from textual.message import Message


class PairToggled(Message):
    """A source–detector pair was selected or deselected."""

    def __init__(self, pair: str, selected: bool) -> None:
        super().__init__()
        self.pair = pair
        self.selected = selected


class MeasureToggled(Message):
    """A measure (wavelength or chromophore) was shown or hidden."""

    def __init__(self, measure: str, shown: bool) -> None:
        super().__init__()
        self.measure = measure
        self.shown = shown


class SignalChosen(Message):
    """A signal kind was chosen."""

    def __init__(self, signal: str) -> None:
        super().__init__()
        self.signal = signal
