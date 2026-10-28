"""Tests for app/protocol_files.py: the folder's protocols, sorted, with broken files kept."""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.app.protocol_files import ProtocolFile, find_protocols, read_protocol
from fnirs_analyses.core.protocol import save_protocol
from tests.fnirs_analyses import helpers


def test_the_protocols_are_sorted_by_file_name(tmp_path: Path) -> None:
    save_protocol(helpers.SYNTHETIC_PROTOCOL, tmp_path / "b.json")
    save_protocol(helpers.SYNTHETIC_PROTOCOL, tmp_path / "a.json")
    (tmp_path / "notes.txt").write_text("not a protocol", encoding="utf-8")

    found = find_protocols(tmp_path)

    assert [file.path.name for file in found] == ["a.json", "b.json"]
    assert all(file.protocol == helpers.SYNTHETIC_PROTOCOL for file in found)
    assert all(file.error is None for file in found)


def test_a_broken_file_keeps_its_error(tmp_path: Path) -> None:
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    (tmp_path / "list.json").write_text("[]", encoding="utf-8")

    broken, listed = find_protocols(tmp_path)

    assert broken.protocol is None
    assert broken.error.startswith(str(tmp_path / "broken.json"))
    assert listed.protocol is None
    assert "expected a JSON object" in listed.error


def test_a_missing_file_or_folder(tmp_path: Path) -> None:
    missing = read_protocol(tmp_path / "missing.json")

    assert missing == ProtocolFile(tmp_path / "missing.json", None, missing.error)
    assert missing.error
    assert find_protocols(tmp_path / "nowhere") == ()
