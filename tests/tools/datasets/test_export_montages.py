"""Tests for tools/datasets/export_montages.py: a subject's optode files become a preset."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.datasets.export_montages import export_preset


def test_a_preset_is_the_subjects_two_files_under_its_name(tmp_path: Path) -> None:
    nirs = tmp_path / "sub-01" / "nirs"
    nirs.mkdir(parents=True)
    optodes = nirs / "sub-01_optodes.tsv"
    optodes.write_text("name\ttype\tx\ty\tz\nS1\tsource\t1\t2\t3\n", encoding="utf-8")
    (nirs / "sub-01_coordsystem.json").write_text('{"NIRSCoordinateUnits": "mm"}', "utf-8")

    tsv, coordsystem = export_preset(optodes, tmp_path / "montages", "study")

    assert (tsv.name, coordsystem.name) == ("study_optodes.tsv", "study_coordsystem.json")
    assert tsv.read_bytes() == optodes.read_bytes()
    assert coordsystem.read_text(encoding="utf-8") == '{"NIRSCoordinateUnits": "mm"}'


def test_optodes_without_a_coordsystem_are_refused(tmp_path: Path) -> None:
    optodes = tmp_path / "sub-01_optodes.tsv"
    optodes.write_text("name\ttype\tx\ty\tz\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="no sub-01_coordsystem.json"):
        export_preset(optodes, tmp_path / "montages", "study")
    assert not (tmp_path / "montages").exists()
