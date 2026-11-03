"""The Classify tab's view: one model's prediction now, its checks, the last 2 minutes and its
scores, as frozen views built from a snapshot.

- ``sidebar.py``: the model summary, its state and the scoring rule.
- ``now.py``: the prediction now, the warm-up, or why the model can't run.
- ``checks.py``: the model checks, bad and kept channels, lag and backlog.
- ``strip.py``: the class strip and its geometry.
- ``scores.py``: tiles, the confusion table, the completed blocks and the behaviour.

To add a card: a view module here, a field of ``ClassifyView``, and a card widget in
``app/tabs/classify/``.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.classify.checks import ChecksView, checks_view
from fnirs_analyses.app.views.classify.now import NowView, now_view
from fnirs_analyses.app.views.classify.scores import ScoresView, scores_view
from fnirs_analyses.app.views.classify.sidebar import SidebarView, sidebar_view
from fnirs_analyses.app.views.classify.strip import StripView, strip_view
from fnirs_analyses.app.views.colors import class_colors
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.session.snapshot import Snapshot

TITLE = "Live classification"


@dataclass(frozen=True, slots=True)
class ClassifyView:
    """The Classify tab.

    - ``context``: ``"sub-01_task-motor_run-02_nirs.snirf at 215.0 s · model trained on study
      sub-01 task-motor run-01"``.
    - ``checks``, ``strip``, ``scores``: None without a model.
    """

    title: str
    context: str
    sidebar: SidebarView
    now: NowView
    checks: ChecksView | None
    strip: StripView | None
    scores: ScoresView | None


def classify_view(snapshot: Snapshot) -> ClassifyView:
    """Return the Classify tab for ``snapshot``."""
    model = snapshot.model
    newest = snapshot.stream.newest_time
    context = snapshot.source.name
    context += " · waiting for data" if newest is None else f" at {seconds(newest)}"
    if model is None:
        return ClassifyView(
            TITLE, context, sidebar_view(snapshot), now_view(snapshot, ()), None, None, None
        )
    trained_on = ", ".join(trained.recording.describe() for trained in model.info.training)
    if trained_on:
        context += f" · model trained on {trained_on}"
    colors = class_colors(model.info.classes, snapshot.settings.markers)
    return ClassifyView(
        title=TITLE,
        context=context,
        sidebar=sidebar_view(snapshot),
        now=now_view(snapshot, colors),
        checks=checks_view(snapshot, model),
        strip=strip_view(snapshot, model, colors),
        scores=scores_view(snapshot, model, colors),
    )
