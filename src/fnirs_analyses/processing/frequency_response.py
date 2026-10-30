"""Frequency responses of a preset's filter stages, for the Pipeline tab's plot.

A filter stage (one whose kind doesn't convert) has a response when its method has a ``gain``:
the linear time-invariant filters. Optical density and Beer–Lambert act on each sample alone, so
they leave the spectrum's shape alone and aren't listed. A linear detrend changes with every
sample and a placeholder isn't written, so neither has a response; the chain's response leaves
them out, and ``StageGain.reason`` says why.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.presets import Preset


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


def chain_gain(gains: Sequence[StageGain], freqs_hz: np.ndarray) -> np.ndarray:
    """Return the product of the stages' responses ``(m,)``, complex; stages without one are left
    out, and with none at all it is 1 at every frequency."""
    total = np.ones(np.shape(freqs_hz), dtype=complex)
    for stage in gains:
        if stage.gain is not None:
            total = total * stage.gain
    return total
