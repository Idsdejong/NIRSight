"""Tests for processing/beer_lambert.py: recovery of known ΔHb, layout, NaN, errors and MNE.

OD is computed by hand here, so these tests don't depend on ``OpticalDensity``. The synthetic
recording's first block (80 samples at 4 Hz) has zero Hb, so its mean is the true ``I0``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import mne
import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.processing.base import StageUnavailable
from fnirs_analyses.processing.beer_lambert import PRAHL, BeerLambert
from tests.fnirs_analyses import helpers

BASELINE_ROWS = 80
DPF = {760.0: 6.0, 850.0: 6.0}
# MNE 1.12's extinction table at these wavelengths; it isn't Prahl's.
MNE_COEFFICIENTS = {760.0: (586.0, 1548.52), 850.0: (1058.0, 691.32)}


def od_of(synthetic: helpers.SyntheticRecording) -> np.ndarray:
    intensities = synthetic.intensities
    return -np.log(intensities / intensities[:BASELINE_ROWS].mean(axis=0))


def stage_for(
    synthetic: helpers.SyntheticRecording,
    extinction: Mapping[float, tuple[float, float]] = PRAHL,
    dpf: Mapping[float, float] = DPF,
) -> tuple[BeerLambert, np.ndarray]:
    recording = helpers.as_recording(synthetic)
    stage = BeerLambert(recording.channels, recording.montage, extinction, dpf)
    return stage, od_of(synthetic)


def test_known_hb_is_recovered() -> None:
    synthetic = helpers.synthetic_recording()
    stage, od = stage_for(synthetic)

    hb = stage.process(synthetic.times, od)

    n = len(synthetic.pair_names)
    np.testing.assert_allclose(hb[:, :n], synthetic.hbo_um, rtol=1e-9, atol=1e-12)
    np.testing.assert_allclose(hb[:, n : 2 * n], synthetic.hbr_um, rtol=1e-9, atol=1e-12)
    np.testing.assert_array_equal(hb[:, 2 * n :], hb[:, :n] + hb[:, n : 2 * n])


def test_prahl_matches_the_independent_table() -> None:
    assert dict(PRAHL) == {float(nm): row for nm, row in helpers.PRAHL.items()}


def test_output_channels_are_measure_major() -> None:
    stage, _ = stage_for(helpers.synthetic_recording(n_pairs=2))

    names = [channel.name for channel in stage.output_channels]

    assert names == [
        "S1_D1 hbo",
        "S2_D2 hbo",
        "S1_D1 hbr",
        "S2_D2 hbr",
        "S1_D1 hbt",
        "S2_D2 hbt",
    ]
    assert [channel.measure for channel in stage.output_channels] == ["hbo"] * 2 + ["hbr"] * 2 + [
        "hbt"
    ] * 2
    assert [channel.index for channel in stage.output_channels] == list(range(6))
    assert stage.pairs == ("S1_D1", "S2_D2")
    assert stage.output_unit == "µM"


def test_dpf_per_wavelength_matches_a_hand_solved_system() -> None:
    synthetic = helpers.synthetic_recording(n_pairs=1)
    stage, od = stage_for(synthetic, dpf={760.0: 6.0, 850.0: 3.0})
    row = 150

    hb = stage.process(synthetic.times[row : row + 1], od[row : row + 1])

    distance_cm = 3.0
    rhs = od[row] / (distance_cm * np.array([6.0, 3.0]))
    matrix = math.log(10) * np.array([PRAHL[760.0], PRAHL[850.0]])
    expected = np.linalg.solve(matrix, rhs) * 1e6
    np.testing.assert_allclose(hb[0, :2], expected, rtol=1e-12)


def test_chunking_does_not_change_the_output() -> None:
    synthetic = helpers.synthetic_recording()
    recording = helpers.as_recording(synthetic)

    def make() -> helpers.Step:
        return BeerLambert(recording.channels, recording.montage, PRAHL, DPF).process

    helpers.assert_chunk_invariant(make, synthetic.times, od_of(synthetic))


def test_a_nan_at_one_wavelength_blanks_that_pair_and_row_only() -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    stage, od = stage_for(synthetic)
    od[100, 3] = np.nan  # S2_D2 850

    hb = stage.process(synthetic.times, od)

    assert np.isnan(hb[100, [1, 3, 5]]).all()
    assert np.isfinite(hb[100, [0, 2, 4]]).all()
    assert np.isnan(hb).sum() == 3


def test_matches_mne_with_its_coefficients(rng: np.random.Generator) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=3, noise=0.01, rng=rng)
    recording = helpers.as_recording(synthetic)
    stage = BeerLambert(recording.channels, recording.montage, MNE_COEFFICIENTS, DPF)
    od = od_of(synthetic)

    ours = stage.process(synthetic.times, od)[:, :3]
    theirs = mne_hbo(recording.montage, synthetic, od)

    # MNE uses 0.2303 for ln 10 / 10, a 1.8e-4 relative difference.
    np.testing.assert_allclose(ours[BASELINE_ROWS:], theirs[BASELINE_ROWS:], rtol=1e-3)


def mne_hbo(montage: Montage, synthetic: helpers.SyntheticRecording, od: np.ndarray) -> np.ndarray:
    """Return MNE's ΔHbO in µM, ``(n, n_pairs)``, for the synthetic recording's OD."""
    mne.set_log_level("ERROR")
    n_pairs = len(synthetic.pair_names)
    order = [column for pair in range(n_pairs) for column in (pair, pair + n_pairs)]
    names = [synthetic.channel_names[column] for column in order]
    info = mne.create_info(names, synthetic.sfreq, ch_types="fnirs_od")
    for channel, name in zip(info["chs"], names, strict=True):
        pair, nm = name.split()
        source, detector = (int(part[1:]) for part in pair.split("_"))
        channel["loc"][3:6] = np.array(montage.sources[source - 1]) / 1000
        channel["loc"][6:9] = np.array(montage.detectors[detector - 1]) / 1000
        channel["loc"][9] = float(nm)
    raw = mne.io.RawArray(od[:, order].T, info)
    hb = mne.preprocessing.nirs.beer_lambert_law(raw, ppf=6.0)
    return hb.get_data(picks="hbo").T * 1e6


@pytest.mark.parametrize(
    ("names", "kwargs", "message"),
    [
        (["S1_D1 760", "S1_D1 850"], {"montage": None}, "No optode positions"),
        (["S1_D1 760"], {}, "this source has 760 nm only"),
        (["S1_D1 760", "S1_D1 780"], {}, "No extinction coefficients for 780 nm"),
        (["S1_D1 760", "S1_D1 850"], {"dpf": {760.0: 6.0}}, "No DPF for 850 nm"),
        (["S1_D1 760", "S1_D1 850", "S2_D2 760"], {}, "Pair S2_D2 has no 850 nm channel"),
        (["S1_D1 760", "S1_D1 760", "S1_D1 850"], {}, "S1_D1 760 appears twice"),
        (["S1_D1 760", "S1_D1 850", "S2_D1 760", "S2_D1 850"], {}, "no positions for S2_D1"),
        (["S2_D2 760", "S2_D2 850"], {}, "Pair S2_D2 is 0 mm long in montage 'm'"),
    ],
    ids=[
        "no montage",
        "one wavelength",
        "unknown wavelength",
        "no dpf",
        "missing wavelength",
        "duplicate",
        "uncovered pair",
        "zero distance",
    ],
)
def test_data_it_cannot_handle_makes_it_unavailable(
    names: list[str], kwargs: dict, message: str
) -> None:
    montage = Montage(
        "m",
        sources=((0.0, 0.0, 0.0), (50.0, 0.0, 0.0)),
        detectors=((30.0, 0.0, 0.0), (50.0, 0.0, 0.0)),
        pairs=("S1_D1", "S2_D2"),
    )
    arguments = {"montage": montage, "extinction": PRAHL, "dpf": DPF, **kwargs}

    with pytest.raises(StageUnavailable, match=message):
        BeerLambert(describe_channels(names), **arguments)


def test_a_channel_without_a_wavelength_is_a_programming_error() -> None:
    montage = helpers.as_recording(helpers.synthetic_recording(n_pairs=1)).montage

    with pytest.raises(ValueError, match="has no wavelength") as raised:
        BeerLambert(describe_channels(["S1_D1 hbo", "S1_D1 760"]), montage, PRAHL, DPF)

    assert not isinstance(raised.value, StageUnavailable)
