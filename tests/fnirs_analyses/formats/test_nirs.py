"""Tests for formats/nirs.py: a tiny Homer file written here, and the dataset's S01R1."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.events import Marker
from fnirs_analyses.formats.nirs import read_nirs
from tests.fnirs_analyses import helpers


def test_a_small_file_reads_back_exactly(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    helpers.write_nirs(path, synthetic)

    recording = read_nirs(path)

    assert recording.name == "run.nirs"
    assert [channel.name for channel in recording.channels] == list(synthetic.channel_names)
    np.testing.assert_array_equal(recording.times, synthetic.times)
    np.testing.assert_array_equal(recording.intensities, synthetic.intensities)
    assert recording.sfreq == pytest.approx(synthetic.sfreq)
    expected = [
        Marker(float(time), str(value))
        for time, value in zip(synthetic.marker_times, synthetic.marker_values, strict=True)
    ]
    assert list(recording.markers) == expected


def test_positions_are_converted_to_mm(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    helpers.write_nirs(path, synthetic, unit="cm", distance=3.0)

    montage = read_nirs(path).montage

    assert montage.pairs == ("S1_D1", "S2_D2")
    np.testing.assert_allclose(montage.distances_mm(montage.pairs), [30.0, 30.0])
    assert montage.sources[1] == (2000.0, 0.0, 0.0)


def test_3d_positions_are_preferred(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    helpers.write_nirs(path, synthetic, positions_3d=True)

    montage = read_nirs(path).montage

    np.testing.assert_allclose(montage.distances_mm(["S1_D1"]), [30.0])


def test_no_spatial_unit_means_no_montage(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "run.nirs"
    helpers.write_nirs(path, helpers.synthetic_recording(n_pairs=2), unit=None)

    with caplog.at_level(logging.WARNING):
        recording = read_nirs(path)

    assert recording.montage is None
    assert "no SD.SpatialUnit" in caplog.text


def test_condition_names_are_the_marker_values(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    helpers.write_nirs(path, synthetic, condition_names=["10", "rest", "task A"])

    recording = read_nirs(path)

    assert [marker.value for marker in recording.markers[:3]] == ["10", "task A", "rest"]


def test_a_missing_variable_is_named(tmp_path: Path) -> None:
    path = tmp_path / "run.nirs"
    helpers.write_nirs(path, helpers.synthetic_recording(n_pairs=2), without=["d"])

    with pytest.raises(ValueError, match="run.nirs has no 'd'"):
        read_nirs(path)


@pytest.mark.data
def test_s01r1(s01_nirs: Callable[[int], Path]) -> None:
    recording = read_nirs(s01_nirs(1))

    assert recording.intensities.shape == (1367, 96)
    assert recording.channels[0].name == "S1_D1 760"
    assert recording.channels[48].name == "S1_D1 850"
    assert recording.sfreq == pytest.approx(3.90625)
    assert recording.times[-1] == pytest.approx(349.696)
    assert recording.wavelengths == [760.0, 850.0]
    assert len(recording.markers) == 33
    assert {marker.value for marker in recording.markers} == {str(v) for v in range(1, 9)}
    assert recording.markers[0] == Marker(0.0, "1")
    distances = recording.montage.distances_mm(pairs(recording.channels))
    assert len(distances) == 48
    assert distances[0] == pytest.approx(34.21, abs=0.01)
    assert 25.9 < distances.min() and distances.max() < 40.3
