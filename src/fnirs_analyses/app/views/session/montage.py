"""Montage file choices and channel-name match counts for Session."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from fnirs_analyses.app.montage_files import MontageFile
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class MontageChoice:
    """One combo entry: a file, None, a montage in use, or Other file."""

    label: str
    file: MontageFile | None = None
    montage: Montage | None = None
    other: bool = False


@dataclass(frozen=True, slots=True)
class MontageView:
    """The montage's origin, available choices, match count and note."""

    text: str
    note: str
    from_source: bool
    choices: tuple[MontageChoice, ...]
    selected: int
    match: str
    status: Status | None
    error: str | None = None


def montage_view(
    snapshot: Snapshot, files: Sequence[MontageFile] = (), error: str | None = None
) -> MontageView:
    """Return source positions, or file choices with the count of covered channel names."""
    source = snapshot.source
    own = source.montage is not None
    montage = source.montage if own else snapshot.settings.montage
    choices = [MontageChoice("None")]
    choices.extend(
        MontageChoice(f.path.name if f.montage is None else f.montage.name, f, f.montage)
        for f in files
    )
    selected = next(
        (
            k
            for k, c in enumerate(choices)
            if c.montage == montage and (c.file is None or c.file.error is None)
        ),
        None,
    )
    if selected is None:
        choices.append(MontageChoice(f"{montage.name} · in use", montage=montage))
        selected = len(choices) - 1
    choices.append(MontageChoice("Other file…", other=True))
    names = pairs(source.channels)
    matched = 0 if montage is None else len(names) - len(montage.missing(names))
    match = f"{matched} of {len(names)} channel names match"
    return MontageView(
        "From the file"
        if own
        else "None: this source has no optode positions"
        if montage is None
        else f"Montage {montage.name}",
        "A montage file is only needed when the source has no positions."
        if own
        else "Positions come from a montage file and are matched by channel name. "
        "A change recomputes Hb and checks the model again.",
        own,
        tuple(choices),
        selected,
        match,
        Status.WARNING if matched < len(names) else None,
        error,
    )
