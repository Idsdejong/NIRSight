"""The pipeline: raw intensities → OD → Beer–Lambert → the preset's filters, with a tap after each.

There is no replay: to recompute after a preset, baseline or late-marker change (causality
rule 5), build a new pipeline and push the raw history in one call. Chunk invariance makes the
result equal to a live run with those settings from the start.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Literal

import numpy as np

from fnirs_analyses.processing.base import (
    RAW_UNIT,
    PipelineContext,
    Stage,
    StageUnavailable,
    TapInfo,
)
from fnirs_analyses.processing.optical_density import OpticalDensity
from fnirs_analyses.processing.presets import Preset, build_beer_lambert, build_filter

Tap = Literal["raw", "od", "hb", "filtered"]
TAPS: tuple[Tap, ...] = ("raw", "od", "hb", "filtered")


class Pipeline:
    """Raw intensities → OD → Beer–Lambert → the preset's enabled filters, with a tap after each.

    A tap is missing when the data can't reach it (no positions, a band edge above Nyquist, …);
    ``unavailable`` says why. Build one with ``Pipeline.build``.
    """

    def __init__(
        self,
        preset: Preset,
        context: PipelineContext,
        taps: Mapping[Tap, TapInfo],
        stages: Mapping[Tap, tuple[Stage, ...]],
        unavailable: Mapping[Tap, str],
    ) -> None:
        self._preset = preset
        self._context = context
        self._taps = dict(taps)
        self._stages = dict(stages)
        self._unavailable = MappingProxyType(dict(unavailable))
        self._last_time: float | None = None

    @classmethod
    def build(cls, preset: Preset, context: PipelineContext) -> Pipeline:
        """Return a fresh pipeline for ``preset`` on input described by ``context``.

        Raise ``NotImplementedError`` when the preset uses a placeholder method. A
        ``StageUnavailable`` makes its tap and every later tap unavailable.
        """
        missing = preset.unimplemented()
        if missing:
            raise NotImplementedError(
                f"Preset '{preset.name}' uses placeholder methods: {', '.join(missing)}; "
                "pick a preset without them"
            )
        taps: dict[Tap, TapInfo] = {"raw": TapInfo(context.channels, RAW_UNIT)}
        stages: dict[Tap, tuple[Stage, ...]] = {}

        def add(tap: Tap, chain: tuple[Stage, ...], info: TapInfo) -> None:
            stages[tap], taps[tap] = chain, info

        try:
            od = OpticalDensity(context.channels, context.baseline)
            add("od", (od,), _output_of(od))
            hb = build_beer_lambert(preset.beer_lambert, taps["od"], context)
            add("hb", (hb,), _output_of(hb))
            filters: list[Stage] = []
            for settings in preset.filters:
                if settings.enabled:
                    inputs = _output_of(filters[-1]) if filters else taps["hb"]
                    filters.append(build_filter(settings, inputs, context))
            add("filtered", tuple(filters), _output_of(filters[-1]) if filters else taps["hb"])
        except StageUnavailable as error:
            unavailable = {tap: str(error) for tap in TAPS[len(taps) :]}
        else:
            unavailable = {}
        return cls(preset, context, taps, stages, unavailable)

    @property
    def preset(self) -> Preset:
        """Return the preset the pipeline was built from."""
        return self._preset

    @property
    def context(self) -> PipelineContext:
        """Return the context the pipeline was built in."""
        return self._context

    @property
    def taps(self) -> tuple[Tap, ...]:
        """Return the available taps in ``TAPS`` order; always starts with ``"raw"``."""
        return tuple(tap for tap in TAPS if tap in self._taps)

    @property
    def unavailable(self) -> Mapping[Tap, str]:
        """Return why each missing tap is missing, by tap."""
        return self._unavailable

    @property
    def last_time(self) -> float | None:
        """Return the time of the newest pushed sample, or None before any."""
        return self._last_time

    def tap(self, name: Tap) -> TapInfo:
        """Return a tap's channels and unit; raise ``ValueError`` saying why if it's missing."""
        if name in self._taps:
            return self._taps[name]
        if name in self._unavailable:
            raise ValueError(f"The {name} tap is unavailable: {self._unavailable[name]}")
        raise ValueError(f"Unknown tap {name!r}; use one of {', '.join(TAPS)}")

    def push(self, times: np.ndarray, values: np.ndarray) -> dict[Tap, np.ndarray]:
        """Run a chunk of raw ``times (k,)`` and ``values (k, n_channels)`` through the stages.

        Return read-only rows ``(k, n_tap_channels)`` per available tap. Times must be finite and
        strictly increase, within the chunk and after the last push. ``raw`` is a read-only view
        of the input, so the caller's array stays writable.
        """
        times = np.asarray(times, dtype=np.float64)
        values = np.asarray(values, dtype=np.float64)
        self._check_chunk(times, values)
        rows: dict[Tap, np.ndarray] = {"raw": _read_only(values.view())}
        current = rows["raw"]
        for tap in self.taps[1:]:
            for stage in self._stages[tap]:
                current = _read_only(stage.process(times, current))
            rows[tap] = current
        if len(times):
            self._last_time = float(times[-1])
        return rows

    def _check_chunk(self, times: np.ndarray, values: np.ndarray) -> None:
        n_channels = len(self._context.channels)
        if times.ndim != 1 or values.shape != (len(times), n_channels):
            raise ValueError(
                f"Pipeline.push: expected times (k,) and values (k, {n_channels}); "
                f"got {times.shape} and {values.shape}"
            )
        if len(times) == 0:
            return
        if not np.all(np.isfinite(times)):
            raise ValueError("Pipeline.push: times must be finite; the chunk holds NaN or inf")
        previous = -np.inf if self._last_time is None else self._last_time
        steps = np.diff(times, prepend=previous)
        if np.any(steps <= 0):
            bad = int(np.argmax(steps <= 0))
            before = self._last_time if bad == 0 else float(times[bad - 1])
            raise ValueError(
                f"Pipeline.push: times must increase; got {float(times[bad])} after {before}. "
                "To recompute, build a new pipeline"
            )


def _output_of(stage: Stage) -> TapInfo:
    return TapInfo(stage.output_channels, stage.output_unit)


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
