"""Tests for session/model_slot.py, through a Session: chunk invariance, warm-up, blocking and
warnings, the model on the view's signal, held-out training time, window changes, bad pairs,
scoring and stopping."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.model import Model, RecordingRef, TrainedRecording, save_model
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score
from fnirs_analyses.core.baseline import (
    BaselineMarkers,
    BaselineRule,
    BaselineWindow,
    FirstSeconds,
)
from fnirs_analyses.core.events import Marker, MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, Preset
from fnirs_analyses.session.commands import (
    LoadModel,
    SetMarkers,
    SetPositions,
    SetPredictAlways,
    SetProcessingSampleRate,
    SetViewPreset,
    StopModel,
)
from fnirs_analyses.session.model_slot import ModelSlot
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import (
    NO_CLASS,
    CheckLevel,
    ExpectedNow,
    Level,
    ModelState,
    ModelStatus,
    Switch,
    SwitchKind,
)
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers

MARKERS = helpers.SYNTHETIC_MARKERS
TWO_SECONDS = [8] * 60  # 2 s chunks of the 120 s synthetic recording at 4 Hz
WINDOW = BaselineWindow(0.0, 20.0)
RUN_1 = RecordingRef("study", (("sub", "01"), ("run", "01")))
# The Reference stages without the band-pass: the filtered tap is Hb.
MINE = Preset("Mine", (*REFERENCE.stages[:2], replace(REFERENCE.stages[2], enabled=False)))


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(3))


@pytest.fixture(scope="module")
def fitted(recording: Recording) -> Model:
    return helpers.synthetic_model(recording)


@pytest.fixture(scope="module")
def model_path(fitted: Model, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("models") / "first_seconds.json"
    save_model(path, fitted)
    return path


@pytest.fixture(scope="module")
def markers_model(recording: Recording) -> Model:
    return helpers.synthetic_model(recording, rule=BaselineMarkers())


@pytest.fixture(scope="module")
def markers_model_path(markers_model: Model, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("models") / "markers.json"
    save_model(path, markers_model)
    return path


def settings_with(
    rule: BaselineRule, markers: MarkerMap = MARKERS, preset: Preset = REFERENCE
) -> SessionSettings:
    return SessionSettings(markers=markers, baseline_rule=rule, view_preset=preset)


def loaded(
    recording: Recording,
    sizes: Sequence[int],
    path: Path,
    settings: SessionSettings | None = None,
    recording_ref: RecordingRef | None = None,
) -> Session:
    """Return a session that loaded ``path`` in its first step, which drains the first chunk;
    ``recording_ref`` names the replayed recording in its dataset."""
    session = Session(
        helpers.recording_feed(recording, sizes),
        settings or settings_with(FirstSeconds(20.0)),
        recording_ref=recording_ref,
    )
    session.step([LoadModel(path)])
    return session


def steps(session: Session, count: int) -> ModelStatus:
    for _ in range(count):
        session.step()
    return session.snapshot().model


def live_oracle(
    fitted: Model,
    recording: Recording,
    window: BaselineWindow = WINDOW,
    imputed: Collection[str] = (),
    processing_sample_rate_hz: float | None = None,
    preset: Preset = REFERENCE,
) -> Predictions:
    """Return the predictions of a LiveModel pushed, at once, the whole recording's tap as a
    session viewing ``preset`` computes it."""
    context = PipelineContext.of(recording, window, processing_sample_rate_hz)
    pipeline = Pipeline.build(preset, context)
    times = recording.times - recording.times[0]
    tap = fitted.info.feature_input.tap
    model = LiveModel(fitted, pipeline.tap(tap).channels, window.end)
    model.set_imputed_pairs(imputed)
    return model.push(times, pipeline.push(times, recording.intensities)[tap])


def assert_same_predictions(found: Predictions, expected: Predictions) -> None:
    np.testing.assert_array_equal(found.ends, expected.ends)
    np.testing.assert_array_equal(found.probabilities, expected.probabilities)


def texts(session: Session, level: Level | None = None) -> list[str]:
    messages = session.snapshot().messages
    return [m.text for m in messages if level is None or m.level == level]


# ---------------------------------------------------------------------------
# predictions
# ---------------------------------------------------------------------------


def test_every_chunking_gives_the_live_model_predictions(
    recording: Recording, fitted: Model, model_path: Path
) -> None:
    expected = live_oracle(fitted, recording)
    assert len(expected) == 90

    for name, sizes in {"one chunk": [480], **helpers.chunkings(480, seed=0)}.items():
        model = steps(loaded(recording, sizes, model_path), len(sizes))
        try:
            assert_same_predictions(model.predictions, expected)
        except AssertionError as error:
            raise AssertionError(f"{name}: {error}") from error


def packet_sizes(recording: Recording, packet_seconds: float) -> list[int]:
    """Return the sample count of each ``packet_seconds`` packet of file time, as FileSource cuts
    them."""
    packets = np.floor((recording.times - recording.times[0]) / packet_seconds).astype(int)
    return np.bincount(packets).tolist()


def test_packet_size_never_changes_taps_quality_predictions_or_scores(
    tmp_path: Path,
) -> None:
    # At 10 Hz, 0.25 s packets hold 3 or 2 samples, unlike single samples or the whole file.
    rng = np.random.default_rng(11)
    synthetic = helpers.synthetic_recording(sfreq=10.0, noise=0.002, pulse_amplitude=0.01, rng=rng)
    recording = helpers.as_recording(synthetic)
    path = tmp_path / "model.json"
    helpers.fixture_model(path, recording, rule=BaselineMarkers())
    n = len(recording.times)
    results = {}
    for name, sizes in {
        "one sample": [1] * n,
        "0.25 s": packet_sizes(recording, 0.25),
        "the whole file": [n],
    }.items():
        session = loaded(recording, sizes, path, settings_with(BaselineMarkers()))
        steps(session, len(sizes))
        results[name] = session.snapshot()

    whole = results.pop("the whole file")
    assert len(whole.model.predictions) > 0 and whole.model.scores is not None
    for name, snapshot in results.items():
        assert snapshot.taps.keys() == whole.taps.keys(), name
        for tap, view in whole.taps.items():
            np.testing.assert_array_equal(snapshot.taps[tap].values, view.values, err_msg=name)
        found, expected = snapshot.quality.baseline, whole.quality.baseline
        assert (found.window, found.flags) == (expected.window, expected.flags), name
        for metric in ("cv_percent", "sci", "cardiac_percent"):
            np.testing.assert_array_equal(
                getattr(found.metrics, metric), getattr(expected.metrics, metric), err_msg=name
            )
        assert_same_predictions(snapshot.model.predictions, whole.model.predictions)
        np.testing.assert_array_equal(
            snapshot.model.scores.trials.predicted, whole.model.scores.trials.predicted
        )
        assert snapshot.model.scores.blocks == whole.model.scores.blocks, name


def test_warming_up_until_the_first_window_is_full(recording: Recording, model_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, model_path)
    model = steps(session, 14)  # newest sample 29.75 s

    assert model.state is ModelState.WARMING_UP
    assert model.first_end_seconds == 30.5
    assert len(model.predictions) == 0
    assert model.now is None
    assert "First prediction at 30.5 s" not in texts(session)

    model = steps(session, 1)  # newest sample 31.75 s

    assert model.state is ModelState.RUNNING
    np.testing.assert_array_equal(model.predictions.ends, [30.5, 31.5])
    assert model.now.end_seconds == 31.5
    assert texts(session).count("First prediction at 30.5 s") == 1


def test_the_first_end_is_unknown_until_the_protocol_baseline_resolves(
    recording: Recording, markers_model_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, markers_model_path, settings_with(BaselineMarkers()))

    assert session.snapshot().model.first_end_seconds is None
    assert session.snapshot().model.state is ModelState.WARMING_UP

    model = steps(session, 10)  # the 20.0 s marker arrives

    assert model.first_end_seconds == 30.5


def test_the_newest_prediction_and_how_long_it_held(recording: Recording, model_path: Path) -> None:
    model = steps(loaded(recording, [480], model_path), 1)
    predictions = model.predictions
    predicted = predictions.predicted
    changes = np.flatnonzero(predicted[1:] != predicted[:-1])

    assert model.now.end_seconds == 119.5
    assert model.now.predicted == predicted[-1]
    assert model.now.probability == predictions.probabilities[-1, predicted[-1]]
    assert model.now.since_seconds == predictions.ends[changes[-1] + 1]
    assert np.isnan(model.now.lag_seconds)  # a scripted feed doesn't stamp arrivals


# ---------------------------------------------------------------------------
# checks and rebuilds
# ---------------------------------------------------------------------------


def test_a_failed_check_blocks_the_model_until_it_passes(
    recording: Recording, fitted: Model, model_path: Path
) -> None:
    unpositioned = replace(recording, montage=None)
    session = loaded(unpositioned, TWO_SECONDS, model_path)
    model = steps(session, 60)

    assert model.state is ModelState.BLOCKED
    assert model.blocked_reason.startswith("Processing: ")
    failed = [check.name for check in model.checks if check.level is CheckLevel.FAILED]
    assert failed == ["Processing"]
    assert len(model.predictions) == 0
    assert texts(session, Level.WARNING).count(f"Model blocked: {model.blocked_reason}") == 1

    session.step([SetPositions(recording.montage)])
    model = session.snapshot().model

    assert model.state is ModelState.RUNNING
    assert model.blocked_reason is None
    assert_same_predictions(model.predictions, live_oracle(fitted, recording))
    assert "Model checks pass" in texts(session, Level.INFO)


def test_another_baseline_rule_warns_and_the_model_runs(
    recording: Recording, model_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, model_path, settings_with(BaselineMarkers()))
    model = steps(session, 60)

    assert model.state is ModelState.RUNNING
    warned = [check.name for check in model.checks if check.level is CheckLevel.WARNING]
    assert warned == ["Baseline rule"]
    warning = "Model check Baseline rule: baseline markers; trained with first 20 s"
    assert texts(session, Level.WARNING).count(warning) == 1


def test_a_view_preset_change_continues_on_the_new_signal(
    recording: Recording, fitted: Model, model_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, model_path)
    issued = steps(session, 24).predictions.probabilities.copy()

    session.step([SetViewPreset(MINE)])
    model = steps(session, 35)

    later = live_oracle(fitted, recording, preset=MINE)
    np.testing.assert_array_equal(model.predictions.probabilities[: len(issued)], issued)
    np.testing.assert_array_equal(
        model.predictions.probabilities[len(issued) :], later.probabilities[len(issued) :]
    )
    assert not np.array_equal(issued, later.probabilities[: len(issued)])
    assert model.state is ModelState.RUNNING
    assert "Model check Preset: Mine is shown; trained with Reference" in texts(
        session, Level.WARNING
    )


def trained_on(fitted: Model, path: Path, until: float, ref: RecordingRef = RUN_1) -> Path:
    """Save ``fitted`` as trained on ``ref`` from 20.5 s to ``until``; return the path."""
    info = replace(fitted.info, training=(TrainedRecording(ref, 20.5, until),))
    save_model(path, Model(info, fitted.estimator))
    return path


def test_a_model_predicts_only_after_the_time_it_was_trained_on(
    recording: Recording, fitted: Model, tmp_path: Path
) -> None:
    path = trained_on(fitted, tmp_path / "held.json", until=60.0)
    session = loaded(recording, TWO_SECONDS, path, recording_ref=RUN_1)
    warming = session.snapshot().model
    model = steps(session, 60)

    everything = live_oracle(fitted, recording)
    later = everything.ends >= 70.0  # the trained span's end + W
    assert (warming.first_end_seconds, warming.first_prediction_seconds) == (30.5, 70.5)
    np.testing.assert_array_equal(model.predictions.ends, everything.ends[later])
    np.testing.assert_array_equal(model.predictions.probabilities, everything.probabilities[later])
    assert model.checks[-1].text == "trained on 20.5–60.0 s; predicts after it"
    assert "First prediction at 70.5 s" in texts(session, Level.INFO)
    # A block that ended before the first prediction isn't scored.
    blocks = model.scores.blocks.blocks
    assert blocks[0].marker.time == 70.0
    assert all(block.next_onset is None or block.next_onset > 70.5 for block in blocks)


def test_a_rebuild_after_held_out_predictions_issues_no_end_twice(
    recording: Recording, fitted: Model, tmp_path: Path
) -> None:
    path = trained_on(fitted, tmp_path / "held.json", until=40.0)
    session = loaded(recording, TWO_SECONDS, path, recording_ref=RUN_1)
    issued = steps(session, 30).predictions.ends.copy()

    session.step([SetViewPreset(MINE)])
    ends = steps(session, 30).predictions.ends

    assert issued[0] == 50.5
    np.testing.assert_array_equal(ends[: len(issued)], issued)
    assert np.all(np.diff(ends) > 0)


def test_a_model_trained_on_the_whole_recording_is_blocked(
    recording: Recording, fitted: Model, tmp_path: Path
) -> None:
    path = trained_on(fitted, tmp_path / "whole.json", until=115.0)
    session = loaded(recording, TWO_SECONDS, path, recording_ref=RUN_1)
    model = steps(session, 60)

    assert model.state is ModelState.BLOCKED
    assert model.blocked_reason == (
        "Training data: trained on all of study sub-01 run-01, 20.5–115.0 s"
    )
    assert len(model.predictions) == 0


@pytest.mark.parametrize(
    "replayed",
    [
        RecordingRef("other", RUN_1.entities),
        RecordingRef("study", (("sub", "01"), ("run", "02"))),
        None,
    ],
)
def test_another_recording_is_not_held_out(
    replayed: RecordingRef | None, recording: Recording, fitted: Model, tmp_path: Path
) -> None:
    path = trained_on(fitted, tmp_path / "whole.json", until=115.0)
    session = loaded(recording, TWO_SECONDS, path, recording_ref=replayed)
    model = steps(session, 60)

    assert_same_predictions(model.predictions, live_oracle(fitted, recording))
    assert model.checks[-1].text == "not trained on this recording"
    assert model.first_prediction_seconds == model.first_end_seconds == 30.5


def test_issued_predictions_survive_a_window_change(
    recording: Recording, markers_model: Model, markers_model_path: Path
) -> None:
    # Without the 20.0 s marker the baseline markers run to the 30.0 s marker. That marker
    # arrives late, with the chunk at 50 s.
    chunks = helpers.recording_chunks(recording, TWO_SECONDS)
    late = chunks[10]
    chunks[10] = replace(
        late, marker_times=late.marker_times[:0], marker_values=late.marker_values[:0]
    )
    chunks[25] = replace(
        chunks[25], marker_times=late.marker_times, marker_values=late.marker_values
    )
    session = Session(
        helpers.ScriptedFeed(FileSource(recording).info, chunks), settings_with(BaselineMarkers())
    )
    session.step([LoadModel(markers_model_path)])
    model = steps(session, 24)  # through the chunk at 48 s
    np.testing.assert_array_equal(model.predictions.ends, np.arange(40.5, 50.0))
    issued = model.predictions.probabilities.copy()

    model = steps(session, 35)

    early = live_oracle(markers_model, recording, BaselineWindow(0.0, 30.0))
    later = live_oracle(markers_model, recording, WINDOW)
    np.testing.assert_array_equal(model.predictions.ends, np.arange(40.5, 120.0))
    np.testing.assert_array_equal(model.predictions.probabilities[:10], issued)
    np.testing.assert_array_equal(model.predictions.probabilities[:10], early.probabilities[:10])
    np.testing.assert_array_equal(model.predictions.probabilities[10:], later.probabilities[20:])
    assert any(text.startswith("Baseline changed to 0.0–20.0 s") for text in texts(session))


def test_a_ts_rate_change_rebuilds_the_model_and_keeps_issued_predictions(
    recording: Recording, tmp_path: Path
) -> None:
    aged = replace(recording, participant_age_years=30)
    fitted = helpers.synthetic_model(aged, preset=TS_INSPIRED)
    save_model(tmp_path / "ts.json", fitted)
    settings = settings_with(FirstSeconds(20.0), preset=TS_INSPIRED)
    session = loaded(aged, TWO_SECONDS, tmp_path / "ts.json", settings)
    issued = steps(session, 24).predictions.probabilities.copy()

    session.step([SetProcessingSampleRate(4.5)])
    model = steps(session, 35)

    later = live_oracle(fitted, aged, processing_sample_rate_hz=4.5, preset=TS_INSPIRED)
    np.testing.assert_array_equal(model.predictions.probabilities[: len(issued)], issued)
    np.testing.assert_array_equal(
        model.predictions.probabilities[len(issued) :], later.probabilities[len(issued) :]
    )
    assert not np.array_equal(issued, later.probabilities[: len(issued)])


def test_a_ts_view_cant_run_the_model_without_the_age(recording: Recording, tmp_path: Path) -> None:
    aged = replace(recording, participant_age_years=30)
    fitted = helpers.synthetic_model(aged, preset=TS_INSPIRED)
    save_model(tmp_path / "ts.json", fitted)
    settings = settings_with(FirstSeconds(20.0), preset=TS_INSPIRED)
    session = loaded(recording, TWO_SECONDS, tmp_path / "ts.json", settings)
    model = steps(session, 24)

    assert model.state is ModelState.BLOCKED
    assert "needs the participant's age" in model.blocked_reason


def test_bad_pairs_are_filled_in(fitted: Model, model_path: Path) -> None:
    recording = helpers.classify_recording(np.random.default_rng(4), uncoupled_pairs=(2,))
    session = loaded(recording, TWO_SECONDS, model_path)
    model = steps(session, 60)

    assert model.channels.imputed == ("S2_D2",)
    assert model.channels.flags_known
    assert "Model fills bad channels from training statistics: S2_D2" in texts(
        session, Level.WARNING
    )
    expected = live_oracle(fitted, recording, imputed={"S2_D2"})
    assert_same_predictions(model.predictions, expected)
    unmasked = live_oracle(fitted, recording)
    assert not np.array_equal(expected.probabilities, unmasked.probabilities)


# ---------------------------------------------------------------------------
# scoring
# ---------------------------------------------------------------------------


def test_scores_come_from_the_predictions_and_markers(
    recording: Recording, model_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, model_path)
    model = steps(session, 60)
    snapshot = session.snapshot()

    classes = helpers.REST_VS_TASK
    expected = score(model.predictions, classes, MARKERS.translate(snapshot.markers))
    assert model.scoring_off is None
    np.testing.assert_array_equal(model.scores.trials.predicted, expected.trials.predicted)
    np.testing.assert_array_equal(
        model.scores.trials.balanced_accuracy, expected.trials.balanced_accuracy
    )
    assert model.scores.blocks == expected.blocks
    assert model.expected == ExpectedNow(119.5, classes.index_of("rest"), Marker(105.0, "2"))
    assert model.behaviour is not None


@pytest.mark.parametrize("delay_seconds", [0.0, 2.0, 5.0, 10.0])
def test_a_switch_before_onset_plus_delay_is_found(fitted: Model, delay_seconds: float) -> None:
    # Task from 20 s, rest from 30 s; the prediction turns to task 2 s after the onset, whatever
    # delay the model was trained with.
    window = replace(fitted.info.window, delay_seconds=delay_seconds)
    model = Model(replace(fitted.info, window=window), fitted.estimator)
    ends = np.arange(15.0, 40.0)
    predicted = np.where((ends >= 22) & (ends < 32), 1, 0)
    n = len(ends)
    predictions = Predictions(ends, np.eye(2)[predicted], np.full(n, np.nan), np.full(n, np.nan))
    slot = ModelSlot(model, "m.json", lambda level, text: None)
    slot._log.append(predictions)

    status = slot.status(MARKERS, (Marker(20.0, "3"), Marker(30.0, "2")))

    first, second = status.scores.blocks.blocks
    assert first.switch == Switch(SwitchKind.SECONDS, 2.0)
    assert second.switch == Switch(SwitchKind.SECONDS, 2.0)


def test_scores_are_cached_until_something_changes(recording: Recording, model_path: Path) -> None:
    session = loaded(recording, [480], model_path)
    session.step()

    first, second = session.snapshot().model, session.snapshot().model

    assert second.scores is first.scores
    assert second.behaviour is first.behaviour


def test_without_mapped_markers_scoring_is_off(recording: Recording, model_path: Path) -> None:
    session = loaded(recording, [480], model_path, settings_with(FirstSeconds(20.0), MarkerMap()))
    model = steps(session, 1)

    assert model.scoring_off == (
        "No marker name matches the model's labels (rest, task): scoring off; map the marker "
        "values in Session"
    )
    assert model.scores is None
    assert model.expected is None
    # No marker is in a class, so the gated model never predicts.
    assert model.gated
    assert len(model.predictions) == 0
    assert model.behaviour is None
    assert model.state is ModelState.BETWEEN_TRIALS


def test_without_markers_scoring_is_off_and_every_window_is_predicted(
    recording: Recording, model_path: Path, fitted: Model
) -> None:
    unmarked = replace(recording, markers=())
    model = steps(loaded(unmarked, [480], model_path), 1)

    assert model.scoring_off == "No markers: scoring off"
    assert model.scores is None
    assert not model.gated
    assert_same_predictions(model.predictions, live_oracle(fitted, unmarked))
    assert model.state is ModelState.RUNNING
    assert model.behaviour.share.sum() == pytest.approx(1.0)


# The rest blocks (value 2) named "pause", in no class: task trials 20–30, 45–55, 70–80, 95–105.
ONLY_TASK = MarkerMap(
    (
        MarkerEntry("1", "baseline", Role.BASELINE),
        MarkerEntry("2", "pause", Role.REST),
        MarkerEntry("3", "task", Role.TASK),
    )
)


def test_with_markers_the_model_predicts_only_during_trials(
    recording: Recording, model_path: Path, fitted: Model
) -> None:
    session = loaded(
        recording, TWO_SECONDS, model_path, settings_with(FirstSeconds(20.0), ONLY_TASK)
    )
    states = []
    for _ in TWO_SECONDS:
        session.step()
        states.append((session.snapshot().stream.newest_time, session.snapshot().model.state))
    model = session.snapshot().model

    every = live_oracle(fitted, recording)
    during = ((every.ends >= 45) & (every.ends < 55)) | ((every.ends >= 70) & (every.ends < 80))
    during |= (every.ends >= 95) & (every.ends < 105)
    np.testing.assert_array_equal(model.predictions.ends, every.ends[during])
    np.testing.assert_array_equal(model.predictions.probabilities, every.probabilities[during])
    in_pause = [state for newest, state in states if 60 <= newest < 70]
    in_task = [state for newest, state in states if 72 <= newest < 80]
    assert set(in_pause) == {ModelState.BETWEEN_TRIALS}
    assert set(in_task) == {ModelState.RUNNING}
    # "since" starts at the trial: the task run before (95.5 s on) doesn't reach back to 79.5 s.
    assert model.now.since_seconds >= 95.5
    assert all(block.expected == 1 for block in model.scores.blocks.blocks)


def test_markers_named_after_a_class_label_are_scored_without_a_map(
    recording: Recording, model_path: Path
) -> None:
    named = {"2": "rest", "3": "task"}
    renamed = replace(
        recording,
        markers=tuple(Marker(m.time, named.get(m.value, m.value)) for m in recording.markers),
    )
    session = loaded(renamed, [480], model_path, settings_with(FirstSeconds(20.0), MarkerMap()))
    model = steps(session, 1)

    assert model.scoring_off is None
    assert model.scores is not None


def test_predict_always_predicts_every_window_and_switches_for_later_windows(
    recording: Recording, model_path: Path, fitted: Model
) -> None:
    settings = settings_with(FirstSeconds(20.0), ONLY_TASK)
    session = loaded(recording, TWO_SECONDS, model_path, settings)
    for _ in range(29):  # up to 60 s, during trials only
        session.step()
    gated = session.snapshot().model
    session.step([SetPredictAlways(True)])
    for _ in TWO_SECONDS:
        session.step()
    model = session.snapshot().model

    every = live_oracle(fitted, recording)
    assert gated.gated and not gated.predict_always
    assert (not model.gated, model.predict_always) == (True, True)
    assert model.state is ModelState.RUNNING  # 105–120 s is a pause, but it predicts anyway
    early = model.predictions.ends < 59.0
    in_task = (every.ends >= 45) & (every.ends < 55)
    np.testing.assert_array_equal(model.predictions.ends[early], every.ends[in_task])
    late = model.predictions.ends > 63.0
    np.testing.assert_array_equal(model.predictions.ends[late], every.ends[every.ends > 63.0])
    # Scores still count the task trials only.
    assert set(model.scores.trials.expected) == {1}


def test_predict_always_carries_over_to_a_model_loaded_later(
    recording: Recording, model_path: Path, fitted: Model
) -> None:
    session = Session(
        helpers.recording_feed(recording, [480]), settings_with(FirstSeconds(20.0), ONLY_TASK)
    )
    session.step([SetPredictAlways(True), LoadModel(model_path)])
    model = steps(session, 1)

    assert model.predict_always and not model.gated
    assert_same_predictions(model.predictions, live_oracle(fitted, recording))


def test_a_marker_map_change_rescores_without_reprocessing(
    recording: Recording, model_path: Path
) -> None:
    session = loaded(recording, [480], model_path)
    before = steps(session, 1)

    session.step([SetMarkers(ONLY_TASK)])
    after = session.snapshot().model

    assert before.expected.expected != NO_CLASS
    assert after.expected.expected == NO_CLASS
    assert len(after.scores.trials.onsets) < len(before.scores.trials.onsets)
    assert np.shares_memory(after.predictions.probabilities, before.predictions.probabilities)
    np.testing.assert_array_equal(after.predictions.ends, before.predictions.ends)


def test_a_lost_baseline_window_makes_the_model_wait(
    recording: Recording, markers_model_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, markers_model_path, settings_with(BaselineMarkers()))
    issued = steps(session, 24).predictions.ends.copy()

    session.step([SetMarkers(MarkerMap())])
    model = steps(session, 5)

    assert model.state is ModelState.WAITING
    assert model.first_end_seconds is None
    np.testing.assert_array_equal(model.predictions.ends, issued)
    assert (
        texts(session, Level.WARNING).count(
            "Model waits for the baseline; no predictions until it is found"
        )
        == 1
    )

    session.step([SetMarkers(MARKERS)])
    model = steps(session, 5)

    assert model.state is ModelState.RUNNING
    np.testing.assert_array_equal(model.predictions.ends[: len(issued)], issued)
    assert len(model.predictions) > len(issued)
    assert np.all(np.diff(model.predictions.ends) > 0)


def test_stopped_wins_over_waiting(recording: Recording, markers_model_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, markers_model_path, settings_with(BaselineMarkers()))
    steps(session, 24)

    session.step([SetMarkers(MarkerMap())])
    session.step([StopModel()])

    assert session.snapshot().model.state is ModelState.STOPPED


# ---------------------------------------------------------------------------
# stopping and snapshots
# ---------------------------------------------------------------------------


def test_a_stopped_model_keeps_its_predictions(recording: Recording, model_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, model_path)
    steps(session, 24)
    issued = len(session.snapshot().model.predictions)

    session.step([StopModel()])
    model = steps(session, 30)

    assert model.state is ModelState.STOPPED
    assert len(model.predictions) == issued == 20
    assert "Model stopped" in texts(session, Level.INFO)


def test_model_arrays_are_stable_read_only_views(recording: Recording, model_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, model_path)
    early = steps(session, 20).predictions
    copies = early.ends.copy(), early.probabilities.copy()

    steps(session, 39)

    np.testing.assert_array_equal(early.ends, copies[0])
    np.testing.assert_array_equal(early.probabilities, copies[1])
    assert not early.probabilities.flags.writeable
    assert not early.ends.flags.writeable
