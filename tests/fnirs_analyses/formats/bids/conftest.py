"""Fixtures for the BIDS tests: an empty dataset and recordings to import into it."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.write import create_dataset
from tests.fnirs_analyses import helpers


@pytest.fixture
def dataset(tmp_path: Path) -> Path:
    return create_dataset(tmp_path / "bids" / "study", "study")


@pytest.fixture
def recording() -> Recording:
    """The synthetic recording with its first sample at 100 s, a marker between samples and two
    markers at one time.

    SNIRF keeps one stim group per value, so markers at one time read back grouped by value in
    the order the values first appear; the two at 145 s are given in that order.
    """
    recording = helpers.as_recording(helpers.synthetic_recording(), name="run.snirf")
    markers = [Marker(marker.time + 100.0, marker.value) for marker in recording.markers]
    return replace(
        recording,
        times=recording.times + 100.0,
        markers=(Marker(101.1, "rest"), Marker(145.0, "rest"), *markers),
    )


@pytest.fixture
def snirf(recording: Recording, tmp_path: Path) -> Path:
    """``recording`` written as a SNIRF outside the dataset."""
    return helpers.write_snirf(recording, tmp_path / "run.snirf")
