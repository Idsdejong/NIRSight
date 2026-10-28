"""The Classify sidebar: the bundle's summary, its state and the scoring rule."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.formatting import trigger_text
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.session.snapshot import ModelState, ModelStatus, Snapshot

NO_BUNDLE = "No bundle loaded"
NOTE = "One model at a time. Load another bundle to switch task. Bundles are trained in Python."
SCORING_NOTE = "Triggers are never model input."
_STATES = {
    ModelState.RUNNING: "Running",
    ModelState.WARMING_UP: "Warming up",
    ModelState.WAITING: "Waiting for the baseline",
    ModelState.STOPPED: "Stopped",
}


@dataclass(frozen=True, slots=True)
class SidebarView:
    """The sidebar.

    - ``definitions``: classes (one line each), trained on, window, label delay, model, preset.
    - ``state``: ``"Running"``, ``"Warming up"``, ``"Waiting for the baseline"``,
      ``"Blocked: …"``, ``"Stopped"``; ``""`` without a model.
    - ``scoring``: how the expected class is found, or why scoring is off.
    """

    bundle_name: str
    definitions: tuple[Definition, ...]
    can_stop: bool
    state: str
    note: str
    scoring: str
    scoring_note: str


def sidebar_view(snapshot: Snapshot) -> SidebarView:
    """Return the sidebar for ``snapshot``."""
    model = snapshot.model
    if model is None:
        scoring = "Scores need triggers and a protocol; the bundle gives the label delay."
        return SidebarView(NO_BUNDLE, (), False, "", NOTE, scoring, SCORING_NOTE)
    protocol = snapshot.settings.protocol
    return SidebarView(
        bundle_name=model.bundle.name,
        definitions=_definitions(model, protocol),
        can_stop=model.state is not ModelState.STOPPED,
        state=_state(model),
        note=NOTE,
        scoring=_scoring(model, protocol),
        scoring_note=SCORING_NOTE,
    )


def _definitions(model: ModelStatus, protocol: Protocol | None) -> tuple[Definition, ...]:
    info = model.bundle
    classes = "\n".join(
        f"{task_class.name} ← " + ", ".join(trigger_text(v, protocol) for v in task_class.values)
        for task_class in info.classes.classes
    )
    trained_on = ", ".join(file.name for file in info.training_files) or "–"
    window = info.window
    return (
        Definition("Classes", classes),
        Definition("Trained on", trained_on),
        Definition("Window", f"{window.window_seconds:g} s, step {window.step_seconds:g} s"),
        Definition("Label delay", f"{window.delay_seconds:g} s"),
        Definition("Model", info.model_kind),
        Definition("Preset", info.preset.name),
    )


def _state(model: ModelStatus) -> str:
    if model.state is ModelState.BLOCKED:
        return f"Blocked: {model.blocked_reason}"
    return _STATES[model.state]


def _scoring(model: ModelStatus, protocol: Protocol | None) -> str:
    if model.scoring_off is not None or protocol is None:
        return model.scoring_off or "Add a protocol in Session to score"
    delay = model.bundle.window.delay_seconds
    return (
        f"Uses the triggers and protocol {protocol.name}. The expected class is the class whose "
        f"labels include the protocol label {delay:g} s earlier (the label delay)."
    )
