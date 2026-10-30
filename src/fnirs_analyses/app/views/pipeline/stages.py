"""The Pipeline tab's stage cards: per stage its kind, method, status, assumed parts and
parameters, and what may be done with it; then the kinds "+ Add stage" offers."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status as LineStatus
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.app.views.pipeline.draft import PresetDraft, format_param
from fnirs_analyses.session.presets import (
    STAGES,
    StageSettings,
    Status,
    can_move,
    domain_at,
    insertable_kinds,
    param_specs,
)
from fnirs_analyses.session.snapshot import Snapshot

DOMAIN_NAMES = {"raw": "raw intensities", "od": "OD", "hb": "Hb"}
STATUS_LEVELS: dict[Status, LineStatus | None] = {
    Status.STANDARD: None,
    Status.VERIFIED: LineStatus.GOOD,
    Status.UNVERIFIED: LineStatus.WARNING,
    Status.PLACEHOLDER: LineStatus.BAD,
}
STATUS_TIPS = {
    Status.STANDARD: "Our textbook definition",
    Status.VERIFIED: "Equals a reference export in a test",
    Status.UNVERIFIED: "Written from the method rules; no reference export compared yet",
    Status.PLACEHOLDER: "Not written yet; a preset with it can't be applied",
}


@dataclass(frozen=True, slots=True)
class ParamView:
    """A parameter's field.

    - ``label``: with its unit, ``"Low-pass cutoff (Hz)"``.
    - ``kind``: ``number``, ``whole``, ``boolean``, ``choice`` or ``per_wavelength``.
    - ``text``: the value as typed, for the text kinds; ``checked`` for a boolean; ``choices``
      and ``choice_index`` for a choice.
    - ``problem``: why the typed text isn't used; ``""`` when it is.
    """

    name: str
    label: str
    kind: str
    text: str
    checked: bool
    choices: tuple[str, ...]
    choice_index: int
    help: str
    problem: str = ""


@dataclass(frozen=True, slots=True)
class StageCardView:
    """One stage.

    - ``flow``: what it takes and gives, ``"raw intensities → OD"`` or ``"on Hb"``.
    - ``methods``: the method names; ``method_labels`` as shown; ``method_index`` the stage's.
    - ``status``: ``"verified"``, with ``status_level`` for its icon and ``status_tip``.
    - ``assumed``: the method's parts not checked against the reference.
    - ``note``: about the stage's data (the baseline for optical density); ``""`` for none.
    """

    index: int
    kind: str
    title: str
    flow: str
    enabled: bool
    can_disable: bool
    methods: tuple[str, ...]
    method_labels: tuple[str, ...]
    method_index: int
    status: str
    status_level: LineStatus | None
    status_tip: str
    assumed: tuple[str, ...]
    params: tuple[ParamView, ...]
    note: str
    can_move_up: bool
    can_move_down: bool
    can_remove: bool

    @property
    def layout(self) -> tuple[object, ...]:
        """Return what the card's widgets depend on: the kind, the methods and the fields."""
        return (
            self.kind,
            self.methods,
            tuple((param.name, param.kind, param.choices) for param in self.params),
        )


@dataclass(frozen=True, slots=True)
class AddChoice:
    """A kind "+ Add stage" offers: its name and label."""

    kind: str
    label: str


def stage_cards(snapshot: Snapshot, draft: PresetDraft) -> tuple[StageCardView, ...]:
    """Return a card per stage of the draft, in order."""
    preset = draft.preset
    return tuple(
        _card(snapshot, draft, index, settings) for index, settings in enumerate(preset.stages)
    )


def add_choices(draft: PresetDraft) -> tuple[AddChoice, ...]:
    """Return the kinds a stage added at the end may be."""
    preset = draft.preset
    return tuple(
        AddChoice(kind, STAGES[kind].label) for kind in insertable_kinds(preset, len(preset.stages))
    )


def _card(
    snapshot: Snapshot, draft: PresetDraft, index: int, settings: StageSettings
) -> StageCardView:
    preset = draft.preset
    kind = settings.stage_kind
    method = settings.method_info
    domain = domain_at(preset, index)
    converts = kind.converts_to is not None
    flow = (
        f"{DOMAIN_NAMES[domain]} → {DOMAIN_NAMES[kind.converts_to]}"
        if converts
        else f"on {DOMAIN_NAMES[domain]}"
    )
    return StageCardView(
        index=index,
        kind=settings.kind,
        title=kind.label,
        flow=flow,
        enabled=settings.enabled,
        can_disable=not converts,
        methods=tuple(kind.methods),
        method_labels=tuple(each.label for each in kind.methods.values()),
        method_index=list(kind.methods).index(settings.method),
        status=method.status.value,
        status_level=STATUS_LEVELS[method.status],
        status_tip=f"{STATUS_TIPS[method.status]}. Source: {method.source}",
        assumed=method.assumed,
        params=_params(draft, index, settings),
        note=_baseline_note(snapshot) if settings.kind == "optical_density" else "",
        can_move_up=index > 0 and can_move(preset, index, index - 1),
        can_move_down=index + 1 < len(preset.stages) and can_move(preset, index, index + 1),
        can_remove=not converts,
    )


def _params(draft: PresetDraft, index: int, settings: StageSettings) -> tuple[ParamView, ...]:
    problems = {problem.name: problem for problem in draft.problems if problem.index == index}
    views = []
    for spec in param_specs(type(settings.params)):
        value = getattr(settings.params, spec.name)
        problem = problems.get(spec.name)
        views.append(
            ParamView(
                name=spec.name,
                label=f"{spec.label} ({spec.unit})" if spec.unit else spec.label,
                kind=spec.kind,
                text=format_param(spec, value) if problem is None else problem.text,
                checked=value is True,
                choices=spec.choices,
                choice_index=spec.choices.index(value) if spec.kind == "choice" else -1,
                help=spec.help,
                problem="" if problem is None else problem.problem,
            )
        )
    return tuple(views)


def _baseline_note(snapshot: Snapshot) -> str:
    window = snapshot.baseline.window
    if window is None:
        return "The baseline is set in Session; its bounds aren't known yet."
    return f"The baseline is set in Session: {seconds(window.start)} to {seconds(window.end)}."
