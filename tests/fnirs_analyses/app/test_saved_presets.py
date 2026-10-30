"""Tests for app/saved_presets.py: the shared preset files emit only when they change."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.saved_presets import SavedPresets
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, save_preset

pytestmark = pytest.mark.qt


def test_save_read_reload_and_delete(qtbot: QtBot, tmp_path: Path) -> None:
    save_preset(REFERENCE, tmp_path / "b.json")
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    saved = SavedPresets(tmp_path)
    changes = []
    saved.changed.connect(lambda: changes.append([file.path.name for file in saved.files]))

    assert [file.path.name for file in saved.files] == ["b.json", "broken.json"]
    assert saved.presets == (REFERENCE,)

    saved.save(TS_INSPIRED, tmp_path / "a.json")
    saved.reload()
    saved.read(tmp_path / "a.json")
    saved.delete(tmp_path / "b.json")

    assert changes == [["a.json", "b.json", "broken.json"], ["a.json", "broken.json"]]
    assert saved.presets == (TS_INSPIRED,)
    assert saved.file(tmp_path / "a.json").preset == TS_INSPIRED
    assert saved.file(tmp_path / "b.json") is None
    assert saved.folder == tmp_path
