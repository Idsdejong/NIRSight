"""Preset files for the Pipeline tab and the header: the ``*.json`` files of a folder, read, saved
and deleted without Qt.

A file that can't be read keeps its error, so the tab can list it and say why. Saving and deleting
pass ``OSError`` on, for the tab to show. Presets are small, so this runs on the GUI thread.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.app import protocol_files
from fnirs_analyses.session.presets import Preset, load_preset, save_preset


@dataclass(frozen=True, slots=True)
class PresetFile:
    """A preset file: the preset in it, or why it can't be read (``preset`` None)."""

    path: Path
    preset: Preset | None
    error: str | None


def read_preset(path: Path) -> PresetFile:
    """Return the preset in ``path``, or the error that reading it raised."""
    try:
        return PresetFile(path, load_preset(path), None)
    except (OSError, ValueError) as error:
        return PresetFile(path, None, str(error))


def find_presets(folder: Path) -> tuple[PresetFile, ...]:
    """Return the ``*.json`` files in ``folder``, sorted by name, each read; none for a folder
    that doesn't exist."""
    if not folder.is_dir():
        return ()
    return tuple(read_preset(path) for path in sorted(folder.glob("*.json")))


def save_preset_file(preset: Preset, path: Path) -> PresetFile:
    """Write ``preset`` to ``path`` (its folder is made if needed) and return the file as read
    back; raise ``OSError`` when it can't be written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    save_preset(preset, path)
    return read_preset(path)


def delete_preset_file(path: Path) -> None:
    """Delete the preset file at ``path``; raise ``OSError`` when it can't be deleted."""
    path.unlink()


def suggested_path(folder: Path, name: str) -> Path:
    """Return a free ``.json`` path in ``folder`` named after ``name``, as for protocols
    (``"preset"`` when no words are left)."""
    return protocol_files.suggested_path(folder, name, fallback="preset")
