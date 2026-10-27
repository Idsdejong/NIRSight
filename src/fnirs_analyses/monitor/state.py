"""What the monitor shows: the user's selection and the per-refresh view.

No Textual imports, so the selection logic is unit-testable.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import count

import numpy as np

from fnirs_analyses.realtime.channels import ChannelInfo
from fnirs_analyses.realtime.triggers import Trigger

WINDOW_CHOICES_SECONDS = (10, 30, 60, 120, 300)
# Color of each pair color slot: categorical slots 1-8 of the dataviz reference
# palette, dark-surface steps. Pairs in later slots are selected but not drawn.
PALETTE = (
    (57, 135, 229),
    (217, 89, 38),
    (25, 158, 112),
    (201, 133, 0),
    (213, 81, 129),
    (0, 131, 0),
    (144, 133, 233),
    (230, 103, 103),
)


@dataclass
class MonitorState:
    """The user's choices. Only the app changes it, in response to input."""

    signal: str
    window_seconds: float
    pair_colors: dict[str, int] = field(default_factory=dict)
    """Selected pairs and their color slot."""
    hidden_measures: set[str] = field(default_factory=set)
    paused_at: float | None = None
    """Time (seconds since the first sample) the display is frozen at, if paused."""

    @property
    def paused(self) -> bool:
        return self.paused_at is not None

    def select_pair(self, pair: str) -> None:
        """Select ``pair`` with the lowest color slot no other selected pair uses.

        A pair keeps its color while it stays selected, so colors do not jump
        when other pairs are added or removed.
        """
        if pair not in self.pair_colors:
            used = set(self.pair_colors.values())
            self.pair_colors[pair] = next(slot for slot in count() if slot not in used)

    def deselect_pair(self, pair: str) -> None:
        self.pair_colors.pop(pair, None)


def visible_channels(channels: Sequence[ChannelInfo], state: MonitorState) -> list[ChannelInfo]:
    """Return the channels of selected pairs whose measure is not hidden."""
    return [
        channel
        for channel in channels
        if channel.pair in state.pair_colors and channel.measure not in state.hidden_measures
    ]


def step_window(current: float, step: int, maximum: float) -> float:
    """Return the window length ``step`` choices longer (or shorter) than ``current``."""
    choices = [choice for choice in WINDOW_CHOICES_SECONDS if choice <= maximum] or [maximum]
    index = min(range(len(choices)), key=lambda i: abs(choices[i] - current))
    return choices[max(0, min(len(choices) - 1, index + step))]


def trigger_text(value: int, labels: Mapping[int, str]) -> str:
    """Return a trigger's value, followed by its label if it has one."""
    label = labels.get(value)
    return f"{value} {label}" if label else str(value)


@dataclass(frozen=True)
class MonitorView:
    """Everything the panels need for one refresh. Panels read it, never change it.

    Times are seconds since the first received sample and cover the current window.
    """

    stream_name: str
    stream_type: str
    sfreq: float
    status: str
    samples: int
    gaps: int
    state: MonitorState
    channels: list[ChannelInfo]
    unit: str
    visible: list[ChannelInfo]
    times: np.ndarray
    values: np.ndarray
    raw_channels: list[ChannelInfo]
    raw_times: np.ndarray
    raw_values: np.ndarray
    marker_stream: str | None = None
    triggers: list[Trigger] = field(default_factory=list)
    """Triggers inside the current window."""
    trigger_history: Sequence[Trigger] = ()
    """Every trigger received, oldest first."""
    trigger_labels: Mapping[int, str] = field(default_factory=dict)
    baseline_note: str | None = None
    """Why derived signals use the fallback baseline, if they do."""
