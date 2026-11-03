"""What every processing stage shares: the stage interface, the context a pipeline is built in, a
method's description and the units of the taps.

A stage is built knowing its input channels, so its output channels and unit are plain
attributes. To add a stage, write a class with ``output_channels``, ``output_unit`` and
``process`` (see ``Stage``), describe it with a ``Method``, then register it in ``registry.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from math import inf
from typing import Any, Literal, Protocol

import numpy as np

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.montage import Montage

RAW_UNIT = "a.u."  # device intensity units
OD_UNIT = "OD"  # optical density, natural log, dimensionless
HB_UNIT = "µM"

Domain = Literal["raw", "od", "hb"]
DOMAINS: tuple[Domain, ...] = ("raw", "od", "hb")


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
    - ``participant_age_years``: the participant's age, for the DPF of Beer–Lambert's TS
      implementation; None when unknown (that stage is then unavailable).
    - ``processing_sample_rate_hz``: the rate the per-sample methods count samples with
      (``per_sample.processing_rate``); None means ``sfreq``. Standard methods don't read it.
    """

    channels: tuple[ChannelInfo, ...]
    sfreq: float
    montage: Montage | None = None
    baseline: BaselineWindow | None = None
    participant_age_years: int | None = None
    processing_sample_rate_hz: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "channels", tuple(self.channels))
        if not self.sfreq > 0:
            raise ValueError(f"A pipeline needs a sample rate > 0 Hz; got {self.sfreq}")
        check_participant_age(self.participant_age_years)
        check_processing_sample_rate(self.processing_sample_rate_hz)

    @classmethod
    def of(
        cls,
        source: Described,
        baseline: BaselineWindow | None = None,
        processing_sample_rate_hz: float | None = None,
    ) -> PipelineContext:
        """Return the context of a source or a recording: its channels, rate, positions and age,
        with ``baseline`` and the processing sample rate setting."""
        return cls(
            source.channels,
            source.sfreq,
            source.montage,
            baseline,
            source.participant_age_years,
            processing_sample_rate_hz,
        )


class Described(Protocol):
    """What ``PipelineContext.of`` reads: a source's info or a recording."""

    @property
    def channels(self) -> tuple[ChannelInfo, ...]: ...
    @property
    def sfreq(self) -> float: ...
    @property
    def montage(self) -> Montage | None: ...
    @property
    def participant_age_years(self) -> int | None: ...


def check_participant_age(age_years: object) -> None:
    """Raise ``ValueError`` unless ``age_years`` is None or a whole number of years ≥ 0."""
    if age_years is None:
        return
    if isinstance(age_years, bool) or not isinstance(age_years, int) or age_years < 0:
        raise ValueError(
            f"A participant's age must be a whole number of years ≥ 0, or unset; got {age_years!r}"
        )


def check_processing_sample_rate(rate_hz: object) -> None:
    """Raise ``ValueError`` unless ``rate_hz`` is None or a finite number > 0."""
    if rate_hz is None:
        return
    if isinstance(rate_hz, bool) or not isinstance(rate_hz, int | float) or not 0 < rate_hz < inf:
        raise ValueError(
            f"The processing sample rate must be a number > 0 Hz, or unset; got {rate_hz!r}"
        )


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


class Status(StrEnum):
    """How far a method is checked."""

    STANDARD = "standard"  # our textbook definition
    PLACEHOLDER = "placeholder"  # not written yet; can't be built
    # Written from docs/program/methods.md; no reference export compared yet.
    UNVERIFIED = "unverified"
    VERIFIED = "verified"  # equals a reference export (a data test)


StageFactory = Callable[[Any, TapInfo, PipelineContext], Stage]
"""Build a stage from ``(params, input tap, context)``; raise ``StageUnavailable`` for data it
can't handle."""

GainFunction = Callable[[Any, PipelineContext, np.ndarray], np.ndarray]
"""Return a linear filter's complex response ``(m,)`` at ``freqs (m,)`` in Hz, from ``(params,
context, freqs)``; the context gives the rate the filter runs at."""


@dataclass(frozen=True, slots=True)
class Method:
    """One way to compute a stage kind: its parameters, its factory and how far it is checked.

    - ``label``: shown in the Pipeline tab.
    - ``params``: the frozen dataclass of its parameters; ``params()`` gives the defaults.
    - ``build``: the stage factory; None for a placeholder.
    - ``status``: see ``Status``.
    - ``source``: where the definition comes from (``"scipy.signal.butter, SOS"``,
      ``"docs/program/methods.md: moving average"``).
    - ``assumed``: the parts that are published defaults or bug fixes, not checked against the
      reference.
    - ``gain``: the frequency response, for linear filters only.
    """

    label: str
    params: type
    build: StageFactory | None
    status: Status
    source: str
    assumed: tuple[str, ...] = ()
    gain: GainFunction | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "assumed", tuple(self.assumed))
        if (self.build is None) != (self.status is Status.PLACEHOLDER):
            raise ValueError(
                f"Method {self.label!r}: a placeholder has no factory and every other method has "
                "one"
            )
