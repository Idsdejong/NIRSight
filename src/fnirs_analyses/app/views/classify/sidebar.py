"""The Classify sidebar: the model combo, the model's summary, its state, when it predicts and
the scoring rule."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.session.snapshot import ModelState, ModelStatus, Snapshot

NO_MODEL = "No model loaded"
NO_MODEL_CHOICE = "None"
NOTE = (
    "One model at a time, from the dataset's derivatives/nirsight/models. Models are fitted "
    "outside the program for now."
)
SCORING_NOTE = "Markers are never model input."
PREDICT_CHOICES = ("During trials", "Always")
PREDICT_NOTES = (
    "Only while a trial's marker is in force, the windows the model was trained on; without "
    "markers, every window.",
    "Every window, also without an experiment running. Scores still count trials only.",
)
_STATES = {
    ModelState.RUNNING: "Running",
    ModelState.WARMING_UP: "Warming up",
    ModelState.WAITING: "Waiting for the baseline",
    ModelState.BETWEEN_TRIALS: "Between trials",
    ModelState.STOPPED: "Stopped",
}


@dataclass(frozen=True, slots=True)
class SidebarView:
    """The sidebar.

    - ``definitions``: classes (one line each), trained on (one recording and span per line),
      window, label delay, model, preset.
    - ``state``: ``"Running"``, ``"Warming up"``, ``"Waiting for the baseline"``,
      ``"Blocked: …"``, ``"Stopped"``; ``""`` without a model.
    - ``scoring``: how the expected class is found, or why scoring is off.
    - ``predict``: the selected index of ``PREDICT_CHOICES``, None without a model;
      ``predict_note`` what it means.
    """

    model_name: str
    definitions: tuple[Definition, ...]
    can_stop: bool
    state: str
    note: str
    scoring: str
    scoring_note: str
    predict: int | None = None
    predict_note: str = ""


def model_choices(names: Sequence[str], snapshot: Snapshot) -> tuple[tuple[str, ...], int]:
    """Return the model combo's items (None, then the dataset's models) and the one in use."""
    items = (NO_MODEL_CHOICE, *names)
    model = snapshot.model
    if model is None or model.state is ModelState.STOPPED:
        return items, 0
    name = Path(model.path).stem
    return items, items.index(name) if name in names else 0


def sidebar_view(snapshot: Snapshot) -> SidebarView:
    """Return the sidebar for ``snapshot``."""
    model = snapshot.model
    if model is None:
        scoring = "Scores need markers whose names are class labels."
        return SidebarView(NO_MODEL, (), False, "", NOTE, scoring, SCORING_NOTE)
    predict = 1 if model.predict_always else 0
    return SidebarView(
        model_name=model.info.name,
        definitions=_definitions(model),
        can_stop=model.state is not ModelState.STOPPED,
        state=_state(model),
        note=NOTE,
        scoring=_scoring(model),
        scoring_note=SCORING_NOTE,
        predict=predict,
        predict_note=PREDICT_NOTES[predict],
    )


def _definitions(model: ModelStatus) -> tuple[Definition, ...]:
    info = model.info
    classes = "\n".join(f"{name} ← " + ", ".join(labels) for name, labels in info.classes.classes)
    trained_on = "\n".join(trained.describe() for trained in info.training) or "–"
    window = info.window
    return (
        Definition("Classes", classes),
        Definition("Trained on", trained_on),
        Definition("Window", f"{window.window_seconds:g} s, step {window.step_seconds:g} s"),
        Definition("Label delay", f"{window.delay_seconds:g} s"),
        Definition("Algorithm", info.algorithm),
        Definition("Preset", info.preset.name),
    )


def _state(model: ModelStatus) -> str:
    if model.state is ModelState.BLOCKED:
        return f"Blocked: {model.blocked_reason}"
    return _STATES[model.state]


def _scoring(model: ModelStatus) -> str:
    if model.scoring_off is not None:
        return model.scoring_off
    return (
        "Uses the markers, named by the marker map. The expected class is the class whose labels "
        "include the name of the marker in force, and every score is timed from its onset."
    )
