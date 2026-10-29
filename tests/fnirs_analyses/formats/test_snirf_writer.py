"""Exact incremental SNIRF round trips, with late markers and optional positions."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.snirf import read_snirf
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from tests.fnirs_analyses import helpers

CREATED = datetime(2026, 10, 29, 14, 15, 2, tzinfo=UTC)


@pytest.mark.parametrize("with_montage", [False, True])
@pytest.mark.parametrize("chunk_size", [1, 37, 10000])
def test_exact_round_trip(tmp_path, with_montage, chunk_size) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    montage = recording.montage if with_montage else None
    path = tmp_path / "recording.snirf"
    writer = SnirfWriter(
        path,
        recording.channels,
        recording.sfreq,
        name="synthetic",
        montage=montage,
        created=CREATED,
    )
    for start in range(0, len(recording.times), chunk_size):
        writer.append(
            recording.times[start : start + chunk_size],
            recording.intensities[start : start + chunk_size],
        )
    writer.add_triggers(np.array([5.0, 0.0, 2.0, 2.0]), np.array([3, 0, -2, 3]))
    writer.add_triggers(np.array([1.0, 5.0]), np.array([3, 3]))
    writer.flush()
    writer.close()
    writer.close()
    found = read_snirf(path)
    np.testing.assert_array_equal(found.times, recording.times)
    np.testing.assert_array_equal(found.intensities, recording.intensities)
    assert found.channels == recording.channels
    assert found.sfreq == recording.sfreq
    assert found.montage == montage
    assert found.triggers == tuple(
        sorted(
            (
                Trigger(5.0, 3),
                Trigger(0.0, 0),
                Trigger(2.0, -2),
                Trigger(2.0, 3),
                Trigger(1.0, 3),
                Trigger(5.0, 3),
            ),
            key=lambda t: (t.time, t.value),
        )
    )


def test_unparsed_names_are_refused(tmp_path) -> None:
    with pytest.raises(ValueError, match="S#_D#"):
        SnirfWriter(
            tmp_path / "bad.snirf",
            describe_channels(["channel 1"]),
            4.0,
            name="bad",
            montage=None,
            created=CREATED,
        )
    assert not (tmp_path / "bad.snirf").exists()


def test_positions_can_be_replaced_and_removed(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    path = tmp_path / "recording.snirf"
    writer = SnirfWriter(
        path,
        recording.channels,
        recording.sfreq,
        name="test",
        montage=recording.montage,
        created=CREATED,
    )
    writer.append(recording.times, recording.intensities)
    writer.set_montage(None)
    writer.close()
    assert read_snirf(path).montage is None


def test_parsed_channel_names_round_trip_verbatim(tmp_path) -> None:
    channels = describe_channels(["s1-d1 760 nm", "S1_D1 850.0"])
    path = tmp_path / "names.snirf"
    writer = SnirfWriter(path, channels, 4.0, name="names", montage=None, created=CREATED)
    writer.append(np.array([0.0, 0.25]), np.ones((2, 2)))
    writer.close()
    assert read_snirf(path).channels == channels
