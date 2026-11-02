"""The preset being edited in the Pipeline tab: a draft of the session's view preset, and the edits.

Nothing reaches the session until the draft is applied. The first edit of a built-in preset names
the result after it ("TS-inspired (edited)"). A parameter typed wrong keeps its text and problem,
and the preset keeps its last valid value.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from fnirs_analyses.session.presets import (
    BUILT_IN_PRESETS,
    ParamSpec,
    Preset,
    insert_stage,
    move_stage,
    param_specs,
    remove_stage,
    set_enabled,
    set_method,
    set_param,
)


@dataclass(frozen=True, slots=True)
class FieldProblem:
    """A parameter typed wrong: stage ``index``, parameter ``name``, the text and the problem."""

    index: int
    name: str
    text: str
    problem: str


@dataclass(frozen=True, slots=True)
class PresetDraft:
    """The preset being edited and its parameters typed wrong (``problems``)."""

    preset: Preset
    problems: tuple[FieldProblem, ...] = ()


# edits


@dataclass(frozen=True, slots=True)
class AddStage:
    """Add a stage of ``kind`` at the end, with its standard method."""

    kind: str


@dataclass(frozen=True, slots=True)
class RemoveStage:
    """Remove stage ``index``."""

    index: int


@dataclass(frozen=True, slots=True)
class MoveStage:
    """Move stage ``index`` to index ``to``."""

    index: int
    to: int


@dataclass(frozen=True, slots=True)
class SetEnabled:
    """Turn stage ``index`` on or off."""

    index: int
    enabled: bool


@dataclass(frozen=True, slots=True)
class SetMethod:
    """Compute stage ``index`` with ``method``."""

    index: int
    method: str


@dataclass(frozen=True, slots=True)
class SetParam:
    """Set parameter ``name`` of stage ``index``: text for numbers and per-wavelength values, the
    choice for a choice, the state for a checkbox."""

    index: int
    name: str
    value: str | bool


Edit = AddStage | RemoveStage | MoveStage | SetEnabled | SetMethod | SetParam


def apply_edit(draft: PresetDraft, edit: Edit) -> PresetDraft:
    """Return ``draft`` after ``edit``.

    A built-in preset whose stages change is renamed "<name> (edited)". A parameter that fails its
    check becomes a field problem; any other edit the preset can't take raises ``ValueError``.
    """
    edited = _apply(draft, edit)
    original = draft.preset
    if original in BUILT_IN_PRESETS.values() and edited.preset.stages != original.stages:
        renamed = replace(edited.preset, name=f"{original.name} (edited)")
        edited = replace(edited, preset=renamed)
    return edited


def _apply(draft: PresetDraft, edit: Edit) -> PresetDraft:
    preset = draft.preset
    match edit:
        case AddStage(kind=kind):
            return _structural(draft, insert_stage(preset, len(preset.stages), kind))
        case RemoveStage(index=index):
            return _structural(draft, remove_stage(preset, index))
        case MoveStage(index=index, to=to):
            return _structural(draft, move_stage(preset, index, to))
        case SetEnabled(index=index, enabled=enabled):
            return replace(draft, preset=set_enabled(preset, index, enabled))
        case SetMethod(index=index, method=method):
            return _without_problems(
                replace(draft, preset=set_method(preset, index, method)), index
            )
        case SetParam():
            return _set_param(draft, edit)
    raise ValueError(f"Unknown edit {edit!r}")


def _set_param(draft: PresetDraft, edit: SetParam) -> PresetDraft:
    settings = draft.preset.stages[edit.index]
    spec = next(
        (spec for spec in param_specs(type(settings.params)) if spec.name == edit.name), None
    )
    if spec is None:
        raise ValueError(f"{settings.label} has no parameter {edit.name!r}")
    others = tuple(
        problem
        for problem in draft.problems
        if (problem.index, problem.name) != (edit.index, edit.name)
    )
    try:
        preset = set_param(draft.preset, edit.index, edit.name, parse_param(spec, edit.value))
    except ValueError as error:
        problem = FieldProblem(edit.index, edit.name, str(edit.value), str(error))
        return replace(draft, problems=(*others, problem))
    return replace(draft, preset=preset, problems=others)


def _structural(draft: PresetDraft, preset: Preset) -> PresetDraft:
    """Return the draft with ``preset``; the problems' indices no longer hold, so they go."""
    return replace(draft, preset=preset, problems=())


def _without_problems(draft: PresetDraft, index: int) -> PresetDraft:
    return replace(
        draft, problems=tuple(problem for problem in draft.problems if problem.index != index)
    )


# parameter text


def parse_param(spec: ParamSpec, value: str | bool) -> object:
    """Return the value typed for ``spec``; raise ``ValueError`` saying how to write it."""
    match spec.kind:
        case "boolean":
            return bool(value)
        case "choice":
            return value
        case "number":
            return _number(str(value), "Use a number, e.g. 0.4")
        case "whole":
            try:
                return int(str(value).strip())
            except ValueError:
                raise ValueError("Use a whole number, e.g. 2") from None
        case "per_wavelength":
            return _per_wavelength(str(value))
    raise ValueError(f"Unknown parameter kind {spec.kind!r}")


def format_param(spec: ParamSpec, value: object) -> str:
    """Return a parameter's value as the editor shows it: ``"0.4"``, ``"2"``, ``"760: 6, 850: 6"``;
    ``""`` for a boolean or a choice."""
    match spec.kind:
        case "number":
            return f"{value:.12g}"
        case "whole":
            return str(value)
        case "per_wavelength":
            return ", ".join(f"{nm:g}: {number:.12g}" for nm, number in value)
    return ""


_PER_WAVELENGTH_HINT = "Use wavelength: value pairs, e.g. 760: 6, 850: 6"


def _number(text: str, hint: str) -> float:
    try:
        number = float(text.strip())
    except ValueError:
        raise ValueError(hint) from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(hint)
    return number


def _per_wavelength(text: str) -> tuple[tuple[float, float], ...]:
    pairs = []
    for item in text.split(","):
        parts = item.split(":")
        if len(parts) != 2:
            raise ValueError(_PER_WAVELENGTH_HINT)
        pairs.append(
            (_number(parts[0], _PER_WAVELENGTH_HINT), _number(parts[1], _PER_WAVELENGTH_HINT))
        )
    return tuple(pairs)
