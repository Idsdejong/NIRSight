"""Presets: the method and settings of each pipeline stage, the built-in presets and the JSON file.

A preset holds the Beer–Lambert settings and an ordered list of filter settings. Optical density
always comes first and has no settings.

To add a filter kind: a settings dataclass with a ``kind`` class variable, the fields ``enabled``
and ``method``, and its parameters as further fields; a factory per method; an entry in
``STAGES``. A Beer–Lambert method is an entry in ``BEER_LAMBERT_METHODS``. A method that is still
a placeholder (``ts`` until checked in Turbo-Satori) maps to None.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, fields
from typing import Any, ClassVar

from fnirs_analyses.core.json_files import (
    check_header,
    check_keys,
    header,
    read_json,
    require_list,
    require_number,
    require_object,
    require_text,
    write_json,
)
from fnirs_analyses.processing.base import PipelineContext, Stage, TapInfo
from fnirs_analyses.processing.beer_lambert import EXTINCTION_TABLES, BeerLambert
from fnirs_analyses.processing.filters import butterworth_bandpass

FORMAT = "fnirs-analyses/preset"
VERSION = 1

StageFactory = Callable[[Any, TapInfo, PipelineContext], Stage]
_FILTER_FIELDS = ("enabled", "method")


@dataclass(frozen=True, slots=True)
class BeerLambertSettings:
    """The Beer–Lambert method, extinction table and DPF per wavelength.

    - ``method``: a key of ``BEER_LAMBERT_METHODS``.
    - ``extinction``: a key of ``EXTINCTION_TABLES``.
    - ``dpf``: ``(wavelength in nm, DPF)`` pairs, sorted by wavelength; a mapping is accepted too.
    """

    method: str = "standard"
    extinction: str = "prahl"
    dpf: tuple[tuple[float, float], ...] = ((760.0, 6.0), (850.0, 6.0))

    def __post_init__(self) -> None:
        _check_method("Beer–Lambert", self.method, BEER_LAMBERT_METHODS)
        if self.extinction not in EXTINCTION_TABLES:
            raise ValueError(
                f"Unknown extinction table {self.extinction!r}; use one of "
                f"{', '.join(EXTINCTION_TABLES)}"
            )
        object.__setattr__(self, "dpf", _sorted_dpf(self.dpf))

    def dpf_by_wavelength(self) -> dict[float, float]:
        """Return the DPF per wavelength in nm."""
        return dict(self.dpf)

    def to_dict(self) -> dict[str, object]:
        """Return ``{"method", "extinction", "dpf": {"760": 6.0, ...}}``."""
        return {
            "method": self.method,
            "extinction": self.extinction,
            "dpf": {f"{nm:g}": value for nm, value in self.dpf},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> BeerLambertSettings:
        """Return the settings stored by ``to_dict()``; every key is required."""
        check_keys(data, ("method", "extinction", "dpf"), "The Beer–Lambert settings")
        dpf = require_object(data["dpf"], "The Beer–Lambert 'dpf'")
        return cls(
            method=require_text(data["method"], "The Beer–Lambert method"),
            extinction=require_text(data["extinction"], "The extinction table"),
            dpf=tuple((_wavelength_key(nm), value) for nm, value in dpf.items()),
        )


@dataclass(frozen=True, slots=True)
class BandPassSettings:
    """A Butterworth band-pass: edges in Hz and ``order`` as in scipy's ``butter``."""

    kind: ClassVar[str] = "bandpass"
    enabled: bool = True
    method: str = "standard"
    low_hz: float = 0.01
    high_hz: float = 0.2
    order: int = 2

    def __post_init__(self) -> None:
        _check_filter(self)
        low_hz = require_number(self.low_hz, "The band-pass low_hz")
        high_hz = require_number(self.high_hz, "The band-pass high_hz")
        if not 0 < low_hz < high_hz:
            raise ValueError(
                f"A band-pass needs 0 < low_hz < high_hz; got {low_hz:g} and {high_hz:g} Hz"
            )
        if isinstance(self.order, bool) or not isinstance(self.order, int) or self.order < 1:
            raise ValueError(f"A band-pass order must be a whole number ≥ 1; got {self.order!r}")
        object.__setattr__(self, "low_hz", low_hz)
        object.__setattr__(self, "high_hz", high_hz)


FilterSettings = BandPassSettings  # a union once more kinds come (M10.1)


@dataclass(frozen=True, slots=True)
class StageKind:
    """A filter kind: its label, settings dataclass and factory per method (None: placeholder)."""

    label: str
    settings: type
    methods: Mapping[str, StageFactory | None]


def _standard_beer_lambert(
    settings: BeerLambertSettings, inputs: TapInfo, context: PipelineContext
) -> Stage:
    return BeerLambert(
        inputs.channels,
        context.montage,
        EXTINCTION_TABLES[settings.extinction],
        settings.dpf_by_wavelength(),
    )


def _butterworth_bandpass(
    settings: BandPassSettings, inputs: TapInfo, context: PipelineContext
) -> Stage:
    return butterworth_bandpass(
        inputs.channels,
        inputs.unit,
        context.sfreq,
        low_hz=settings.low_hz,
        high_hz=settings.high_hz,
        order=settings.order,
    )


BEER_LAMBERT_METHODS: dict[str, StageFactory | None] = {
    "standard": _standard_beer_lambert,
    "ts": None,
}
STAGES: dict[str, StageKind] = {
    "bandpass": StageKind(
        "Band-pass", BandPassSettings, {"standard": _butterworth_bandpass, "ts": None}
    ),
}


def build_beer_lambert(
    settings: BeerLambertSettings, inputs: TapInfo, context: PipelineContext
) -> Stage:
    """Return the Beer–Lambert stage for OD ``inputs``.

    Raise ``NotImplementedError`` for a placeholder method.
    """
    factory = BEER_LAMBERT_METHODS[settings.method]
    if factory is None:
        raise NotImplementedError(_placeholder("Beer–Lambert", settings.method))
    return factory(settings, inputs, context)


def build_filter(settings: FilterSettings, inputs: TapInfo, context: PipelineContext) -> Stage:
    """Return the filter stage for ``inputs``; raise ``NotImplementedError`` for a placeholder."""
    kind = STAGES[settings.kind]
    factory = kind.methods[settings.method]
    if factory is None:
        raise NotImplementedError(_placeholder(kind.label, settings.method))
    return factory(settings, inputs, context)


def filter_to_dict(settings: FilterSettings) -> dict[str, object]:
    """Return ``{"kind", "enabled", "method", "params": {...}}`` for a filter's settings."""
    return {
        "kind": settings.kind,
        "enabled": settings.enabled,
        "method": settings.method,
        "params": {name: getattr(settings, name) for name in _param_names(type(settings))},
    }


def filter_from_dict(data: Mapping[str, object]) -> FilterSettings:
    """Return the filter settings stored by ``filter_to_dict()``; every param is required."""
    check_keys(data, ("kind", "enabled", "method", "params"), "A filter stage")
    kind = data["kind"]
    if kind not in STAGES:
        raise ValueError(f"Unknown filter kind {kind!r}; use one of {', '.join(STAGES)}")
    settings_type = STAGES[kind].settings
    params = require_object(data["params"], f"The {kind} 'params'")
    check_keys(params, _param_names(settings_type), f"The {kind} params")
    return settings_type(enabled=data["enabled"], method=data["method"], **params)


@dataclass(frozen=True, slots=True)
class Preset:
    """Settings for Beer–Lambert and the filters, applied in order after it."""

    name: str
    beer_lambert: BeerLambertSettings = field(default_factory=BeerLambertSettings)
    filters: tuple[FilterSettings, ...] = ()
    copied_from: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A preset needs a name")
        object.__setattr__(self, "filters", tuple(self.filters))
        settings_types = tuple(kind.settings for kind in STAGES.values())
        for settings in self.filters:
            if not isinstance(settings, settings_types):
                raise ValueError(
                    f"Preset '{self.name}': {type(settings).__name__} is not filter settings; "
                    f"use one of {', '.join(t.__name__ for t in settings_types)}"
                )

    def unimplemented(self) -> tuple[str, ...]:
        """Return the enabled stages whose method is a placeholder, as ``"Band-pass (ts)"``."""
        found = []
        if BEER_LAMBERT_METHODS[self.beer_lambert.method] is None:
            found.append(f"Beer–Lambert ({self.beer_lambert.method})")
        for settings in self.filters:
            kind = STAGES[settings.kind]
            if settings.enabled and kind.methods[settings.method] is None:
                found.append(f"{kind.label} ({settings.method})")
        return tuple(found)

    def to_dict(self) -> dict[str, object]:
        """Return the preset as a JSON-ready dict, header included."""
        data: dict[str, object] = {**header(FORMAT, VERSION), "name": self.name}
        if self.copied_from is not None:
            data["copied_from"] = self.copied_from
        data["beer_lambert"] = self.beer_lambert.to_dict()
        data["filters"] = [filter_to_dict(settings) for settings in self.filters]
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Preset:
        """Return the preset stored in ``data``; unknown and missing keys are errors."""
        check_header(data, FORMAT, VERSION)
        check_keys(
            data,
            ("format", "version", "name", "beer_lambert", "filters"),
            "A preset",
            optional=("copied_from",),
        )
        filters = require_list(data["filters"], "A preset's 'filters'")
        copied_from = data.get("copied_from")
        return cls(
            name=require_text(data["name"], "The preset name"),
            beer_lambert=BeerLambertSettings.from_dict(
                require_object(data["beer_lambert"], "The preset's 'beer_lambert'")
            ),
            filters=tuple(
                filter_from_dict(require_object(item, "A filter stage")) for item in filters
            ),
            copied_from=None if copied_from is None else require_text(copied_from, "'copied_from'"),
        )


def load_preset(path: str | os.PathLike[str]) -> Preset:
    """Return the preset stored in a JSON file."""
    try:
        return Preset.from_dict(read_json(path))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def save_preset(preset: Preset, path: str | os.PathLike[str]) -> None:
    """Write a preset to a JSON file."""
    write_json(path, preset.to_dict())


def _placeholder(label: str, method: str) -> str:
    return (
        f"{label} method '{method}' is a placeholder until it is checked in Turbo-Satori "
        "(spec 'TS facts'); use 'standard'"
    )


def _check_filter(settings: FilterSettings) -> None:
    if not isinstance(settings.enabled, bool):
        raise ValueError(f"'enabled' must be true or false; got {settings.enabled!r}")
    kind = STAGES[settings.kind]
    _check_method(kind.label, settings.method, kind.methods)


def _check_method(label: str, method: object, methods: Mapping[str, object]) -> None:
    if not isinstance(method, str) or method not in methods:
        raise ValueError(f"Unknown {label} method {method!r}; use one of {', '.join(methods)}")


def _sorted_dpf(
    dpf: Iterable[tuple[float, float]] | Mapping[float, float],
) -> tuple[tuple[float, float], ...]:
    items = dpf.items() if isinstance(dpf, Mapping) else dpf
    pairs = sorted(
        (require_number(nm, "A DPF wavelength"), require_number(value, "A DPF"))
        for nm, value in items
    )
    for index, (nm, value) in enumerate(pairs):
        if index and nm == pairs[index - 1][0]:
            raise ValueError(f"The DPF for {nm:g} nm is given twice; give it once")
        if not nm > 0 or not value > 0:
            raise ValueError(f"DPF {value:g} at {nm:g} nm: both must be > 0")
    return tuple(pairs)


def _param_names(settings_type: type) -> tuple[str, ...]:
    return tuple(f.name for f in fields(settings_type) if f.name not in _FILTER_FIELDS)


def _wavelength_key(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        raise ValueError(f'DPF key {text!r} is not a wavelength in nm; write it as "760"') from None


# The built-ins come last: creating them runs the checks above.
REFERENCE = Preset("Reference", BeerLambertSettings(), (BandPassSettings(),))
# Stand-ins until the TS facts are in (M10.2): TS methods with default parameters, since what TS's
# "order" means is still unknown. M10.1 adds the MA and EMA high-pass.
TS_INSPIRED = Preset(
    "TS-inspired", BeerLambertSettings(method="ts"), (BandPassSettings(method="ts"),)
)
BUILT_IN_PRESETS: dict[str, Preset] = {preset.name: preset for preset in (REFERENCE, TS_INSPIRED)}
