"""Montage extraction from recordings and the committed reference montage."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from fnirs_analyses.core.montage import load_montage
from fnirs_analyses.formats import montage_from_recording, read_recording
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.formats.test_nirs import _write_nirs


@pytest.mark.parametrize("extension", [".nirs", ".snirf"])
def test_extract_positions_or_explain_missing(tmp_path, extension) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    recording = helpers.as_recording(synthetic)
    path = tmp_path / ("recording" + extension)
    if extension == ".nirs":
        _write_nirs(path, synthetic)
    else:
        writer = SnirfWriter(
            path,
            recording.channels,
            recording.sfreq,
            name="synthetic",
            montage=recording.montage,
            created=datetime.now(UTC),
        )
        writer.append(recording.times, recording.intensities)
        writer.close()
    assert montage_from_recording(path) == read_recording(path).montage
    if extension == ".nirs":
        _write_nirs(path, synthetic, unit=None)
        with pytest.raises(ValueError, match="no optode positions"):
            montage_from_recording(path)


@pytest.mark.data
def test_exported_reference_positions_equal_s01r1(s01_nirs) -> None:
    montage = load_montage(helpers.REPO_ROOT / "montages/finger_tapping_2025.json")
    original = montage_from_recording(s01_nirs(1))
    assert montage == replace(original, name=montage.name)
