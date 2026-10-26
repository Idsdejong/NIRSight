"""Sidebar to choose the signal kind, measures (wavelengths) and pairs to plot."""

from __future__ import annotations

from collections.abc import Sequence

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Checkbox, Input, Label, RadioButton, RadioSet, SelectionList

from fnirs_analyses.monitor.messages import MeasureToggled, PairToggled, SignalChosen
from fnirs_analyses.monitor.state import PALETTE, MonitorView
from fnirs_analyses.realtime.channels import measure_label, measures, pairs


def _pair_prompt(pair: str, slot: int | None) -> Text:
    """The pair's name after a swatch of its plot color, or a blank if it is not drawn."""
    if slot is None or slot >= len(PALETTE):
        return Text(f"  {pair}")
    return Text.assemble(("■ ", "#{:02x}{:02x}{:02x}".format(*PALETTE[slot])), pair)


class ChannelPicker(Vertical):
    """Signal kind (radio), measure toggles and a filterable pair list.

    The pair list doubles as the plot legend: each drawn pair shows its color.
    """

    def __init__(self, signal_kinds: Sequence[str], **kwargs) -> None:
        super().__init__(**kwargs)
        self._signal_kinds = list(signal_kinds)
        self._pairs: list[str] = []
        self._colors: dict[str, int] = {}
        self._measures_signal: str | None = None

    def compose(self) -> ComposeResult:
        yield Label("Signal", classes="heading")
        with RadioSet(id="signal"):
            for index, kind in enumerate(self._signal_kinds):
                yield RadioButton(kind, value=index == 0, name=kind)
        yield Label("Measure", classes="heading")
        yield Horizontal(id="measures")
        yield Label("Pairs", classes="heading")
        yield Input(placeholder="filter, e.g. S1_", id="pair-filter")
        yield SelectionList[str](id="pairs")

    def update_view(self, view: MonitorView) -> None:
        if not self._pairs:
            self._pairs = pairs(view.raw_channels)
            self._fill_pairs()
        if view.state.signal != self._measures_signal:
            self._measures_signal = view.state.signal
            self._show_measures(view)
            for button in self.query(RadioButton):
                if button.name == view.state.signal and not button.value:
                    button.value = True
        if view.state.pair_colors != self._colors:
            self._colors = dict(view.state.pair_colors)
            pair_list = self.query_one("#pairs", SelectionList)
            for index in range(pair_list.option_count):
                pair = pair_list.get_option_at_index(index).value
                pair_list.replace_option_prompt_at_index(
                    index, _pair_prompt(pair, self._colors.get(pair))
                )
                if pair in self._colors:
                    pair_list.select(pair)
                else:
                    pair_list.deselect(pair)

    def _show_measures(self, view: MonitorView) -> None:
        box = self.query_one("#measures", Horizontal)
        box.remove_children()
        hidden = view.state.hidden_measures
        box.mount_all(
            Checkbox(measure_label(measure), measure not in hidden, name=measure)
            for measure in measures(view.channels)
        )

    def _fill_pairs(self) -> None:
        text = self.query_one("#pair-filter", Input).value.strip().casefold()
        pair_list = self.query_one("#pairs", SelectionList)
        pair_list.clear_options()
        pair_list.add_options(
            (_pair_prompt(pair, self._colors.get(pair)), pair, pair in self._colors)
            for pair in self._pairs
            if text in pair.casefold()
        )

    @on(RadioSet.Changed, "#signal")
    def _signal_changed(self, event: RadioSet.Changed) -> None:
        event.stop()
        self.post_message(SignalChosen(str(event.pressed.name)))

    @on(Checkbox.Changed)
    def _measure_changed(self, event: Checkbox.Changed) -> None:
        event.stop()
        self.post_message(MeasureToggled(str(event.checkbox.name), event.value))

    @on(Input.Changed, "#pair-filter")
    def _filter_changed(self) -> None:
        self._fill_pairs()

    @on(Input.Submitted, "#pair-filter")
    def _filter_submitted(self) -> None:
        self.query_one("#pairs", SelectionList).focus()

    @on(SelectionList.SelectionToggled, "#pairs")
    def _pair_toggled(self, event: SelectionList.SelectionToggled) -> None:
        event.stop()
        pair = event.selection.value
        self.post_message(PairToggled(pair, pair in event.selection_list.selected))
