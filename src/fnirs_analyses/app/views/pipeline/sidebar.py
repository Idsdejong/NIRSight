"""The Pipeline tab's sidebar: the built-in presets a draft can start from, and a note."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.app.views.pipeline.draft import PresetDraft
from fnirs_analyses.session.presets import BUILT_IN_PRESETS, Preset, Status
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class PresetEntry:
    """A built-in preset to start from: its name, a muted detail (``"3 stages · view preset"``)
    and whether the draft is it."""

    name: str
    detail: str
    selected: bool


@dataclass(frozen=True, slots=True)
class SidebarView:
    """The built-in presets and a note."""

    start_from: tuple[PresetEntry, ...]
    note: str


def sidebar_view(snapshot: Snapshot, draft: PresetDraft) -> SidebarView:
    """Return the sidebar for ``draft``."""
    view_preset = snapshot.settings.view_preset
    start_from = tuple(
        PresetEntry(
            name,
            summary(preset) + (" · view preset" if preset == view_preset else ""),
            draft.preset == preset,
        )
        for name, preset in BUILT_IN_PRESETS.items()
    )
    history = snapshot.stream.newest_time
    return SidebarView(
        start_from=start_from,
        note=(
            "Starting from a built-in preset replaces the draft. Applying the draft recomputes "
            f"the whole history{'' if history is None else f' ({seconds(history)})'} as a live "
            "run with it would have."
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
