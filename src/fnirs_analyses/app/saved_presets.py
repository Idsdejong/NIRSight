"""The app's saved presets: the preset files of one folder, shared by the header's view preset
combo and the Pipeline tab; they never go to the session engine."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from fnirs_analyses.app.preset_files import (
    PresetFile,
    delete_preset_file,
    find_presets,
    read_preset,
    save_preset_file,
)
from fnirs_analyses.session.presets import Preset


class SavedPresets(QObject):
    """The preset files of ``folder``, read when made and on ``reload``; emits ``changed`` when
    the files change."""

    changed = Signal()

    def __init__(self, folder: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._folder = folder
        self._files = find_presets(folder)

    @property
    def folder(self) -> Path:
        """Return the folder the files are in."""
        return self._folder

    @property
    def files(self) -> tuple[PresetFile, ...]:
        """Return the files, sorted by name; one that can't be read keeps its error."""
        return self._files

    @property
    def presets(self) -> tuple[Preset, ...]:
        """Return the presets of the files that can be read, in file order."""
        return tuple(file.preset for file in self._files if file.preset is not None)

    def file(self, path: Path) -> PresetFile | None:
        """Return the file at ``path``, or None when it isn't listed."""
        return next((file for file in self._files if file.path == path), None)

    def reload(self) -> None:
        """Read the folder again."""
        self._set(find_presets(self._folder))

    def read(self, path: Path) -> PresetFile:
        """Read ``path`` again (it may be outside the folder) and list it; return it."""
        file = read_preset(path)
        self._set(_with_file(self._files, file))
        return file

    def save(self, preset: Preset, path: Path) -> PresetFile:
        """Write ``preset`` to ``path`` and list the file; raise ``OSError`` when it can't be
        written."""
        file = save_preset_file(preset, path)
        self._set(_with_file(self._files, file))
        return file

    def delete(self, path: Path) -> None:
        """Delete the file at ``path``; raise ``OSError`` when it can't be deleted."""
        delete_preset_file(path)
        self._set(tuple(file for file in self._files if file.path != path))

    def _set(self, files: tuple[PresetFile, ...]) -> None:
        if files != self._files:
            self._files = files
            self.changed.emit()


def _with_file(files: tuple[PresetFile, ...], file: PresetFile) -> tuple[PresetFile, ...]:
    """Return ``files`` with ``file`` in place of the one with its path, or added and sorted."""
    others = tuple(other for other in files if other.path != file.path)
    return tuple(sorted((*others, file), key=lambda each: each.path.name))
