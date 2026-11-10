"""The stage kinds and their methods: what a preset's stages may be.

A kind says where its stages may sit (the domains it takes: raw intensities, OD or Hb) and whether
it converts (optical density: raw → od; Beer–Lambert: od → hb). Each method is a ``Method``
(params, factory, status) defined next to its stage.

To add a method: its ``Method`` and an entry in its kind's ``methods``. To add a kind: a
``StageKind`` entry in ``STAGES``. Nothing else changes: presets, the pipeline and the Pipeline tab
read this registry.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from fnirs_analyses.processing import (
    beer_lambert,
    beer_lambert_ts_implementation,
    butterworth_dspfilters,
    cbsi,
    common_average,
    exponential_moving_average,
    filters,
    linear_detrend,
    moving_average,
    optical_density,
    optical_density_ts_implementation,
)
from fnirs_analyses.processing.base import DOMAINS, Domain, Method


@dataclass(frozen=True, slots=True)
class StageKind:
    """A stage kind: its label, the domains it takes, what it converts to and its methods."""

    label: str
    domains: tuple[Domain, ...]
    converts_to: Domain | None
    methods: Mapping[str, Method]

    def __post_init__(self) -> None:
        object.__setattr__(self, "methods", MappingProxyType(dict(self.methods)))

    def method(self, name: object) -> Method:
        """Return the method called ``name``; raise ``ValueError`` naming the known ones."""
        if not isinstance(name, str) or name not in self.methods:
            raise ValueError(
                f"Unknown {self.label} method {name!r}; use one of {', '.join(self.methods)}"
            )
        return self.methods[name]


STAGES: dict[str, StageKind] = {
    "optical_density": StageKind(
        "Optical density",
        ("raw",),
        "od",
        {
            "standard": optical_density.METHOD,
            "ts_implementation": optical_density_ts_implementation.METHOD,
        },
    ),
    "beer_lambert": StageKind(
        "Beer–Lambert",
        ("od",),
        "hb",
        {
            "standard": beer_lambert.METHOD,
            "ts_implementation": beer_lambert_ts_implementation.METHOD,
        },
    ),
    "butterworth": StageKind(
        "Butterworth",
        DOMAINS,
        None,
        {
            "standard": filters.BANDPASS_METHOD,
            "ts_implementation": butterworth_dspfilters.TS_IMPLEMENTATION_METHOD,
            "dspfilters": butterworth_dspfilters.DSPFILTERS_METHOD,
        },
    ),
    "moving_average": StageKind(
        "Moving average", DOMAINS, None, {"standard": moving_average.METHOD}
    ),
    "exponential_moving_average": StageKind(
        "Exponential moving average", DOMAINS, None, {"standard": exponential_moving_average.METHOD}
    ),
    "linear_detrend": StageKind(
        "Linear detrend", DOMAINS, None, {"standard": linear_detrend.METHOD}
    ),
    "common_average": StageKind(
        "Common average", ("od", "hb"), None, {"standard": common_average.METHOD}
    ),
    "cbsi": StageKind("CBSI", ("hb",), None, {"standard": cbsi.METHOD}),
}


def stage_kind(kind: object) -> StageKind:
    """Return the kind called ``kind``; raise ``ValueError`` naming the known ones."""
    if not isinstance(kind, str) or kind not in STAGES:
        raise ValueError(f"Unknown stage kind {kind!r}; use one of {', '.join(STAGES)}")
    return STAGES[kind]
