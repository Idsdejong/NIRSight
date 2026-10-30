"""The Pipeline tab's sidebar: the built-in and saved presets, the draft among them, and what
Rename, Delete and "Use as view preset" may do."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.app.preset_files import PresetFile
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.app.views.pipeline.draft import PresetDraft
from fnirs_analyses.session.presets import BUILT_IN_PRESETS, Preset, Status
from fnirs_analyses.session.snapshot import Snapshot

BUILT_IN_GROUP = "Built in · read-only"
DRAFT_KEY = "draft"


def built_in_key(name: str) -> str:
    """Return the entry key of a built-in preset."""
    return f"built-in:{name}"


def file_key(path: str | Path) -> str:
    """Return the entry key of a preset file."""
    return f"file:{path}"


@dataclass(frozen=True, slots=True)
class PresetEntry:
    """A preset in the list: its key (``built_in_key``, ``file_key`` or ``DRAFT_KEY``), name,
    a muted detail (``"3 stages · view preset"``, a second line for where a copy came from),
    whether it is the draft and its tooltip."""

    key: str
    name: str
    detail: str
    selected: bool
    tooltip: str = ""


@dataclass(frozen=True, slots=True)
class SidebarView:
    """The preset list in two groups, the actions on the selected preset and a note."""

    built_in: tuple[PresetEntry, ...]
    saved_group: str
    saved: tuple[PresetEntry, ...]
    can_rename: bool
    can_delete: bool
    can_use: bool
    note: str


def sidebar_view(
    snapshot: Snapshot, draft: PresetDraft, files: Sequence[PresetFile], folder: Path
) -> SidebarView:
    """Return the sidebar for ``draft`` among the built-ins and the preset ``files``.

    The draft shows in place of the preset it was made from; a preset not saved yet is listed
    under the saved ones.
    """
    view_preset = snapshot.settings.view_preset
    built_in = tuple(
        PresetEntry(
            built_in_key(name),
            name,
            _detail(preset, view_preset),
            draft.built_in and draft.preset.name == name,
        )
        for name, preset in BUILT_IN_PRESETS.items()
    )
    saved = []
    for file in files:
        selected = not draft.built_in and draft.path == str(file.path)
        if selected:
            saved.append(_draft_entry(draft, file_key(file.path), view_preset))
        elif file.preset is None:
            saved.append(
                PresetEntry(file_key(file.path), file.path.name, "Can't be read", False, file.error)
            )
        else:
            saved.append(
                PresetEntry(
                    file_key(file.path),
                    file.preset.name,
                    _detail(file.preset, view_preset),
                    False,
                    str(file.path),
                )
            )
    if not draft.built_in and not draft.path:
        saved.append(_draft_entry(draft, DRAFT_KEY, view_preset))
    history = snapshot.stream.newest_time
    return SidebarView(
        built_in=built_in,
        saved_group=f"Saved · {folder.name}/*.json",
        saved=tuple(saved),
        can_rename=not draft.built_in,
        can_delete=bool(draft.path),
        can_use=not draft.unsaved and draft.preset != view_preset,
        note=(
            f"Editing a built-in preset makes a copy. Saved presets are the JSON files in "
            f"{folder.name}/. Applying a preset recomputes the whole history"
            f"{'' if history is None else f' ({seconds(history)})'} as a live run with it "
            "would have."
        ),
    )


def summary(preset: Preset) -> str:
    """Return ``"3 stages"``, with the enabled stages whose method isn't verified or standard:
    ``"4 stages · 1 unverified"``."""
    parts = [f"{len(preset.stages)} stage{'' if len(preset.stages) == 1 else 's'}"]
    statuses = [stage.method_info.status for stage in preset.stages if stage.enabled]
    for status in (Status.UNVERIFIED, Status.PLACEHOLDER):
        count = statuses.count(status)
        if count:
            parts.append(f"{count} {status.value}")
    return " · ".join(parts)


def _detail(preset: Preset, view_preset: Preset) -> str:
    return summary(preset) + (" · view preset" if preset == view_preset else "")


def _draft_entry(draft: PresetDraft, key: str, view_preset: Preset) -> PresetEntry:
    detail = _detail(draft.preset, view_preset)
    if not draft.path:
        detail += " · not saved"
    elif draft.unsaved:
        detail += " · unsaved edits"
    if draft.preset.copied_from is not None:
        detail = f"Copied from {draft.preset.copied_from}\n{detail}"
    return PresetEntry(key, draft.preset.name, detail, True, draft.path)
