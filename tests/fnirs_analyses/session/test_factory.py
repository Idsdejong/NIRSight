"""Tests for session/factory.py: a file session ends like direct steps, its model loads before the
first sample, specs check their input, a recording opens from its dataset, and a missing file or
one outside a dataset is refused."""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.model import Model, RecordingRef, TrainedRecording, save_model
from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import create_dataset, import_recording
from fnirs_analyses.session.commands import LoadModel
from fnirs_analyses.session.factory import FileSpec, file_session, open_session
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import ModelState, RunState, Snapshot
from fnirs_analyses.sources.file import MAX_SPEED, FileSource
from fnirs_analyses.sources.reader import SyncFeed
from tests.fnirs_analyses import helpers

SETTINGS = SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers())


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


def finished(runner: SessionRunner) -> Snapshot:
    """Wait for the runner's replay to finish and return its last snapshot."""

    def done() -> bool:
        latest = runner.latest
        return latest is not None and latest.stream.state is RunState.FINISHED

    helpers.wait_for(done)
    return runner.latest


def test_a_file_session_ends_like_direct_steps(recording: Recording) -> None:
    direct = Session(SyncFeed(FileSource(recording, speed=MAX_SPEED)), SETTINGS)
    direct.step()
    expected = direct.snapshot()

    with file_session(recording, SETTINGS, speed=MAX_SPEED) as runner:
        found = finished(runner)

    assert found.source == expected.source
    assert list(found.taps) == list(expected.taps)
    for tap, view in found.taps.items():
        np.testing.assert_array_equal(view.values, expected.taps[tap].values, err_msg=tap)
    assert found.markers == expected.markers
    assert found.stream.progress.speed == MAX_SPEED


def test_the_model_loads_before_the_first_sample(rng: np.random.Generator, tmp_path: Path) -> None:
    recording = helpers.classify_recording(rng)
    helpers.fixture_model(tmp_path / "model.json", recording)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))

    path = tmp_path / "model.json"
    with file_session(recording, settings, speed=MAX_SPEED, model=path) as runner:
        snapshot = finished(runner)

    first = snapshot.messages[0]
    assert first.text.startswith("Model synthetic lda loaded")
    assert first.time_seconds is None
    assert snapshot.model.path == os.fspath(tmp_path / "model.json")
    assert snapshot.model.state is ModelState.RUNNING
    assert snapshot.model.predictions.ends[0] == pytest.approx(30.5)


def caught_up(runner: SessionRunner) -> Snapshot:
    """Wait until the runner's source has caught up to its start and return the snapshot."""

    def done() -> bool:
        latest = runner.latest
        return (
            latest is not None
            and latest.stream.progress.seek_to_seconds is None
            and latest.stream.backlog_seconds == 0.0
        )

    helpers.wait_for(done)
    return runner.latest


def test_a_session_can_start_paused_at_a_position(rng: np.random.Generator, tmp_path: Path) -> None:
    recording = helpers.classify_recording(rng)
    helpers.fixture_model(tmp_path / "model.json", recording)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))

    with file_session(
        recording,
        settings,
        speed=MAX_SPEED,
        model=tmp_path / "model.json",
        start_seconds=60.0,
        paused=True,
    ) as runner:
        snapshot = caught_up(runner)

    played = helpers.session_at(recording, 59.75, settings, [LoadModel(tmp_path / "model.json")])
    assert snapshot.stream.state is RunState.PAUSED
    assert snapshot.stream.newest_time == 59.75
    assert snapshot.markers == played.markers
    np.testing.assert_array_equal(snapshot.model.predictions.ends, played.model.predictions.ends)
    for tap, view in snapshot.taps.items():
        np.testing.assert_array_equal(view.values, played.taps[tap].values, err_msg=tap)


def test_a_file_spec_starts_at_0_and_playing() -> None:
    spec = FileSpec("run.nirs")

    assert (spec.start_seconds, spec.paused) == (0.0, False)


@pytest.mark.parametrize("start", [-1.0, float("nan"), float("inf")])
def test_a_file_spec_needs_a_finite_start_from_0(start: float) -> None:
    with pytest.raises(ValueError, match="start_seconds must be finite and ≥ 0"):
        FileSpec("run.nirs", start_seconds=start)


def test_a_file_spec_takes_a_path() -> None:
    spec = FileSpec(Path("recordings") / "run.nirs", MAX_SPEED)

    assert spec.path == os.fspath(Path("recordings") / "run.nirs")
    assert spec.speed == MAX_SPEED


def test_a_file_spec_needs_a_positive_speed() -> None:
    with pytest.raises(ValueError, match="speed must be > 0"):
        FileSpec("run.nirs", 0.0)


def test_opening_a_missing_file_names_it(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="missing.nirs"):
        open_session(FileSpec(tmp_path / "missing.nirs"), DEFAULT_SETTINGS)


def test_a_file_outside_a_dataset_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "run.snirf"
    path.write_text("not read", encoding="utf-8")

    with pytest.raises(ValueError, match="not inside a BIDS dataset"):
        open_session(FileSpec(path), DEFAULT_SETTINGS)


def test_a_recording_opens_with_its_markers_positions_and_age(
    recording: Recording, tmp_path: Path
) -> None:
    dataset = create_dataset(tmp_path / "study", "study")
    target = recording_path(dataset, "01", "motor", 1)
    import_recording(helpers.write_snirf(recording, tmp_path / "run.snirf"), target, age=30)

    with open_session(FileSpec(target, MAX_SPEED), SETTINGS) as runner:
        snapshot = finished(runner)

    assert snapshot.source.name == target.name
    assert snapshot.source.participant_age_years == 30
    assert snapshot.source.montage == recording.montage
    assert snapshot.markers == recording.markers
    assert "hb" in snapshot.taps


def test_a_replay_holds_out_the_time_a_model_was_trained_on(
    recording: Recording, tmp_path: Path
) -> None:
    dataset = create_dataset(tmp_path / "study", "study")
    target = recording_path(dataset, "01", "motor", 1)
    import_recording(helpers.write_snirf(recording, tmp_path / "run.snirf"), target)
    fitted = helpers.synthetic_model(recording)
    ref = RecordingRef("study", (("sub", "01"), ("task", "motor"), ("run", "01")))
    info = dataclasses.replace(fitted.info, training=(TrainedRecording(ref, 20.5, 60.0),))
    save_model(tmp_path / "held.json", Model(info, fitted.estimator))
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))

    with open_session(
        FileSpec(target, MAX_SPEED), settings, model=tmp_path / "held.json"
    ) as runner:
        model = finished(runner).model

    assert model.first_prediction_seconds == 70.5
    assert model.predictions.ends[0] == 70.5
    assert model.checks[-1].text == "trained on 20.5–60.0 s; predicts after it"


@pytest.mark.data
def test_s01r1_opens_and_replays(s01_nirs: Callable[[int], Path], tmp_path: Path) -> None:
    dataset = create_dataset(tmp_path / "study", "study")
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(s01_nirs(1), target)

    with open_session(FileSpec(target, MAX_SPEED), DEFAULT_SETTINGS) as runner:
        snapshot = finished(runner)

    assert snapshot.source.name == "sub-01_task-tapping_run-01_nirs.snirf"
    assert snapshot.stream.newest_time == pytest.approx(349.7, abs=0.1)
