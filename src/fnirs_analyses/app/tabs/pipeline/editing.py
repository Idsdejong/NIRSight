"""Preset editing for the Pipeline tab: the draft among the built-in and saved presets, and what
each action does (choose, edit, New, Rename, Delete, Revert, Save, Save as…, apply).

The draft starts as the session's view preset. Editing a built-in makes an unsaved copy; nothing
reaches the session until the draft is applied (``SetViewPreset``). Choosing another preset or
New asks before unsaved changes are dropped. The dialogs are module functions, so tests can
replace them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QInputDialog, QWidget

from fnirs_analyses.app.preset_files import suggested_path
from fnirs_analyses.app.saved_presets import SavedPresets
from fnirs_analyses.app.tabs.session.protocol_editing import confirm
from fnirs_analyses.app.views.pipeline.draft import (
    Edit,
    PresetDraft,
    apply_edit,
    built_in_draft,
    file_draft,
    new_draft,
    unique_name,
)
from fnirs_analyses.app.views.pipeline.sidebar import DRAFT_KEY, built_in_key, file_key
from fnirs_analyses.session.commands import Command, SetViewPreset
from fnirs_analyses.session.presets import BUILT_IN_PRESETS, Preset, copy_preset, rename_preset

PRESET_FILTER = "Presets (*.json)"


def ask_name(parent: QWidget, current: str) -> str:
    """Return the name the user types for the preset, starting from ``current``; ``""`` when
    cancelled."""
    name, accepted = QInputDialog.getText(parent, "Rename preset", "Name", text=current)
    return name if accepted else ""


def choose_preset_save(parent: QWidget, start: Path) -> str:
    """Return where the user saves a preset, suggesting ``start``; ``""`` when cancelled."""
    return QFileDialog.getSaveFileName(parent, "Save preset as", str(start), PRESET_FILTER)[0]


class PresetEditing:
    """The draft, the saved presets and the last file error; each action changes them, and
    ``apply`` sends the draft through ``submit``. ``parent`` owns the dialogs."""

    def __init__(
        self, submit: Callable[[Command], None], presets: SavedPresets, parent: QWidget
    ) -> None:
        self._submit = submit
        self._presets = presets
        self._parent = parent
        self._draft: PresetDraft | None = None
        self._error: tuple[str, str] | None = None

    @property
    def draft(self) -> PresetDraft | None:
        """Return the draft; None until ``follow`` was first called."""
        return self._draft

    @property
    def error(self) -> tuple[str, str] | None:
        """Return the label and text of the last refused action, or None."""
        return self._error

    @property
    def unsaved(self) -> bool:
        """Return whether the draft has changes no file has."""
        return self._draft is not None and self._draft.unsaved

    def follow(self, view_preset: Preset) -> None:
        """Start with the session's view preset, as the built-in or file that holds it."""
        if self._draft is None:
            self._draft = self._draft_of(view_preset)

    # actions

    def choose(self, key: str) -> bool:
        """Edit the preset of the sidebar entry ``key``; return False when nothing changed
        (cancelled, or a file that can't be read)."""
        if self._draft is None or key == DRAFT_KEY or not self._may_discard():
            return False
        for name, preset in BUILT_IN_PRESETS.items():
            if key == built_in_key(name):
                self._set(built_in_draft(preset))
                return True
        for file in self._presets.files:
            if key == file_key(file.path):
                file = self._presets.read(file.path)
                if file.preset is None:
                    self._error = ("Not used", file.error or "")
                    return False
                self._set(file_draft(file.preset, str(file.path)))
                return True
        return False

    def edit(self, edit: Edit) -> None:
        """Apply ``edit`` to the draft; a built-in becomes an unsaved copy first."""
        if self._draft is None:
            return
        try:
            self._draft = apply_edit(self._draft, edit, self._taken())
        except ValueError as error:
            self._error = ("Not changed", str(error))
            return
        self._error = None

    def new(self) -> None:
        """Start a new preset with only optical density and Beer–Lambert, not saved yet."""
        if self._may_discard():
            self._set(new_draft(self._taken()))

    def rename(self) -> None:
        """Ask for a new name; it must differ from every other preset's."""
        if self._draft is None or self._draft.built_in:
            return
        current = self._draft.preset.name
        name = ask_name(self._parent, current).strip()
        if not name or name == current:
            return
        if name in self._taken():
            self._error = ("Not renamed", f"A preset called {name} exists; choose another name")
            return
        self._error = None
        self._draft = replace(self._draft, preset=rename_preset(self._draft.preset, name))

    def delete(self) -> None:
        """Delete the draft's file after asking; the draft stays, not saved."""
        if self._draft is None or not self._draft.path:
            return
        path = Path(self._draft.path)
        text = f"Delete {path}? The preset stays open here, not saved."
        if not confirm(self._parent, "Delete preset", text, "Delete"):
            return
        try:
            self._presets.delete(path)
        except OSError as error:
            self._error = ("Not deleted", f"{path}: {error}")
            return
        self._error = None
        self._draft = replace(self._draft, path="", saved=None)

    def revert(self) -> None:
        """Go back to the draft's saved version."""
        if self._draft is None or self._draft.saved is None:
            return
        self._error = None
        self._draft = replace(self._draft, preset=self._draft.saved, problems=())

    def save(self) -> None:
        """Write the draft to its file."""
        if self._draft is not None and self._draft.path:
            self._write(self._draft.preset, Path(self._draft.path))

    def save_as(self) -> None:
        """Ask where to save the draft, suggesting a free name in the presets folder, and write it
        there; the draft moves to that file. A built-in is saved as a copy."""
        if self._draft is None:
            return
        preset = self._draft.preset
        if self._draft.built_in:
            preset = copy_preset(preset, unique_name(f"{preset.name} copy", self._taken()))
        path = choose_preset_save(self._parent, suggested_path(self._presets.folder, preset.name))
        if path:
            self._write(preset, Path(path))

    def apply(self) -> None:
        """Process the views with the draft (``SetViewPreset``); it recomputes the history."""
        if self._draft is not None:
            self._submit(SetViewPreset(self._draft.preset))

    # helpers

    def _set(self, draft: PresetDraft) -> None:
        self._error = None
        self._draft = draft

    def _write(self, preset: Preset, path: Path) -> None:
        try:
            self._presets.save(preset, path)
        except OSError as error:
            self._error = ("Not saved", f"{path}: {error}")
            return
        self._set(file_draft(preset, str(path)))

    def _draft_of(self, preset: Preset) -> PresetDraft:
        for built_in in BUILT_IN_PRESETS.values():
            if built_in == preset:
                return built_in_draft(preset)
        for file in self._presets.files:
            if file.preset == preset:
                return file_draft(preset, str(file.path))
        return PresetDraft(preset)

    def _taken(self) -> set[str]:
        """Return the names of the built-ins and of the other saved presets."""
        own = None if self._draft is None else self._draft.path
        return set(BUILT_IN_PRESETS) | {
            file.preset.name
            for file in self._presets.files
            if file.preset is not None and str(file.path) != own
        }

    def _may_discard(self) -> bool:
        if not self.unsaved:
            return True
        text = f"Discard the unsaved changes to preset {self._draft.preset.name}?"
        return confirm(self._parent, "Unsaved changes", text, "Discard")
