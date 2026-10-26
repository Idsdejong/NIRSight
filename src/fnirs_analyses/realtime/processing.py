"""Live signal processing: the extension point for derived signals.

A *signal kind* is a chain of processors that every incoming raw chunk runs
through. To add one (for example HbO/HbR via the modified Beer-Lambert law, or a
band-pass filter), write a class with the three :class:`Processor` methods and
register a factory for its chain in :data:`SIGNAL_KINDS`. The monitor lists the
new kind automatically, and the measures of its output channels (such as
``hbo``/``hbr``) appear as toggles without any UI change.

Processors must be causal: they see each chunk once, in order, and keep whatever
state they need (a baseline, filter state) between chunks. Factories receive the
session's :class:`Baseline` (None until the triggers mark one); when it changes,
the pipeline rebuilds the chains and replays the raw history through them.
"""

from __future__ import annotations

import math
import warnings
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
"""Fallback baseline length when no rest block is known; the dataset paper uses 20 s."""


@dataclass(frozen=True)
class Baseline:
    """A baseline period on the pipeline's time axis: ``start <= t < end``."""

    start: float
    end: float


class OpticalDensity:
    """Optical density ``-ln(I / I0)``, with ``I0`` the mean intensity over a baseline.

    The baseline is ``window`` if given (the rest block marked by the triggers),
    otherwise the first ``baseline_seconds`` from the first sample. Output is NaN
    until a sample at or after the baseline's end arrives; from then on every
    sample, including the rest of that chunk, is relative to the fixed baseline.
    """

    def __init__(
        self, baseline_seconds: float = OD_BASELINE_SECONDS, window: Baseline | None = None
    ) -> None:
        self.baseline_seconds = baseline_seconds
        self.window = window
        self._collected: list[np.ndarray] = []
        self._baseline: np.ndarray | None = None

    def output_channels(self, inputs: Sequence[ChannelInfo]) -> list[ChannelInfo]:
        return list(inputs)

    def output_unit(self, input_unit: str) -> str:
        if self.window is not None:
            return f"absorption vs rest block {self.window.start:.0f}–{self.window.end:.0f} s"
        return f"absorption vs first {self.baseline_seconds:g} s"

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        if not len(times):
            return np.empty(values.shape)
        if self.window is None:
            start = float(times[0])
            self.window = Baseline(start, start + self.baseline_seconds)
        if self._baseline is None:
            inside = (times >= self.window.start) & (times < self.window.end)
            self._collected.append(values[inside])
            if times[-1] < self.window.end:
                return np.full(values.shape, np.nan)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # no samples inside: NaN
                self._baseline = np.concatenate(self._collected).mean(axis=0)
            self._collected = []
        with np.errstate(divide="ignore", invalid="ignore"):
            return -np.log(values / self._baseline)


RAW = "Raw intensity"
RAW_UNIT = "detected light, device units"

SignalFactory = Callable[[Baseline | None], list[Processor]]

SIGNAL_KINDS: Mapping[str, SignalFactory] = {
    RAW: lambda baseline: [],
    "Optical density": lambda baseline: [OpticalDensity(OD_BASELINE_SECONDS, baseline)],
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
    shows history. ``signals[RAW]`` holds the raw history.
    """

    def __init__(
        self,
        channels: Sequence[ChannelInfo],
        capacity: int,
        kinds: Mapping[str, SignalFactory] = SIGNAL_KINDS,
    ) -> None:
        self._channels = list(channels)
        self._capacity = capacity
        self._kinds = kinds
        self.baseline: Baseline | None = None
        self.signals = {name: self._signal(make) for name, make in kinds.items()}

    def _signal(self, make_processors: SignalFactory) -> Signal:
        processors = make_processors(self.baseline)
        outputs, unit = self._channels, RAW_UNIT
        for processor in processors:
            outputs = processor.output_channels(outputs)
            unit = processor.output_unit(unit)
        return Signal(outputs, unit, processors, SampleWindow(self._capacity, len(outputs)))

    def push(self, times: np.ndarray, values: np.ndarray) -> None:
        """Process one raw chunk ``(n, n_channels)`` for every signal kind."""
        for signal in self.signals.values():
            output = values
            for processor in signal.processors:
                output = processor.process(times, output)
            signal.window.push(times, output)

    def set_baseline(self, baseline: Baseline) -> None:
        """Rebuild the derived signals for ``baseline`` and recompute their history.

        The raw history is replayed as one chunk, so samples before the baseline
        get values too (as far back as the raw window reaches).
        """
        self.baseline = baseline
        times, values = self.signals[RAW].window.last(math.inf)
        for name, make_processors in self._kinds.items():
            if name == RAW:
                continue
            signal = self._signal(make_processors)
            output = values
            for processor in signal.processors:
                output = processor.process(times, output)
            signal.window.push(times, output)
            self.signals[name] = signal
