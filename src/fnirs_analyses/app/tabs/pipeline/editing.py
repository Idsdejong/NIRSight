"""Preset editing for the Pipeline tab: the draft of the session's view preset and what each action
does (start from a built-in, edit, Revert, apply).

The draft starts as the session's view preset; nothing reaches the session until it is applied
(``SetViewPreset``).
"""

from __future__ import annotations

from collections.abc import Callable

from fnirs_analyses.app.views.pipeline.draft import Edit, PresetDraft, apply_edit
from fnirs_analyses.session.commands import Command, SetViewPreset
from fnirs_analyses.session.presets import BUILT_IN_PRESETS, Preset


class PresetEditing:
    """The draft and the last refused edit; each action changes them, and ``apply`` sends the
    draft through ``submit``."""

    def __init__(self, submit: Callable[[Command], None]) -> None:
        self._submit = submit
        self._view_preset: Preset | None = None
        self._draft: PresetDraft | None = None
        self._error: tuple[str, str] | None = None

    @property
    def draft(self) -> PresetDraft | None:
        """Return the draft; None until ``follow`` was first called."""
        return self._draft

    @property
    def error(self) -> tuple[str, str] | None:
        """Return the label and text of the last refused edit, or None."""
        return self._error

    def follow(self, view_preset: Preset) -> None:
        """Remember the session's view preset; the first one starts the draft."""
        self._view_preset = view_preset
        if self._draft is None:
            self._draft = PresetDraft(view_preset)

    # actions

    def start_from(self, name: str) -> None:
        """Replace the draft with the built-in preset ``name``."""
        if self._draft is not None and name in BUILT_IN_PRESETS:
            self._set(PresetDraft(BUILT_IN_PRESETS[name]))

    def edit(self, edit: Edit) -> None:
        """Apply ``edit`` to the draft."""
        if self._draft is None:
            return
        try:
            self._draft = apply_edit(self._draft, edit)
        except ValueError as error:
            self._error = ("Not changed", str(error))
            return
        self._error = None

    def revert(self) -> None:
        """Go back to the session's view preset."""
        if self._view_preset is not None:
            self._set(PresetDraft(self._view_preset))

    def apply(self) -> None:
        """Process the views with the draft (``SetViewPreset``); it recomputes the history."""
        if self._draft is not None:
            self._submit(SetViewPreset(self._draft.preset))

    def _set(self, draft: PresetDraft) -> None:
        self._error = None
        self._draft = draft
