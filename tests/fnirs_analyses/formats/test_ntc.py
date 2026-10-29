"""Tests for formats/ntc.py: Turbo-Satori's Hb exports."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.formats.ntc import read_ntc


def write_ntc(path: Path, series: np.ndarray, version: int = 1) -> Path:
    """Write ``series (3, n_samples, n_channels)`` as TS does: series-major, channel by channel."""
    n_samples = series.shape[1]
    header = np.array([(version, 2, 3, n_samples)], dtype="<i2,<i4,<i4,<i4").tobytes()
    path.write_bytes(header + series.transpose(0, 2, 1).astype("<f8").tobytes())
    return path


def test_it_reads_hbo_hbr_and_hbt_per_sample_and_channel(tmp_path: Path) -> None:
    series = np.arange(3 * 5 * 4, dtype=float).reshape(3, 5, 4)

    export = read_ntc(write_ntc(tmp_path / "run_TSI.ntc", series))

    assert (export.n_sources, export.n_detectors) == (2, 3)
    np.testing.assert_array_equal(export.hbo, series[0])
    np.testing.assert_array_equal(export.hbr, series[1])
    np.testing.assert_array_equal(export.hbt, series[2])
    assert export.hbo[1, 0] == 4.0  # sample 1 of channel 0 follows sample 0 in the file


def test_another_version_raises(tmp_path: Path) -> None:
    path = write_ntc(tmp_path / "run.ntc", np.zeros((3, 2, 1)), version=2)

    with pytest.raises(ValueError, match="version 2 is not supported"):
        read_ntc(path)


def test_a_wrong_size_raises(tmp_path: Path) -> None:
    path = write_ntc(tmp_path / "run.ntc", np.zeros((3, 2, 1)))
    path.write_bytes(path.read_bytes()[:-8])

    with pytest.raises(ValueError, match="don't make 3 series of 2 samples"):
        read_ntc(path)


def test_a_short_file_raises(tmp_path: Path) -> None:
    path = tmp_path / "run.ntc"
    path.write_bytes(b"\x01\x00")

    with pytest.raises(ValueError, match="too short"):
        read_ntc(path)
