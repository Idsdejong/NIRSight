"""Montage file listing and errors, independent of Qt."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.core.montage import Montage, load_montage


@dataclass(frozen=True, slots=True)
class MontageFile:
    """A file's montage, or the error that prevents its use."""

    path: Path
    montage: Montage | None
    error: str | None


def read_montage_file(path: Path) -> MontageFile:
    """Read a montage, retaining a useful error for a broken file."""
    try:
        return MontageFile(path, load_montage(path), None)
    except (OSError, ValueError) as error:
        return MontageFile(path, None, str(error))


def find_montages(folder: Path) -> tuple[MontageFile, ...]:
    """Return sorted JSON files and their contents, or none for a missing folder."""
    if not folder.is_dir():
        return ()
    return tuple(read_montage_file(path) for path in sorted(folder.glob("*.json")))
