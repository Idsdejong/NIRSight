"""What every processing stage shares: the stage interface, the context a pipeline is built in, and
the units of the taps.

A stage is built knowing its input channels, so its output channels and unit are plain
attributes. To add a stage, write a class with ``output_channels``, ``output_unit`` and
``process`` (see ``Stage``), then register it in ``presets.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.montage import Montage

RAW_UNIT = "a.u."  # device intensity units
OD_UNIT = "OD"  # optical density, natural log, dimensionless
HB_UNIT = "µM"


class StageUnavailable(ValueError):
    """The data can't go through this stage (no positions, an unknown wavelength, …).

    The message says why and what to do; the pipeline shows it in place of the tap.
    """


@dataclass(frozen=True, slots=True)
class TapInfo:
    """The channels (column order of the tap's values) and unit of one tap."""

    channels: tuple[ChannelInfo, ...]
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "channels", tuple(self.channels))


@dataclass(frozen=True, slots=True)
class PipelineContext:
    """What a pipeline needs to know about its input besides the preset.

    - ``channels``: the raw channels, as the source gives them.
    - ``sfreq``: the nominal sample rate in Hz.
    - ``montage``: optode positions; without them there is no Hb.
    - ``baseline``: the OD reference window, on the same clock as the pushed times. Without it,
      OD and every later tap stay NaN.
    """

    channels: tuple[ChannelInfo, ...]
    sfreq: float
    montage: Montage | None = None
    baseline: BaselineWindow | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "channels", tuple(self.channels))
        if not self.sfreq > 0:
            raise ValueError(f"A pipeline needs a sample rate > 0 Hz; got {self.sfreq}")


class Stage(Protocol):
    """One causal step of a pipeline.

    ``process(times, values)`` takes ``times (k,)``, strictly increasing and later than the
    previous call's, and ``values (k, n_in)`` float64 in the input's column order. It returns a
    new ``(k, len(output_channels))`` float64 array in ``output_unit``. It never changes its input,
    accepts ``k == 0``, and keeps its state between calls, so the chunking never changes the
    output.
    """

    @property
    def output_channels(self) -> tuple[ChannelInfo, ...]:
        """Return the output's channels, in column order."""
        ...

    @property
    def output_unit(self) -> str:
        """Return the output's unit."""
        ...

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the output rows for a chunk of input rows."""
        ...
