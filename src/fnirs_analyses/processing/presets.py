"""Presets: an ordered list of stages, each a kind, a method and its parameters; the built-in
presets and the JSON file.

Optical density converts raw intensities to OD and Beer–Lambert converts OD to Hb. Every preset
has each exactly once, always on, and every other stage sits in a domain its kind takes
(``registry.STAGES``). To add a kind or a method, see ``registry.py``; presets need no change.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fnirs_analyses.core.json_files import (
    check_header,
    check_keys,
    header,
    read_json,
    require_list,
    require_object,
    require_text,
    write_json,
)
from fnirs_analyses.processing.base import Method, PipelineContext, Stage, TapInfo
from fnirs_analyses.processing.params import params_from_dict, params_to_dict
from fnirs_analyses.processing.registry import StageKind, stage_kind

FORMAT = "fnirs-analyses/preset"
VERSION = 2


@dataclass(frozen=True, slots=True)
class StageSettings:
    """One stage of a preset: a kind of ``STAGES``, one of its methods and that method's params.

    ``params`` None gives the method's defaults. A disabled stage is kept but not run.
    """

    kind: str
    method: str = "standard"
    params: Any = None
    enabled: bool = True

    def __post_init__(self) -> None:
        method = stage_kind(self.kind).method(self.method)
        if self.params is None:
            object.__setattr__(self, "params", method.params())
        elif type(self.params) is not method.params:
            raise ValueError(
                f"{self.label}: params must be {method.params.__name__}; got "
                f"{type(self.params).__name__}"
            )
        if not isinstance(self.enabled, bool):
            raise ValueError(f"'enabled' must be true or false; got {self.enabled!r}")

    @property
    def stage_kind(self) -> StageKind:
        """Return the stage's kind."""
        return stage_kind(self.kind)

    @property
    def method_info(self) -> Method:
        """Return the stage's method: its params type, factory, status and assumed parts."""
        return self.stage_kind.method(self.method)

    @property
    def label(self) -> str:
        """Return ``"Beer–Lambert (ts_implementation)"``."""
        return f"{self.stage_kind.label} ({self.method})"

    def build(self, inputs: TapInfo, context: PipelineContext) -> Stage:
        """Return the stage for input ``inputs``; raise ``NotImplementedError`` for a placeholder.

        Data the stage can't handle raises ``StageUnavailable``.
        """
        build = self.method_info.build
        if build is None:
            raise NotImplementedError(
                f"{self.stage_kind.label} method '{self.method}' is a placeholder until it is "
                "written from docs/program/methods.md; use another method"
            )
        return build(self.params, inputs, context)

    def to_dict(self) -> dict[str, object]:
        """Return ``{"kind", "method", "enabled", "params": {...}}``."""
        return {
            "kind": self.kind,
            "method": self.method,
            "enabled": self.enabled,
            "params": params_to_dict(self.params),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> StageSettings:
        """Return the stage stored by ``to_dict()``; every key and every param is required."""
        check_keys(data, ("kind", "method", "enabled", "params"), "A stage")
        kind = stage_kind(data["kind"])
        method = kind.method(data["method"])
        params = require_object(data["params"], f"The {data['kind']} 'params'")
        return cls(
            kind=data["kind"],
            method=data["method"],
            params=params_from_dict(method.params, params, f"The {data['kind']} params"),
            enabled=data["enabled"],
        )


@dataclass(frozen=True, slots=True)
class Preset:
    """A named, ordered list of stages: raw → optical density → Beer–Lambert → Hb, in order."""

    name: str
    stages: tuple[StageSettings, ...]
    copied_from: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A preset needs a name")
        object.__setattr__(self, "stages", tuple(self.stages))
        for settings in self.stages:
            if not isinstance(settings, StageSettings):
                raise ValueError(
                    f"Preset '{self.name}': {type(settings).__name__} is not a stage; use "
                    "StageSettings"
                )
        _check_chain(self.name, self.stages)

    def unimplemented(self) -> tuple[str, ...]:
        """Return the enabled placeholder stages, as ``"Linear detrend (standard)"``."""
        return tuple(
            settings.label
            for settings in self.stages
            if settings.enabled and settings.method_info.build is None
        )

    def to_dict(self) -> dict[str, object]:
        """Return the preset as a JSON-ready dict, header included."""
        data: dict[str, object] = {**header(FORMAT, VERSION), "name": self.name}
        if self.copied_from is not None:
            data["copied_from"] = self.copied_from
        data["stages"] = [settings.to_dict() for settings in self.stages]
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Preset:
        """Return the preset stored in ``data``; unknown and missing keys are errors.

        Version 1 (the presets from before stages had kinds for OD and Beer–Lambert) is refused.
        """
        if data.get("format") == FORMAT and data.get("version") == 1:
            raise ValueError(
                "This preset has the old format (version 1), which is no longer read; make it "
                "again from a built-in preset, or retrain the bundle that holds it"
            )
        check_header(data, FORMAT, VERSION)
        check_keys(data, ("format", "version", "name", "stages"), "A preset", ("copied_from",))
        stages = require_list(data["stages"], "A preset's 'stages'")
        copied_from = data.get("copied_from")
        return cls(
            name=require_text(data["name"], "The preset name"),
            stages=tuple(
                StageSettings.from_dict(require_object(item, "A stage")) for item in stages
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


def _check_chain(name: str, stages: tuple[StageSettings, ...]) -> None:
    """Walk the domains from raw: every stage must take its domain, and the chain must end in Hb.

    This also makes optical density and Beer–Lambert come exactly once, in that order.
    """
    domain = "raw"
    for position, settings in enumerate(stages, start=1):
        kind = settings.stage_kind
        if domain not in kind.domains:
            raise ValueError(
                f"Preset '{name}': stage {position}, {kind.label}, can't take {domain} data; it "
                f"takes {', '.join(kind.domains)}"
            )
        if kind.converts_to is not None:
            if not settings.enabled:
                raise ValueError(
                    f"Preset '{name}': {kind.label} can't be turned off; every preset converts "
                    "raw intensities to OD and OD to Hb"
                )
            domain = kind.converts_to
    if domain != "hb":
        raise ValueError(
            f"Preset '{name}' ends with {domain} data; it needs optical density, then Beer–Lambert"
        )


# The built-ins come last: creating them runs the checks above.
REFERENCE = Preset(
    "Reference",
    (
        StageSettings("optical_density"),
        StageSettings("beer_lambert"),
        StageSettings("butterworth"),
    ),
)
# Turbo-Satori 2.2's default preprocessing (docs/program/methods.md): its optical density and
# Beer–Lambert (scale 200), then the moving-average low-pass and high-pass.
TS_INSPIRED = Preset(
    "TS-inspired",
    (
        StageSettings("optical_density", "ts_implementation"),
        StageSettings("beer_lambert", "ts_implementation"),
        StageSettings("moving_average"),
    ),
)
BUILT_IN_PRESETS: dict[str, Preset] = {preset.name: preset for preset in (REFERENCE, TS_INSPIRED)}
