"""Tests for formats/snirf.py: a tiny SNIRF file written here, and the dataset's S01R1 copy."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import h5py
import numpy as np
import pytest

from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.formats.snirf import read_snirf
from tests.fnirs_analyses import helpers

N_PAIRS = 5


def _write_snirf(
    path: Path,
    synthetic: helpers.SyntheticRecording,
    *,
    raw_by_label: bool = False,
    unit: str | None = "mm",
    plural_lists: bool = False,
) -> None:
    """Write ``synthetic`` as SNIRF: 760 nm raw, 2 HbO columns, then 850 nm raw (12 columns).

    Raw columns have ``dataType`` 1, or 99999 with label "RAW" when ``raw_by_label``. One stim
    group per distinct trigger value, plus a row with amplitude 0 in the first. Positions are as in
    ``helpers.as_recording``.
    """
    n_pairs = len(synthetic.pair_names)
    raw_760, raw_850 = synthetic.intensities[:, :n_pairs], synthetic.intensities[:, n_pairs:]
    hbo = np.full((len(synthetic.times), 2), -1.0)
    raw = (99999, "RAW") if raw_by_label else (1, None)
    columns = (
        [(i, 1, *raw) for i in range(1, n_pairs + 1)]
        + [(i, -1, 99999, "HbO") for i in (1, 2)]
        + [(i, 2, *raw) for i in range(1, n_pairs + 1)]
    )
    with h5py.File(path, "w") as file:
        nirs = file.create_group("nirs")
        data = nirs.create_group("data1")
        data["time"] = synthetic.times
        data["dataTimeSeries"] = np.hstack([raw_760, hbo, raw_850])
        group = data.create_group("measurementLists") if plural_lists else None
        for number, (pair, wavelength, data_type, label) in enumerate(columns, start=1):
            group = data.create_group(f"measurementList{number}")
            group["sourceIndex"] = [pair]
            group["detectorIndex"] = [pair]
            group["wavelengthIndex"] = [wavelength]
            group["dataType"] = [data_type]
            if label is not None:
                group["dataTypeLabel"] = label
        probe = nirs.create_group("probe")
        probe["wavelengths"] = np.array(synthetic.wavelengths_nm, dtype=float)
        sources = np.array([[100.0 * i, 0.0, 0.0] for i in range(1, n_pairs + 1)])
        probe["sourcePos3D"] = sources
        probe["detectorPos3D"] = sources + [[d, 0.0, 0.0] for d in synthetic.distances_mm]
        tags = nirs.create_group("metaDataTags")
        if unit is not None:
            tags["LengthUnit"] = unit
        _write_stims(nirs, synthetic)


def _write_stims(nirs: h5py.Group, synthetic: helpers.SyntheticRecording) -> None:
    values = sorted(set(synthetic.trigger_values.tolist()))
    for number, value in enumerate(values, start=1):
        onsets = synthetic.trigger_times[synthetic.trigger_values == value]
        rows = [[onset, 10.0, 1.0] for onset in onsets]
        if number == 1:
            rows.append([5.0, 10.0, 0.0])
        stim = nirs.create_group(f"stim{number}")
        stim["name"] = str(value)
        stim["data"] = np.array(rows)


def expected_triggers(synthetic: helpers.SyntheticRecording) -> list[Trigger]:
    triggers = zip(synthetic.trigger_times, synthetic.trigger_values, strict=True)
    return [Trigger(float(time), int(value)) for time, value in triggers]


@pytest.mark.parametrize("raw_by_label", [False, True], ids=["dataType 1", "label RAW"])
def test_a_small_file_reads_back_exactly(tmp_path: Path, raw_by_label: bool) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=N_PAIRS)
    path = tmp_path / "run.snirf"
    _write_snirf(path, synthetic, raw_by_label=raw_by_label)

    recording = read_snirf(path)

    assert recording.name == "run.snirf"
    assert [channel.name for channel in recording.channels] == list(synthetic.channel_names)
    np.testing.assert_array_equal(recording.times, synthetic.times)
    np.testing.assert_array_equal(recording.intensities, synthetic.intensities)
    assert list(recording.triggers) == expected_triggers(synthetic)
    assert recording.stim_names == {}
    distances = recording.montage.distances_mm(synthetic.pair_names)
    np.testing.assert_allclose(distances, synthetic.distances_mm)


def test_no_length_unit_means_no_montage(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "run.snirf"
    _write_snirf(path, helpers.synthetic_recording(n_pairs=N_PAIRS), unit=None)

    with caplog.at_level(logging.WARNING):
        recording = read_snirf(path)

    assert recording.montage is None
    assert "without positions" in caplog.text


def test_measurement_lists_are_not_supported(tmp_path: Path) -> None:
    path = tmp_path / "run.snirf"
    _write_snirf(path, helpers.synthetic_recording(n_pairs=N_PAIRS), plural_lists=True)

    with pytest.raises(ValueError, match="measurementLists, which is not supported"):
        read_snirf(path)


def test_a_file_without_raw_columns_raises(tmp_path: Path) -> None:
    path = tmp_path / "run.snirf"
    _write_snirf(path, helpers.synthetic_recording(n_pairs=N_PAIRS))
    with h5py.File(path, "r+") as file:
        for number in range(1, 13):
            group = file[f"nirs/data1/measurementList{number}"]
            del group["dataType"]
            group["dataType"] = [99999]

    with pytest.raises(ValueError, match="no raw-intensity columns"):
        read_snirf(path)


@pytest.mark.data
def test_s01r1_copy_equals_the_nirs_file(
    s01_nirs: Callable[[int], Path], s01_snirf: Callable[[int], Path]
) -> None:
    nirs = read_nirs(s01_nirs(1))

    snirf = read_snirf(s01_snirf(1))

    assert [channel.name for channel in snirf.channels] == [c.name for c in nirs.channels]
    np.testing.assert_array_equal(snirf.times, nirs.times)
    np.testing.assert_array_equal(snirf.intensities, nirs.intensities)
    assert [t.value for t in snirf.triggers] == [t.value for t in nirs.triggers]
    # SNIRF onsets are exact (20.0 s); the .nirs file snaps them to a sample (19.968 s).
    differences = [abs(a.time - b.time) for a, b in zip(snirf.triggers, nirs.triggers, strict=True)]
    assert max(differences) <= 1 / nirs.sfreq
    assert snirf.stim_names == {}
    channel_pairs = pairs(nirs.channels)
    np.testing.assert_allclose(
        snirf.montage.distances_mm(channel_pairs), nirs.montage.distances_mm(channel_pairs)
    )
