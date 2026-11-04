"""The trial-averaged signal, on signals with a known response."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.events import Marker, MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import Preset, StageSettings
from fnirs_analyses.session.dataset import prepare_recording
from fnirs_analyses.session.preparation import prepare_run, process_run
from fnirs_analyses.session.settings import SessionSettings
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1, REST_VS_TAPPING
from tools.experiments.trial_average import trial_average

UNFILTERED = Preset("Unfiltered", (StageSettings("optical_density"), StageSettings("beer_lambert")))


@pytest.fixture
def tapping(tmp_path: Path, rng: np.random.Generator):
    """Return a prepared run of tapping and its processed signal."""
    path = rounds.add_run(rounds.new_dataset(tmp_path), "01", 1, rounds.tap_recording(rng))
    prepared = prepare_recording(path)
    return prepared, process_run(prepared, UNFILTERED)


def test_the_average_has_a_value_per_time_class_and_channel(tapping) -> None:
    prepared, signal = tapping

    found = trial_average(prepared, signal, REST_VS_TAPPING)

    assert found.classes == ("rest", "tapping")
    assert found.times_seconds[0] == -5.0
    assert found.times_seconds[-1] == pytest.approx(20.0)
    np.testing.assert_allclose(np.diff(found.times_seconds), 1 / prepared.recording.sfreq)
    assert found.mean.shape == (len(found.times_seconds), 2, len(found.channels))
    assert found.unit == signal.pipeline.tap("filtered").unit


def test_a_tap_raises_hbo_and_lowers_hbr_after_onset_and_rest_decays(tapping) -> None:
    prepared, signal = tapping

    found = trial_average(prepared, signal, L1.classes)

    columns = {channel.name: index for index, channel in enumerate(found.channels)}
    tap, rest = found.classes.index("tapping"), found.classes.index("rest")
    times = found.times_seconds
    hbo, hbr = columns["S1_D1 hbo"], columns["S1_D1 hbr"]
    at_onset = np.argmin(np.abs(times))
    late = np.argmin(np.abs(times - 9.5))  # just before the 10 s tap ends
    assert found.mean[late, tap, hbo] > found.mean[at_onset, tap, hbo] + 0.5
    assert found.mean[late, tap, hbr] < found.mean[at_onset, tap, hbr]
    assert found.mean[late, rest, hbo] < found.mean[at_onset, rest, hbo]


def test_the_trials_are_counted_per_class_and_time(tapping) -> None:
    prepared, signal = tapping

    found = trial_average(prepared, signal, L1.classes)

    tap, rest = found.classes.index("tapping"), found.classes.index("rest")
    at_ten = np.argmin(np.abs(found.times_seconds - 10.0))
    before = np.argmin(np.abs(found.times_seconds + 5.0))
    assert found.n_trials[at_ten, tap] == 25
    assert found.n_trials[at_ten, rest] == 25
    # 5 s before the first tap is inside the baseline, where Hb has no value yet.
    assert found.n_trials[before, tap] == 24


def test_a_time_beyond_the_recording_has_no_value(tmp_path: Path, rng: np.random.Generator) -> None:
    path = rounds.add_run(rounds.new_dataset(tmp_path), "01", 1, rounds.tap_recording(rng))
    prepared = prepare_recording(path)

    found = trial_average(
        prepared, process_run(prepared, UNFILTERED), L1.classes, stop_seconds=60.0
    )

    # The last rest starts at 520 s, and the run ends 40 s later: at t = 50 s it has no value.
    rest = found.classes.index("rest")
    assert found.n_trials[np.argmin(np.abs(found.times_seconds - 50.0)), rest] == 24


def test_the_pairs_flagged_bad_have_no_value(tmp_path: Path, rng: np.random.Generator) -> None:
    recording = rounds.tap_recording(rng, uncoupled_pairs=(2,))
    path = rounds.add_run(rounds.new_dataset(tmp_path), "01", 1, recording)
    prepared = prepare_recording(path)

    found = trial_average(prepared, process_run(prepared, UNFILTERED), L1.classes)

    bad = [index for index, channel in enumerate(found.channels) if channel.pair == "S2_D2"]
    good = [index for index, channel in enumerate(found.channels) if channel.pair == "S1_D1"]
    assert np.isnan(found.mean[:, :, bad]).all()
    assert np.isfinite(found.mean[-1, :, good]).all()


def test_samples_between_a_marker_are_interpolated() -> None:
    # One raw-signal average: values rise by 1 per second, so the mean at t is the onset + t.
    times = np.arange(0.0, 100.0, 0.5)
    intensities = np.column_stack([times + 1.0, 2 * times + 1.0])
    channels = describe_channels(["S1_D1 760", "S1_D1 850"])
    markers = (
        Marker(0.0, "9"),
        Marker(10.0, "2"),
        Marker(30.25, "2"),  # falls between two samples
    )
    recording = Recording("line", times, intensities, channels, 2.0, markers)
    marker_map = MarkerMap(
        (MarkerEntry("9", "baseline", Role.BASELINE), MarkerEntry("2", "rest", Role.REST))
    )
    prepared = prepare_run(recording, SessionSettings(marker_map))

    found = trial_average(prepared, process_run(prepared, UNFILTERED), L1.classes, tap="raw")

    rest = found.classes.index("rest")
    at_one = np.argmin(np.abs(found.times_seconds - 1.0))
    mean_onset = (10.0 + 30.25) / 2
    assert found.mean[at_one, rest, 0] == pytest.approx(mean_onset + 1.0 + 1.0)
    assert found.mean[at_one, rest, 1] == pytest.approx(2 * (mean_onset + 1.0) + 1.0)
    assert found.n_trials[at_one, rest] == 2
