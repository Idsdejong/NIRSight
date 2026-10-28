"""Tests for formats/nirs.py: a tiny Homer file written here, and the dataset's S01R1."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import pytest
from scipy.io import savemat

from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.nirs import read_nirs
from tests.fnirs_analyses import helpers


def _write_nirs(
    path: Path,
    synthetic: helpers.SyntheticRecording,
    *,
    unit: str | None = "mm",
    distance: float = 30.0,
    condition_names: Sequence[str] | None = None,
    positions_3d: bool = False,
    without: Sequence[str] = (),
) -> None:
    """Write ``synthetic`` as a Homer ``.nirs`` file, one condition per distinct trigger value.

    Source *i* sits at ``(100·i, 0, 0)`` and detector *i* ``distance`` further along x, in
    ``unit``. With ``positions_3d``, ``SrcPos``/``DetPos`` hold zeros and the 3D fields the
    positions.
    """
    n_pairs = len(synthetic.pair_names)
    values = sorted(set(synthetic.trigger_values.tolist()))
    stims = np.zeros((len(synthetic.times), len(values)))
    rows = np.searchsorted(synthetic.times, synthetic.trigger_times)
    stims[rows, [values.index(value) for value in synthetic.trigger_values]] = 1
    sources = np.array([[100.0 * i, 0.0, 0.0] for i in range(1, n_pairs + 1)])
    detectors = sources + [distance, 0.0, 0.0]
    probe: dict[str, object] = {
        "Lambda": np.array([synthetic.wavelengths_nm], dtype=float),
        "MeasList": np.array([[i, i, 1, w] for w in (1, 2) for i in range(1, n_pairs + 1)]),
        "SrcPos": np.zeros_like(sources) if positions_3d else sources,
        "DetPos": np.zeros_like(detectors) if positions_3d else detectors,
    }
    if positions_3d:
        probe |= {"SrcPos3D": sources, "DetPos3D": detectors}
    if unit is not None:
        probe["SpatialUnit"] = unit
    names = condition_names or [str(value) for value in values]
    contents = {
        "d": synthetic.intensities,
        "t": synthetic.times[:, None],
        "s": stims,
        "SD": probe,
        "CondNames": np.array(names, dtype=object),
    }
    for key in without:
        del contents[key]
    savemat(path, contents)


def test_a_small_file_reads_back_exactly(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    _write_nirs(path, synthetic)

    recording = read_nirs(path)

    assert recording.name == "run.nirs"
    assert [channel.name for channel in recording.channels] == list(synthetic.channel_names)
    np.testing.assert_array_equal(recording.times, synthetic.times)
    np.testing.assert_array_equal(recording.intensities, synthetic.intensities)
    assert recording.sfreq == pytest.approx(synthetic.sfreq)
    expected = [
        Trigger(float(time), int(value))
        for time, value in zip(synthetic.trigger_times, synthetic.trigger_values, strict=True)
    ]
    assert list(recording.triggers) == expected
    assert recording.stim_names == {}


def test_positions_are_converted_to_mm(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    _write_nirs(path, synthetic, unit="cm", distance=3.0)

    montage = read_nirs(path).montage

    assert montage.pairs == ("S1_D1", "S2_D2")
    np.testing.assert_allclose(montage.distances_mm(montage.pairs), [30.0, 30.0])
    assert montage.sources[1] == (2000.0, 0.0, 0.0)


def test_3d_positions_are_preferred(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    _write_nirs(path, synthetic, positions_3d=True)

    montage = read_nirs(path).montage

    np.testing.assert_allclose(montage.distances_mm(["S1_D1"]), [30.0])


def test_no_spatial_unit_means_no_montage(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "run.nirs"
    _write_nirs(path, helpers.synthetic_recording(n_pairs=2), unit=None)

    with caplog.at_level(logging.WARNING):
        recording = read_nirs(path)

    assert recording.montage is None
    assert "no SD.SpatialUnit" in caplog.text


def test_non_numeric_condition_names_are_kept(tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    path = tmp_path / "run.nirs"
    _write_nirs(path, synthetic, condition_names=["10", "rest", "task A"])

    recording = read_nirs(path)

    assert [trigger.value for trigger in recording.triggers[:3]] == [10, 3, 2]
    assert recording.stim_names == {2: "rest", 3: "task A"}


def test_a_missing_variable_is_named(tmp_path: Path) -> None:
    path = tmp_path / "run.nirs"
    _write_nirs(path, helpers.synthetic_recording(n_pairs=2), without=["d"])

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
    assert len(recording.triggers) == 33
    assert {trigger.value for trigger in recording.triggers} == set(range(1, 9))
    assert recording.triggers[0] == Trigger(0.0, 1)
    assert recording.stim_names == {}
    distances = recording.montage.distances_mm(pairs(recording.channels))
    assert len(distances) == 48
    assert distances[0] == pytest.approx(34.21, abs=0.01)
    assert 25.9 < distances.min() and distances.max() < 40.3
