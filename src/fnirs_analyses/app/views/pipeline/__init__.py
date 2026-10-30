"""The Pipeline tab's view: the preset list, the draft's stage cards, its frequency response and
the actions. A module per part: ``draft`` (the preset being edited and the edits), ``sidebar``,
``stages`` and ``response``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.app.preset_files import PresetFile
from fnirs_analyses.app.views.common import Status, StatusLineView
from fnirs_analyses.app.views.pipeline.draft import PresetDraft
from fnirs_analyses.app.views.pipeline.response import ResponseView, response_view
from fnirs_analyses.app.views.pipeline.sidebar import SidebarView, sidebar_view
from fnirs_analyses.app.views.pipeline.stages import (
    AddChoice,
    StageCardView,
    add_choices,
    stage_cards,
)
from fnirs_analyses.session.snapshot import Snapshot

CONTEXT = "stages run top to bottom · each stage picks a method"


@dataclass(frozen=True, slots=True)
class ActionsView:
    """The footer: the draft's state and which of Revert, Save and "Apply and recompute" may be
    used (Save as… always may); ``apply_tip`` says why Apply can't be."""

    state: StatusLineView
    can_revert: bool
    can_save: bool
    can_apply: bool
    apply_tip: str


@dataclass(frozen=True, slots=True, eq=False)
class PipelineView:
    """The whole tab; ``error`` is the last failed file action (``"Not saved"``), if any."""

    sidebar: SidebarView
    title: str
    context: str
    cards: tuple[StageCardView, ...]
    add: tuple[AddChoice, ...]
    response: ResponseView
    actions: ActionsView
    error: StatusLineView | None


def pipeline_view(
    snapshot: Snapshot,
    draft: PresetDraft,
    files: Sequence[PresetFile],
    folder: Path,
    error: tuple[str, str] | None = None,
) -> PipelineView:
    """Return the tab for ``draft`` among the saved preset ``files`` of ``folder``; ``error`` is
    the label and text of the last failed file action."""
    return PipelineView(
        sidebar=sidebar_view(snapshot, draft, files, folder),
        title=draft.preset.name,
        context=CONTEXT,
        cards=stage_cards(snapshot, draft),
        add=add_choices(draft),
        response=response_view(snapshot, draft),
        actions=actions_view(snapshot, draft),
        error=None if error is None else StatusLineView(Status.BAD, *error),
    )


def actions_view(snapshot: Snapshot, draft: PresetDraft) -> ActionsView:
    """Return the footer for ``draft``, against the session's view preset."""
    applied = draft.preset == snapshot.settings.view_preset
    missing = draft.preset.unimplemented()
    if missing:
        apply_tip = f"Can't apply: {', '.join(missing)} not written yet"
    elif applied:
        apply_tip = "This is the view preset"
    else:
        apply_tip = "Process the views with this preset and recompute the history"
    return ActionsView(
        state=_state(draft, applied),
        can_revert=draft.unsaved and draft.saved is not None,
        can_save=bool(draft.path) and draft.unsaved,
        can_apply=not applied and not missing,
        apply_tip=apply_tip,
    )


def _state(draft: PresetDraft, applied: bool) -> StatusLineView:
    if draft.built_in:
        saved = "Built in"
    elif not draft.path:
        saved = "Not saved"
    elif draft.unsaved:
        saved = "Unsaved changes"
    else:
        saved = "Saved"
    use = "the view preset" if applied else "not applied"
    if draft.problems:
        count = len(draft.problems)
        problems = f"{count} field{'' if count == 1 else 's'} not used"
        return StatusLineView(Status.WARNING, problems, f"{saved} · {use}")
    return StatusLineView(None, saved, use)
