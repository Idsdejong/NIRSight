"""M10.4: the published dataset's exports, separately from Sport2/comparison-data fixtures.

S01's archived moving-average run used age 30; S03's controlled exports used 30, 34 and 50 with
no Hb filtering. A later sidecar beside an export does not describe its historical settings.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.datasets.finger_tapping import read_ages
from fnirs_analyses.formats import read_recording
from fnirs_analyses.formats.ntc import read_ntc
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import TS_INSPIRED
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.data
EXPORTS = helpers.REPO_ROOT / "data" / "ts-exports"
FIRST = 78  # qRound(20 seconds * float32(3.90625 Hz)); zero-based


def require(path: Path) -> Path:
    """Skip when an optional local reference file is unavailable."""
    if not path.is_file():
        pytest.skip(f"needs {path}")
    return path


@pytest.mark.parametrize(
    ("run", "folder", "age", "filtered"),
    [
        ("S01R1", "age-30-diagnostic", 30, True),
        ("S01R1", "default", 30, True),
        ("S03R1", "age-30", 30, False),
        ("S03R1", "age-34", 34, False),
        ("S03R1", "age-50", 50, False),
    ],
)
def test_all_hb_exports_match_their_recorded_settings(
    run: str, folder: str, age: int, filtered: bool
) -> None:
    stem = f"{run}_TRIM"
    source = require(helpers.DATASET_DIR / run[:3] / f"{stem}.nirs")
    directory = EXPORTS / run / folder
    copied = require(directory / source.name)
    assert (
        hashlib.sha256(source.read_bytes()).digest() == hashlib.sha256(copied.read_bytes()).digest()
    )
    recording = read_recording(source)
    context = PipelineContext(
        recording.channels,
        recording.sfreq,
        recording.montage,
        BaselineWindow(0.0, 20.0),
        participant_age_years=age,
    )
    preset = TS_INSPIRED if filtered else helpers.ts_preset()
    rows = Pipeline.build(preset, context).push(recording.times, recording.intensities)
    for tap, suffix in (("hb", "TSI"), ("filtered", "filtered_TSI")):
        export = read_ntc(require(directory / f"{stem}_{suffix}.ntc"))
        assert (export.n_sources, export.n_detectors) == (16, 16)
        expected = np.hstack([export.hbo, export.hbr, export.hbt])
        assert rows[tap].shape == expected.shape == (1367, 144)
        assert np.isfinite(expected).all()
        np.testing.assert_array_equal(rows[tap][:FIRST], 0)
        if tap == "hb":
            np.testing.assert_array_equal(expected[:FIRST], 0)
        # A small per-species peak tolerance, without time alignment or fitted gains.
        for actual_species, expected_species in zip(
            np.hsplit(rows[tap][FIRST:], 3), np.hsplit(expected[FIRST:], 3), strict=True
        ):
            tolerance = 1e-8 + 1e-5 * np.max(np.abs(expected_species))
            np.testing.assert_allclose(actual_species, expected_species, rtol=0, atol=tolerance)


def test_full_ts_preset_at_workbook_age_is_exactly_chunk_invariant() -> None:
    source = require(helpers.REFERENCE_FILES[0])
    require(helpers.DATASET_DIR / "SubjectDemographics.xlsx")
    recording = read_recording(source)
    context = PipelineContext(
        recording.channels,
        recording.sfreq,
        recording.montage,
        BaselineWindow(0.0, 19.968),
        participant_age_years=read_ages(helpers.DATASET_DIR, {1})[1],
    )

    def make() -> helpers.Step:
        pipeline = Pipeline.build(TS_INSPIRED, context)
        return lambda times, values: pipeline.push(times, values)["filtered"]

    helpers.assert_chunk_invariant(make, recording.times, recording.intensities)
