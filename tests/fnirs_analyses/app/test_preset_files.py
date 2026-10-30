"""Tests for app/preset_files.py: the folder's presets, sorted, with broken files kept; saving,
deleting and the suggested path."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.app.preset_files import (
    PresetFile,
    delete_preset_file,
    find_presets,
    read_preset,
    save_preset_file,
    suggested_path,
)
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, save_preset


def test_the_presets_are_sorted_by_file_name(tmp_path: Path) -> None:
    save_preset(TS_INSPIRED, tmp_path / "b.json")
    save_preset(REFERENCE, tmp_path / "a.json")
    (tmp_path / "notes.txt").write_text("not a preset", encoding="utf-8")

    found = find_presets(tmp_path)

    assert found == (
        PresetFile(tmp_path / "a.json", REFERENCE, None),
        PresetFile(tmp_path / "b.json", TS_INSPIRED, None),
    )


def test_a_broken_file_keeps_its_error(tmp_path: Path) -> None:
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")

    (broken,) = find_presets(tmp_path)

    assert broken.preset is None
    assert broken.error.startswith(str(tmp_path / "broken.json"))


def test_a_missing_file_or_folder(tmp_path: Path) -> None:
    missing = read_preset(tmp_path / "missing.json")

    assert (missing.preset, bool(missing.error)) == (None, True)
    assert find_presets(tmp_path / "nowhere") == ()


def test_a_saved_preset_reads_back_and_can_be_deleted(tmp_path: Path) -> None:
    path = tmp_path / "new" / "p.json"

    file = save_preset_file(TS_INSPIRED, path)

    assert file == PresetFile(path, TS_INSPIRED, None)
    delete_preset_file(path)
    assert not path.exists()
    with pytest.raises(OSError):
        delete_preset_file(path)


def test_the_suggested_path_is_free(tmp_path: Path) -> None:
    save_preset(REFERENCE, tmp_path / "ts_inspired_copy.json")

    assert suggested_path(tmp_path, "TS-inspired copy") == tmp_path / "ts_inspired_copy_2.json"
    assert suggested_path(tmp_path, "–") == tmp_path / "preset.json"
