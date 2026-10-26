"""Live signal processing: the extension point for derived signals.

A *signal kind* is a chain of processors that every incoming raw chunk runs
through. To add one (for example HbO/HbR via the modified Beer-Lambert law, or a
band-pass filter), write a class with the three :class:`Processor` methods and
register a factory for its chain in :data:`SIGNAL_KINDS`. The monitor lists the
new kind automatically, and the measures of its output channels (such as
``hbo``/``hbr``) appear as toggles without any UI change.

Processors must be causal: they see each chunk once, in order, and keep whatever
state they need (a baseline, filter state) between chunks.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from fnirs_analyses.realtime.channels import ChannelInfo
from fnirs_analyses.realtime.window import SampleWindow


class Processor(Protocol):
    def output_channels(self, inputs: Sequence[ChannelInfo]) -> list[ChannelInfo]:
        """Describe the channels that :meth:`process` returns."""
        ...

    def output_unit(self, input_unit: str) -> str:
        """Name the unit of :meth:`process`'s output (the plot's y axis)."""
        ...

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Turn one chunk ``(n, n_inputs)`` into output values ``(n, n_outputs)``."""
        ...


OD_BASELINE_SECONDS = 20.0
"""Optical-density baseline length; the finger-tapping dataset paper uses the first 20 s."""


class OpticalDensity:
    """Optical density ``-ln(I / I0)``, with ``I0`` the mean of the first samples.

    The output is NaN for the first ``baseline_seconds``. The baseline is then
    fixed, so values stay comparable over the whole session.
    """

    def __init__(self, baseline_seconds: float = OD_BASELINE_SECONDS) -> None:
        self.baseline_seconds = baseline_seconds
        self._start: float | None = None
        self._collected: list[np.ndarray] = []
        self._baseline: np.ndarray | None = None

    def output_channels(self, inputs: Sequence[ChannelInfo]) -> list[ChannelInfo]:
        return list(inputs)

    def output_unit(self, input_unit: str) -> str:
        return f"absorption vs first {self.baseline_seconds:g} s"

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        if not len(times):
            return np.empty(values.shape)
        if self._start is None:
            self._start = float(times[0])
        in_baseline = times < self._start + self.baseline_seconds
        if self._baseline is None:
            self._collected.append(values[in_baseline])
            if in_baseline.all():
                return np.full(values.shape, np.nan)
            self._baseline = np.concatenate(self._collected).mean(axis=0)
            self._collected = []
        with np.errstate(divide="ignore", invalid="ignore"):
            density = -np.log(values / self._baseline)
        density[in_baseline] = np.nan
        return density


RAW = "Raw intensity"
RAW_UNIT = "detected light, device units"

SIGNAL_KINDS: Mapping[str, Callable[[], list[Processor]]] = {
    RAW: lambda: [],
    "Optical density": lambda: [OpticalDensity(OD_BASELINE_SECONDS)],
}
"""Each signal kind's name and a factory for its (fresh) processor chain."""


@dataclass
class Signal:
    """One signal kind: its processor chain, output channels and unit, and recent output."""

    channels: list[ChannelInfo]
    unit: str
    processors: list[Processor]
    window: SampleWindow


class SignalPipeline:
    """Feed raw chunks through every signal kind and keep each kind's recent output.

    All kinds are computed continuously, so switching between them is instant and
    shows history.
    """

    def __init__(
        self,
        channels: Sequence[ChannelInfo],
        capacity: int,
        kinds: Mapping[str, Callable[[], list[Processor]]] = SIGNAL_KINDS,
    ) -> None:
        self.signals: dict[str, Signal] = {}
        for name, make_processors in kinds.items():
            processors = make_processors()
            outputs, unit = list(channels), RAW_UNIT
            for processor in processors:
                outputs = processor.output_channels(outputs)
                unit = processor.output_unit(unit)
            window = SampleWindow(capacity, len(outputs))
            self.signals[name] = Signal(outputs, unit, processors, window)

    def push(self, times: np.ndarray, values: np.ndarray) -> None:
        """Process one raw chunk ``(n, n_channels)`` for every signal kind."""
        for signal in self.signals.values():
            output = values
            for processor in signal.processors:
                output = processor.process(times, output)
            signal.window.push(times, output)
