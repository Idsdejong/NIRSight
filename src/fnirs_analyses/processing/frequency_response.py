"""Frequency responses and group delays of a preset's filter stages, for the Pipeline tab.

A filter stage (one whose kind doesn't convert) has a response when its method has a ``gain``:
the linear time-invariant filters. Optical density and Beer–Lambert act on each sample alone, so
they leave the spectrum's shape alone and aren't listed. A linear detrend changes with every
sample and a placeholder isn't written, so neither has a response; the chain's response leaves
them out, and ``StageGain.reason`` says why.

The group delay (−dφ/dω) comes from the same complex gains. A stage without a response has an
unknown delay, not a delay of 0, so a chain with such a stage has an unknown delay too:
``PresetDelays`` gives the known stages' sum separately.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.presets import Preset

HAEMODYNAMIC_BAND_HZ = (0.01, 0.2)  # where a haemodynamic response has its power
DELAY_REFERENCE_HZ = 0.1  # the frequency a single number for a delay is given at
BAND_POINTS = 100  # frequencies in the band, on a log scale
# The phase is compared this far either side of a frequency, relative to it: small next to the
# filters' features, and large enough for the phase difference to stand well above rounding.
RELATIVE_STEP = 1e-4
MAX_PHASE_STEP = np.pi / 2  # a phase change this big over so small a step is a zero of the gain


@dataclass(frozen=True, slots=True, eq=False)
class StageGain:
    """The response of one enabled filter stage.

    - ``index``: the stage's index in ``preset.stages``.
    - ``label``: the kind's label (``"Moving average"``).
    - ``gain``: the complex response ``(m,)`` at the frequencies asked for; None without one.
    - ``reason``: why there is no response (``""`` with one).
    """

    index: int
    label: str
    gain: np.ndarray | None
    reason: str


def stage_gains(
    preset: Preset, context: PipelineContext, freqs_hz: np.ndarray
) -> tuple[StageGain, ...]:
    """Return the response of each enabled filter stage of ``preset``, in stage order.

    ``freqs_hz (m,)`` are on the axis of the input's nominal rate (``context.sfreq``); the
    per-sample methods design their filters at the processing rate. A stage whose data can't be
    filtered (a band edge above Nyquist) has no response, with the reason.
    """
    freqs_hz = np.asarray(freqs_hz, dtype=float)
    gains = []
    for index, settings in enumerate(preset.stages):
        kind = settings.stage_kind
        if not settings.enabled or kind.converts_to is not None:
            continue
        method = settings.method_info
        gain, reason = None, ""
        if method.build is None:
            reason = "a placeholder, not written yet"
        elif method.gain is None:
            reason = "no frequency response: it changes with every sample"
        else:
            try:
                gain = np.asarray(method.gain(settings.params, context, freqs_hz), dtype=complex)
            except StageUnavailable as error:
                reason = str(error)
        gains.append(StageGain(index, kind.label, gain, reason))
    return tuple(gains)


@dataclass(frozen=True, slots=True, eq=False)
class StageDelay:
    """The group delay of one enabled filter stage.

    - ``index``: the stage's index in ``preset.stages``.
    - ``label``: the kind's label.
    - ``delay_seconds``: ``(m,)`` s at the frequencies asked for, NaN at a zero of the gain, where
      the phase jumps and the delay is undefined; None without a response.
    - ``reason``: why there is no response (``""`` with one).
    """

    index: int
    label: str
    delay_seconds: np.ndarray | None
    reason: str


def stage_delays(
    preset: Preset, context: PipelineContext, freqs_hz: np.ndarray
) -> tuple[StageDelay, ...]:
    """Return the group delay of each enabled filter stage of ``preset``, in stage order.

    ``freqs_hz (m,)``, all > 0, are on the axis of the input's nominal rate, so the delays are in
    s of that input. Raise ``ValueError`` for a frequency ≤ 0, where the phase has no two sides.
    """
    freqs_hz = np.asarray(freqs_hz, dtype=float)
    if np.any(freqs_hz <= 0):
        raise ValueError("A group delay needs frequencies > 0 Hz")
    steps = RELATIVE_STEP * freqs_hz
    above = stage_gains(preset, context, freqs_hz + steps)
    below = stage_gains(preset, context, freqs_hz - steps)
    delays = []
    for upper, lower in zip(above, below, strict=True):
        delay = None if upper.gain is None else _group_delay(upper.gain, lower.gain, steps)
        delays.append(StageDelay(upper.index, upper.label, delay, upper.reason))
    return tuple(delays)


def _group_delay(above: np.ndarray, below: np.ndarray, steps_hz: np.ndarray) -> np.ndarray:
    """Return −dφ/dω in s from the gains ``steps_hz`` above and below each frequency."""
    # The angle of the product is the phase difference with no unwrapping to get wrong.
    phase_change = np.angle(above * np.conj(below))
    delay = -phase_change / (2 * np.pi * 2 * steps_hz)
    return np.where(np.abs(phase_change) > MAX_PHASE_STEP, np.nan, delay)


@dataclass(frozen=True, slots=True)
class DelaySummary:
    """A group delay in s: at ``DELAY_REFERENCE_HZ``, and its lowest and highest in
    ``HAEMODYNAMIC_BAND_HZ``. NaN where it is unknown or undefined."""

    at_reference_seconds: float
    band_low_seconds: float
    band_high_seconds: float

    @classmethod
    def unknown(cls) -> DelaySummary:
        """Return a delay nothing is known about."""
        return cls(float("nan"), float("nan"), float("nan"))


@dataclass(frozen=True, slots=True)
class StageDelaySummary:
    """One filter stage's delay, with ``index`` and ``label`` as in ``StageDelay``, and ``reason``
    saying why it is unknown (``""`` when it isn't)."""

    index: int
    label: str
    delay: DelaySummary
    reason: str


@dataclass(frozen=True, slots=True)
class PresetDelays:
    """The group delays of a preset's filter stages.

    - ``stages``: each enabled filter stage, in stage order.
    - ``unknown``: those without a response.
    - ``chain``: the whole chain's delay; unknown when any stage's is, never with that stage as 0.
    - ``known_stages``: the sum of the stages with a response, the chain's delay without
      ``unknown``.
    """

    stages: tuple[StageDelaySummary, ...]
    unknown: tuple[StageDelaySummary, ...]
    chain: DelaySummary
    known_stages: DelaySummary


def preset_delays(preset: Preset, context: PipelineContext) -> PresetDelays:
    """Return the group delays of ``preset``'s filter stages in the haemodynamic band and at the
    reference frequency, for the input ``context`` describes.

    A chain's delay is the sum of its stages', since their phases add.
    """
    low, high = HAEMODYNAMIC_BAND_HZ
    band = np.geomspace(low, high, BAND_POINTS)
    reference = np.array([DELAY_REFERENCE_HZ])
    in_band = stage_delays(preset, context, band)
    at_reference = stage_delays(preset, context, reference)
    stages = []
    known_band = np.zeros(BAND_POINTS)
    known_reference = 0.0
    for stage, point in zip(in_band, at_reference, strict=True):
        if stage.delay_seconds is None:
            stages.append(
                StageDelaySummary(stage.index, stage.label, DelaySummary.unknown(), stage.reason)
            )
            continue
        known_band = known_band + stage.delay_seconds
        known_reference = known_reference + float(point.delay_seconds[0])
        summary = _summary(float(point.delay_seconds[0]), stage.delay_seconds)
        stages.append(StageDelaySummary(stage.index, stage.label, summary, ""))
    unknown = tuple(stage for stage in stages if stage.reason)
    known = _summary(known_reference, known_band)
    return PresetDelays(tuple(stages), unknown, DelaySummary.unknown() if unknown else known, known)


def _summary(at_reference: float, in_band: np.ndarray) -> DelaySummary:
    """Return the delay's summary; a zero of the gain inside the band is left out of the range."""
    finite = in_band[np.isfinite(in_band)]
    if finite.size == 0:
        return DelaySummary(at_reference, float("nan"), float("nan"))
    return DelaySummary(at_reference, float(finite.min()), float(finite.max()))


def chain_gain(gains: Sequence[StageGain], freqs_hz: np.ndarray) -> np.ndarray:
    """Return the product of the stages' responses ``(m,)``, complex; stages without one are left
    out, and with none at all it is 1 at every frequency."""
    total = np.ones(np.shape(freqs_hz), dtype=complex)
    for stage in gains:
        if stage.gain is not None:
            total = total * stage.gain
    return total
