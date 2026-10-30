"""Tests for processing/beer_lambert_ts_implementation.py: Gratzer's table, TS's DPF, the
inversion, the export."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.beer_lambert_ts_implementation import (
    BeerLambertTsImplementation,
    BeerLambertTsImplementationParams,
    dpf,
    extinction,
    gratzer_table,
)
from fnirs_analyses.processing.pipeline import Pipeline
from tests.fnirs_analyses import helpers

CHANNELS = describe_channels(["S1_D1 760", "S2_D2 760", "S1_D1 850", "S2_D2 850"])
MONTAGE = Montage(
    "two pairs",
    sources=((0.0, 0.0, 0.0), (100.0, 0.0, 0.0)),
    detectors=((30.0, 0.0, 0.0), (100.0, 40.0, 0.0)),
    pairs=("S1_D1", "S2_D2"),
)
# At 4 Hz a 0–2 s baseline is samples 0–7; sample 8 is the first TS processes.
CONTEXT = PipelineContext(CHANNELS, 4.0, MONTAGE, BaselineWindow(0.0, 2.0), 30)
# Gratzer's coefficients (cm⁻¹/M) as (HbO, HbR), copied from omlc.org independently of the table.
GRATZER = {760: (586.0, 1548.52), 850: (1058.0, 691.32)}


def test_the_table_is_gratzers_from_250_to_1000_nm_in_2_nm_steps() -> None:
    table = gratzer_table()

    assert list(table) == list(range(250, 1001, 2))
    assert {nm: table[nm] for nm in GRATZER} == GRATZER


def test_an_odd_wavelength_is_the_mean_of_its_neighbours() -> None:
    assert extinction(455)[0] == 51524.0  # TS's own 1 nm table holds 51524 at 455 nm
    assert extinction(761) == pytest.approx(
        np.mean([extinction(760), extinction(762)], axis=0), abs=0
    )


@pytest.mark.parametrize("nm", [249, 1001, 1100])
def test_a_wavelength_outside_the_table_is_unavailable(nm: int) -> None:
    with pytest.raises(StageUnavailable, match="250–1000 nm"):
        extinction(nm)


def test_dpf_is_scholkmann_and_wolfs_formula() -> None:
    expected = 223.3 + 0.05624 * 30**0.8493 - 5.723e-7 * 760**3 + 0.001245 * 760**2 - 0.9025 * 760

    assert dpf(760, 30) == pytest.approx(expected, rel=1e-14)
    assert dpf(760, 0) == pytest.approx(expected - 0.05624 * 30**0.8493, rel=1e-14)


def forward(concentrations: np.ndarray, distances_cm: np.ndarray, age: int) -> np.ndarray:
    """Return ΔA ``(n, 4)`` in CHANNELS order from ``(n, 2 pairs, 2 species)`` by TS's matrix.

    TS writes ln 10 as 2.303 and takes coefficients per mM and distances per 10.
    """
    columns = []
    for nm in (760, 850):
        for pair, distance_cm in enumerate(distances_cm):
            weights = [eps * 2.303 / 1000 / 10 * dpf(nm, age) * distance_cm for eps in GRATZER[nm]]
            columns.append(concentrations[:, pair] @ np.array(weights))
    return np.stack(columns, axis=1)


def ts_distances_cm() -> np.ndarray:
    return np.float32(MONTAGE.distances_mm(["S1_D1", "S2_D2"])).astype(float) / 10


def test_it_recovers_known_concentrations_times_the_scale(rng: np.random.Generator) -> None:
    concentrations = rng.normal(size=(20, 2, 2))
    absorbances = forward(concentrations, ts_distances_cm(), 30)
    stage = BeerLambertTsImplementation(CHANNELS, CONTEXT, BeerLambertTsImplementationParams())

    out = stage.process(np.arange(28) / 4.0, np.vstack([np.zeros((8, 4)), absorbances]))

    hbo, hbr = concentrations[:, :, 0], concentrations[:, :, 1]
    np.testing.assert_allclose(out[8:], 200 * np.hstack([hbo, hbr, hbo + hbr]), rtol=1e-12)
    np.testing.assert_array_equal(out[:8], 0.0)
    assert [channel.name for channel in stage.output_channels][:3] == [
        "S1_D1 hbo",
        "S2_D2 hbo",
        "S1_D1 hbr",
    ]
    assert stage.output_unit == "a.u. (×200)"


def test_a_fixed_distance_needs_no_positions(rng: np.random.Generator) -> None:
    concentrations = rng.normal(size=(5, 2, 2))
    absorbances = forward(concentrations, np.array([3.0, 3.0]), 30)
    params = BeerLambertTsImplementationParams(distance_source="fixed")
    stage = BeerLambertTsImplementation(CHANNELS, replace(CONTEXT, montage=None), params)

    out = stage.process(np.arange(13) / 4.0, np.vstack([np.zeros((8, 4)), absorbances]))

    np.testing.assert_allclose(out[8:, :2], 200 * concentrations[:, :, 0], rtol=1e-12)


def test_an_unknown_age_is_age_0() -> None:
    values = np.ones((10, 4))
    unknown = replace(CONTEXT, participant_age_years=None)

    def run(context: PipelineContext) -> np.ndarray:
        return BeerLambertTsImplementation(
            CHANNELS, context, BeerLambertTsImplementationParams()
        ).process(np.arange(10) / 4.0, values)

    np.testing.assert_array_equal(run(unknown), run(replace(CONTEXT, participant_age_years=0)))
    assert not np.array_equal(run(unknown), run(CONTEXT))


def test_the_scale_is_a_float32() -> None:
    stage = BeerLambertTsImplementation(
        CHANNELS, CONTEXT, BeerLambertTsImplementationParams(scale=0.1)
    )
    base = BeerLambertTsImplementation(
        CHANNELS, CONTEXT, BeerLambertTsImplementationParams(scale=1.0)
    )
    values = np.ones((9, 4))

    scaled, plain = (
        stage.process(np.arange(9) / 4.0, values),
        base.process(np.arange(9) / 4.0, values),
    )

    np.testing.assert_array_equal(scaled[8], float(np.float32(0.1)) * plain[8])
    assert stage.output_unit == "a.u. (×0.1)"


def test_rows_before_the_baseline_ends_are_zero_whatever_the_input() -> None:
    stage = BeerLambertTsImplementation(CHANNELS, CONTEXT, BeerLambertTsImplementationParams())

    out = stage.process(np.arange(9) / 4.0, np.full((9, 4), np.nan))

    np.testing.assert_array_equal(out[:8], 0.0)
    assert np.isnan(out[8]).all()


@pytest.mark.parametrize(
    ("names", "context", "message"),
    [
        (["S1_D1 760.5", "S1_D1 850"], CONTEXT, "whole wavelengths only"),
        (["S1_D1 760", "S1_D1 1200"], CONTEXT, "250–1000 nm"),
        (["S1_D1 760"], CONTEXT, "two or more wavelengths"),
        (["S1_D1 760", "S1_D1 850"], replace(CONTEXT, montage=None), "No optode positions"),
        (["S3_D3 760", "S3_D3 850"], CONTEXT, "no positions for S3_D3"),
    ],
)
def test_data_it_cannot_handle_makes_it_unavailable(
    names: list[str], context: PipelineContext, message: str
) -> None:
    with pytest.raises(StageUnavailable, match=message):
        BeerLambertTsImplementation(
            describe_channels(names), context, BeerLambertTsImplementationParams()
        )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"scale": 0.0}, "scale factor must be a number > 0"),
        ({"fixed_distance_cm": -3.0}, "fixed distance must be a number > 0"),
        ({"distance_source": "file"}, "distance_source must be one of positions, fixed"),
    ],
)
def test_bad_params_raise(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        BeerLambertTsImplementationParams(**changes)


def test_chunking_does_not_change_the_output(rng: np.random.Generator) -> None:
    values = rng.normal(size=(60, 4))

    helpers.assert_chunk_invariant(
        lambda: (
            BeerLambertTsImplementation(
                CHANNELS, CONTEXT, BeerLambertTsImplementationParams()
            ).process
        ),
        np.arange(60) / 4.0,
        values,
    )


@pytest.mark.data
def test_od_and_hb_equal_ts_export(ts_source: Path, ts_export: Callable[[str], Path]) -> None:
    recording = read_nirs(ts_source)
    export = helpers.ts_export_rows(ts_export("none"), filtered=False)

    rows = Pipeline.build(helpers.ts_preset(), helpers.ts_export_context(recording)).push(
        recording.times, recording.intensities
    )

    first = helpers.TS_EXPORT_FIRST_READY
    np.testing.assert_array_equal(export[:first], 0.0)
    np.testing.assert_array_equal(rows["hb"][:first], 0.0)
    assert np.all(export[first] != 0)
    helpers.assert_matches_ts_export(rows["hb"], export, relative=1e-12)


@pytest.mark.data
@pytest.mark.parametrize("filtered", [False, True], ids=["hb", "filtered"])
def test_raw_display_options_leave_processed_hb_unchanged(
    ts_export: Callable[[str], Path], filtered: bool
) -> None:
    plain = ts_export("none")
    raw_options = ts_export("none-with-raw")
    expected = helpers.ts_export_rows(plain, filtered=filtered)
    actual = helpers.ts_export_rows(raw_options, filtered=filtered)

    assert actual.shape == expected.shape == (5734, 60)
    assert np.isfinite(actual).all()
    assert np.isfinite(expected).all()
    # Filtered exports contain display values before the baseline completes. Those differ
    # between runs; compare every HbO, HbR and HbT value from the first processed sample.
    first = helpers.TS_EXPORT_FIRST_READY if filtered else 0
    np.testing.assert_array_equal(actual[first:], expected[first:])
    if not filtered:
        name = f"{helpers.TS_EXPORT_NAME}_TSI.ntc"
        assert (raw_options / name).read_bytes() == (plain / name).read_bytes()
