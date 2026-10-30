"""Preset editing for the Pipeline tab: pure functions from a preset to a changed one.

Stages are addressed by their index in ``preset.stages``. Each function returns a new ``Preset``
and raises ``ValueError`` saying what is wrong when the change breaks the chain (a stage in a
domain its kind doesn't take, optical density or Beer–Lambert removed or turned off) or fails a
parameter's check; the preset passed in is never changed.
"""

from __future__ import annotations

from dataclasses import replace

from fnirs_analyses.processing.base import Domain
from fnirs_analyses.processing.presets import Preset, StageSettings
from fnirs_analyses.processing.registry import STAGES


def domain_at(preset: Preset, index: int) -> Domain:
    """Return the domain of the data at position ``index`` (0 to ``len(stages)``): what a stage
    inserted there would take."""
    _check_position(preset, index)
    domain: Domain = "raw"
    for settings in preset.stages[:index]:
        converts_to = settings.stage_kind.converts_to
        if converts_to is not None:
            domain = converts_to
    return domain


def insertable_kinds(preset: Preset, index: int) -> tuple[str, ...]:
    """Return the kinds a stage inserted at ``index`` may be, in ``STAGES`` order: those that take
    the domain there and don't convert (every preset has optical density and Beer–Lambert)."""
    domain = domain_at(preset, index)
    return tuple(
        name for name, kind in STAGES.items() if kind.converts_to is None and domain in kind.domains
    )


def insert_stage(preset: Preset, index: int, kind: str, method: str = "standard") -> Preset:
    """Return ``preset`` with a new, enabled stage of ``kind`` at ``index``, with its method's
    defaults."""
    if kind not in insertable_kinds(preset, index):
        label = STAGES[kind].label if kind in STAGES else repr(kind)
        raise ValueError(
            f"{label} can't be inserted at position {index + 1}; use one of "
            f"{', '.join(insertable_kinds(preset, index))}"
        )
    stages = list(preset.stages)
    stages.insert(index, StageSettings(kind, method))
    return _with_stages(preset, stages)


def remove_stage(preset: Preset, index: int) -> Preset:
    """Return ``preset`` without stage ``index``; optical density and Beer–Lambert stay."""
    settings = _stage(preset, index)
    if settings.stage_kind.converts_to is not None:
        raise ValueError(
            f"{settings.stage_kind.label} can't be removed; every preset converts raw intensities "
            "to OD and OD to Hb"
        )
    return _with_stages(preset, preset.stages[:index] + preset.stages[index + 1 :])


def move_stage(preset: Preset, index: int, to: int) -> Preset:
    """Return ``preset`` with stage ``index`` moved to index ``to``, the others keeping their
    order."""
    settings = _stage(preset, index)
    _stage(preset, to)
    stages = list(preset.stages)
    del stages[index]
    stages.insert(to, settings)
    return _with_stages(preset, stages)


def can_move(preset: Preset, index: int, to: int) -> bool:
    """Return whether ``move_stage(preset, index, to)`` gives a valid preset."""
    try:
        move_stage(preset, index, to)
    except ValueError:
        return False
    return True


def set_enabled(preset: Preset, index: int, enabled: bool) -> Preset:
    """Return ``preset`` with stage ``index`` turned on or off."""
    return _with_stage(preset, index, replace(_stage(preset, index), enabled=enabled))


def set_method(preset: Preset, index: int, method: str) -> Preset:
    """Return ``preset`` with stage ``index`` computed by ``method``; it keeps its parameters when
    the new method has the same params type, and gets the new method's defaults otherwise."""
    settings = _stage(preset, index)
    new = settings.stage_kind.method(method)
    params = settings.params if type(settings.params) is new.params else None
    return _with_stage(
        preset, index, StageSettings(settings.kind, method, params, settings.enabled)
    )


def set_param(preset: Preset, index: int, name: str, value: object) -> Preset:
    """Return ``preset`` with parameter ``name`` of stage ``index`` set to ``value``; the params'
    checks raise ``ValueError`` for a bad value."""
    settings = _stage(preset, index)
    try:
        params = replace(settings.params, **{name: value})
    except TypeError:
        raise ValueError(
            f"{settings.label} has no parameter {name!r}; see its method's params"
        ) from None
    return _with_stage(preset, index, replace(settings, params=params))


def rename_preset(preset: Preset, name: str) -> Preset:
    """Return ``preset`` named ``name`` (stripped); a blank name raises ``ValueError``."""
    return replace(preset, name=name.strip())


def copy_preset(preset: Preset, name: str) -> Preset:
    """Return a copy of ``preset`` named ``name``, noting the preset it was copied from."""
    return Preset(name.strip(), preset.stages, copied_from=preset.name)


def _stage(preset: Preset, index: int) -> StageSettings:
    if not 0 <= index < len(preset.stages):
        raise ValueError(
            f"Preset '{preset.name}' has no stage {index + 1}; it has {len(preset.stages)}"
        )
    return preset.stages[index]


def _check_position(preset: Preset, index: int) -> None:
    if not 0 <= index <= len(preset.stages):
        raise ValueError(
            f"Preset '{preset.name}' has no position {index + 1}; it has {len(preset.stages) + 1}"
        )


def _with_stage(preset: Preset, index: int, settings: StageSettings) -> Preset:
    stages = list(preset.stages)
    stages[index] = settings
    return _with_stages(preset, stages)


def _with_stages(preset: Preset, stages: list[StageSettings] | tuple[StageSettings, ...]) -> Preset:
    return Preset(preset.name, tuple(stages), preset.copied_from)
