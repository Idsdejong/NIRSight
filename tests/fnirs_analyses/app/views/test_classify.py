"""Tests for app/views/classify: the Classify view in each state, from synthetic sessions.

The synthetic recording has a baseline block (value 1) from 0 s, then task (3) and rest (2)
blocks; the synthetic model is LDA rest vs task with a 10 s window, 1 s step and 5 s delay.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.theme import DATA_COLORS, NEUTRAL_CLASS
from fnirs_analyses.app.views.classify import classify_view
from fnirs_analyses.app.views.classify.now import ExpectedLine, NowKind
from fnirs_analyses.app.views.classify.scores import scores_view
from fnirs_analyses.app.views.classify.strip import strip_view
from fnirs_analyses.app.views.common import Definition, Status
from fnirs_analyses.classify.model import Model, RecordingRef, TrainedRecording
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import behaviour, objective_trials
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineRule, FirstSeconds
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.presets import TS_INSPIRED
from fnirs_analyses.session.commands import LoadModel, SetMarkers, SetPredictAlways, StopModel
from fnirs_analyses.session.model_slot import ModelSlot
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelStatus, Snapshot
from tests.fnirs_analyses import helpers

MARKERS = helpers.SYNTHETIC_MARKERS
FIRST_20 = SessionSettings(MARKERS, FirstSeconds(20.0))
BY_MARKERS = SessionSettings(MARKERS, BaselineMarkers())
SEED = 20251028


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(SEED))


def model_file(
    tmp_path_factory: pytest.TempPathFactory, recording: Recording, rule: BaselineRule
) -> Path:
    folder = tmp_path_factory.mktemp("models") / "model.json"
    helpers.fixture_model(folder, recording, rule=rule)
    return folder


@pytest.fixture(scope="module")
def first_20_model(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    return model_file(tmp_path_factory, recording, FirstSeconds(20.0))


@pytest.fixture(scope="module")
def markers_model(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    return model_file(tmp_path_factory, recording, BaselineMarkers())


def with_model(
    recording: Recording, seconds: float, settings: SessionSettings, model: Path
) -> Snapshot:
    return helpers.session_at(recording, seconds, settings, [LoadModel(model)])


# no model


def test_without_a_model_only_the_now_card_shows(recording: Recording) -> None:
    view = classify_view(helpers.session_at(recording, 50.0, FIRST_20))

    assert view.context == "synthetic at 50.0 s"
    assert view.now.kind is NowKind.NO_MODEL
    assert view.now.headline == "No model"
    assert (view.checks, view.strip, view.scores) == (None, None, None)
    assert view.sidebar.model_name == "No model loaded"
    assert not view.sidebar.can_stop


# warm-up


def test_warm_up_under_first_seconds(recording: Recording, first_20_model: Path) -> None:
    now = classify_view(with_model(recording, 12.0, FIRST_20, first_20_model)).now

    assert now.kind is NowKind.WARMING_UP
    assert now.subline == "first prediction at 30.5 s"
    assert now.progress == pytest.approx(12.0 / 30.5)
    assert now.definitions == (
        Definition("Baseline", "12.0 of 20.0 s", "· first 20 s"),
        Definition("First window", "fills from 20.5 to 30.5 s"),
    )
    assert now.note == "No prediction until the baseline and the first 10 s window are full."


def test_a_model_trained_on_the_recording_warms_up_until_after_that_time(
    recording: Recording, tmp_path: Path
) -> None:
    ref = RecordingRef("study", (("sub", "01"), ("run", "01")))
    training = (TrainedRecording(ref, 20.5, 60.0),)
    path = helpers.fixture_model(tmp_path / "m.json", recording, training=training)
    feed = helpers.recording_feed(recording, [160, 320])  # 40 s, then the rest
    session = Session(feed, FIRST_20, recording_ref=ref, background_fits=False)

    session.step([LoadModel(path)])
    warming = classify_view(session.snapshot()).now
    session.step()
    predicting = classify_view(session.snapshot()).now

    assert warming.subline == "first prediction at 70.5 s"
    assert warming.definitions[1] == Definition("First window", "fills from 60.5 to 70.5 s")
    assert warming.note == (
        "The model was trained on this recording: no prediction until a 10 s window after the "
        "time trained on is full."
    )
    assert predicting.definitions[0] == Definition(
        "Predicting",
        "every 1 s during trials since 70.5 s",
        "· after the time trained on and a 10 s window",
    )


def test_warm_up_before_the_baseline_marker(recording: Recording, markers_model: Path) -> None:
    late = dataclasses.replace(recording, markers=recording.markers[1:])

    now = classify_view(with_model(late, 10.0, BY_MARKERS, markers_model)).now

    assert now.subline == "waiting for marker 1 · baseline"
    assert now.progress is None


def test_warm_up_after_the_baseline_marker_waits_for_the_next_one(
    recording: Recording, markers_model: Path
) -> None:
    now = classify_view(with_model(recording, 10.0, BY_MARKERS, markers_model)).now

    assert now.subline == "first prediction once the baseline ends at the next other marker"
    assert now.progress is None
    assert now.definitions == (
        Definition("Baseline", "10.0 s since 1 · baseline", "· ends at the next other marker"),
    )


def test_warm_up_once_the_baseline_markers_are_known(
    recording: Recording, markers_model: Path
) -> None:
    now = classify_view(with_model(recording, 25.0, BY_MARKERS, markers_model)).now

    assert now.subline == "first prediction at 30.5 s"
    assert now.definitions[0] == Definition(
        "Baseline", "0.0–20.0 s", "· baseline markers, 1 · baseline"
    )


def test_warm_up_under_the_markers_rule_needs_a_baseline_role(
    recording: Recording, markers_model: Path
) -> None:
    settings = SessionSettings(MarkerMap(), BaselineMarkers())

    now = classify_view(with_model(recording, 10.0, settings, markers_model)).now

    assert now.kind is NowKind.WARMING_UP
    assert now.subline == "no marker has the baseline role: map one in Session, or use first N s"


# running


@pytest.fixture(scope="module")
def running(recording: Recording, first_20_model: Path) -> Snapshot:
    return with_model(recording, 60.0, FIRST_20, first_20_model)


def test_running_shows_the_prediction_and_the_expected_class(running: Snapshot) -> None:
    view = classify_view(running)
    now, model = view.now, running.model

    assert now.kind is NowKind.PREDICTING
    assert now.headline == model.info.classes.names[model.now.predicted]
    assert now.probability == f"P {model.now.probability:.2f}"
    assert now.since == f"since {model.now.since_seconds:.1f} s"
    # The newest end is 59.5 s, and the marker in force there is the 55.0 s rest marker.
    assert now.expected.class_name == "rest"
    assert now.expected.detail == "marker 2 · rest at 55.0 s"
    matches = now.headline == "rest"
    assert (now.expected.status, now.expected.verdict) == (
        (Status.GOOD, "matches") if matches else (Status.BAD, "differs")
    )
    assert now.definitions == (
        Definition(
            "Predicting",
            "every 1 s during trials since 30.5 s",
            "· after the baseline (0.0–20.0 s) and the first 10 s window",
        ),
    )


def test_running_lists_the_model_in_the_sidebar(running: Snapshot) -> None:
    sidebar = classify_view(running).sidebar

    assert sidebar.model_name == "synthetic lda"
    assert sidebar.definitions[0] == Definition("Classes", "rest ← rest\ntask ← task")
    assert Definition("Window", "10 s, step 1 s") in sidebar.definitions
    assert Definition("Label delay", "0 s") in sidebar.definitions
    assert Definition("Trained on", "–") in sidebar.definitions
    assert (sidebar.state, sidebar.can_stop) == ("Running", True)
    assert sidebar.scoring.startswith("Uses the markers, named by the marker map.")
    assert classify_view(running).context == "synthetic at 60.0 s"


def test_the_training_data_shows_in_the_sidebar_and_the_context(
    recording: Recording, tmp_path: Path
) -> None:
    run_1 = RecordingRef("tapping", (("sub", "01"), ("run", "01")))
    run_2 = RecordingRef("tapping", (("sub", "01"), ("run", "02")))
    training = (TrainedRecording(run_1, 20.5, 100.0), TrainedRecording(run_2, 20.5, 541.25))
    path = helpers.fixture_model(tmp_path / "m.json", recording, training=training)

    view = classify_view(with_model(recording, 40.0, FIRST_20, path))

    assert (
        Definition(
            "Trained on",
            "tapping sub-01 run-01, 20.5–100.0 s\ntapping sub-01 run-02, 20.5–541.2 s",
        )
        in view.sidebar.definitions
    )
    assert view.context == (
        "synthetic at 40.0 s · model trained on tapping sub-01 run-01, tapping sub-01 run-02"
    )


def test_running_checks_pass_and_the_flags_are_known(running: Snapshot) -> None:
    lines = classify_view(running).checks.lines

    assert [line.label for line in lines[:8]] == [
        "Channels",
        "Wavelengths",
        "Rate",
        "Baseline rule",
        "Preset",
        "Processing rate",
        "Processing",
        "Training data",
    ]
    assert all(line.status is Status.GOOD for line in lines[:8])
    assert lines[8].value == "none in use · flags from the baseline"
    assert [line.label for line in lines[-2:]] == ["Lag", "Backlog"]


def test_running_scores(running: Snapshot) -> None:
    scores = classify_view(running).scores
    trials = running.model.scores.trials

    assert scores.off is None
    assert scores.up_to == "up to 60.0 s"
    assert scores.tiles[0].suffix == "chance 0.50"
    assert scores.tiles[0].sub_caption == (
        f"mean over t = 1–10 s since onset, up to {objective_trials(trials)} trials"
    )
    assert scores.confusion_note == "rows = expected class · pooled over t = 1–10 s since onset"
    assert [cell.text for cell in scores.confusion.columns] == [
        "Expected",
        "Predicted rest",
        "Predicted task",
        "Recall",
    ]
    assert [row.cells[0].text for row in scores.confusion.rows] == ["rest", "task"]
    assert scores.blocks.rows[0].cells[1].text in ("rest", "task")


def test_running_scores_show_the_accuracy_since_onset(running: Snapshot) -> None:
    trials = running.model.scores.trials

    scores = classify_view(running).scores

    accuracy, chance = scores.trials.curves
    assert scores.trials is classify_view(running).scores.trials  # the card sees no change
    assert scores.trials.x_range == (-5.0, 15.0)
    assert scores.trials.y_range == (0.0, 1.0)
    np.testing.assert_array_equal(accuracy.x, trials.times_seconds)
    np.testing.assert_array_equal(accuracy.y, trials.balanced_accuracy)
    assert chance.dashed
    np.testing.assert_array_equal(chance.y, np.full(len(trials.times_seconds), 0.5))
    assert scores.trials_note.endswith(f"up to {trials.n_trials.max()} trials")


# the label delay decides what a model learns, and nothing that is graded


def model_with_delay(fitted: Model, delay_seconds: float) -> Model:
    window = dataclasses.replace(fitted.info.window, delay_seconds=delay_seconds)
    return Model(dataclasses.replace(fitted.info, window=window), fitted.estimator)


def graded_by_a_slot(model: Model, predictions: Predictions, snapshot: Snapshot) -> ModelStatus:
    """Return ``model``'s status once it has issued exactly ``predictions``, scored against the
    markers of ``snapshot``."""
    slot = ModelSlot(model, "m.json", lambda level, text: None)
    slot._log.append(predictions)
    return slot.status(snapshot.settings.markers, snapshot.markers)


def test_the_label_delay_does_not_change_what_the_app_grades(
    running: Snapshot, recording: Recording
) -> None:
    fitted = helpers.synthetic_model(recording)
    n = len(running.model.predictions)
    # Predictions of its own, so a class changes at another time than the markers do.
    ends = running.model.predictions.ends
    chosen = np.where((ends % 20) < 12, 1, 0)
    predictions = Predictions(ends, np.eye(2)[chosen], np.full(n, np.nan), np.full(n, np.nan))
    colors = (NEUTRAL_CLASS, DATA_COLORS[0])

    graded = [
        graded_by_a_slot(model_with_delay(fitted, delay), predictions, running)
        for delay in (0.0, 2.0, 5.0, 12.0)
    ]

    first = scores_view(running, graded[0], colors)
    first_strip = strip_view(running, graded[0], colors)
    assert first.tiles[0].number != "–"
    for status in graded[1:]:
        view = scores_view(running, status, colors)
        assert view.tiles == first.tiles
        assert view.confusion == first.confusion
        assert view.blocks == first.blocks
        assert status.scores.blocks == graded[0].scores.blocks
        assert status.scores.blocks.switch_seconds == graded[0].scores.blocks.switch_seconds
        assert status.expected == graded[0].expected
        assert strip_view(running, status, colors).rows == first_strip.rows


# blocked and stopped


def test_a_blocked_model_says_why(recording: Recording, first_20_model: Path) -> None:
    # The TS-inspired view needs the participant's age for Hb; the recording has none.
    settings = dataclasses.replace(FIRST_20, view_preset=TS_INSPIRED)
    view = classify_view(with_model(recording, 60.0, settings, first_20_model))

    assert view.now.kind is NowKind.BLOCKED
    assert view.now.subline.startswith("Processing: ")
    lines = [(line.label, line.status) for line in view.checks.lines[:3]]
    assert lines == [
        ("Processing", Status.BAD),
        ("Preset", Status.WARNING),
        ("Channels", Status.GOOD),
    ]
    assert view.checks.lines[1].value == "TS-inspired is shown; trained with Reference"
    assert view.sidebar.state.startswith("Blocked: Processing")


def test_a_warning_shows_and_the_model_runs(recording: Recording, first_20_model: Path) -> None:
    view = classify_view(with_model(recording, 60.0, BY_MARKERS, first_20_model))

    assert view.now.kind is NowKind.PREDICTING
    assert (view.checks.lines[0].label, view.checks.lines[0].status) == (
        "Baseline rule",
        Status.WARNING,
    )


def test_a_stopped_model_keeps_its_last_prediction(
    recording: Recording, first_20_model: Path
) -> None:
    session = helpers.session_until(recording, 60.0, FIRST_20, [LoadModel(first_20_model)])
    session.step([StopModel()])

    view = classify_view(session.snapshot())

    assert view.now.kind is NowKind.PREDICTING
    assert view.now.definitions == (
        Definition("Predicting", "stopped", "· 30 predictions up to 59.5 s"),
    )
    assert (view.sidebar.state, view.sidebar.can_stop) == ("Stopped", False)


def test_between_trials_the_card_says_so_and_shows_the_last_prediction(
    recording: Recording, first_20_model: Path
) -> None:
    # The rest blocks (value 2) named "pause", in no class: at 62 s the 55 s pause is in force.
    only_task = MarkerMap(
        (
            MarkerEntry("1", "baseline", Role.BASELINE),
            MarkerEntry("2", "pause", Role.REST),
            MarkerEntry("3", "task", Role.TASK),
        )
    )
    snapshot = with_model(
        recording, 62.0, SessionSettings(only_task, FirstSeconds(20.0)), first_20_model
    )
    model = snapshot.model

    view = classify_view(snapshot)

    name = model.info.classes.names[model.now.predicted]
    assert view.now.kind is NowKind.BETWEEN_TRIALS
    assert view.now.headline == "Between trials"
    assert view.now.subline == (
        "marker 2 · pause at 55.0 s is in no class; predicts again at the next trial"
    )
    # Only the task trial 45–55 s was predicted: ends 45.5–54.5.
    assert view.now.definitions == (
        Definition(
            "Last prediction",
            f"{name} P {model.now.probability:.2f} at 54.5 s",
            "· 10 predictions",
        ),
    )
    assert view.sidebar.state == "Between trials"


def test_the_sidebar_shows_when_the_model_predicts(
    recording: Recording, first_20_model: Path
) -> None:
    session = helpers.session_until(recording, 40.0, FIRST_20, [LoadModel(first_20_model)])
    during = classify_view(session.snapshot()).sidebar
    session.step([SetPredictAlways(True)])
    always = classify_view(session.snapshot())

    assert during.predict == 0
    assert during.predict_note.startswith("Only while a trial's marker is in force")
    assert always.sidebar.predict == 1
    assert always.sidebar.predict_note.startswith("Every window")
    assert always.now.definitions[0].text == "every 1 s since 30.5 s"


def test_a_lost_baseline_makes_the_model_wait(recording: Recording, markers_model: Path) -> None:
    session = helpers.session_until(recording, 60.0, BY_MARKERS, [LoadModel(markers_model)])
    session.step([SetMarkers(MarkerMap())])
    model = session.snapshot().model

    view = classify_view(session.snapshot())

    name = model.info.classes.names[model.now.predicted]
    assert view.now.kind is NowKind.WAITING
    assert view.now.headline == "Waiting for the baseline"
    assert view.now.subline == (
        "no marker has the baseline role: map one in Session, or use first N s"
    )
    assert view.now.progress is None
    assert view.now.definitions == (
        Definition("Baseline", "unknown", "· baseline markers"),
        Definition(
            "Last prediction",
            f"{name} P {model.now.probability:.2f} at 59.5 s",
            "· 30 predictions",
        ),
    )
    assert view.now.note.startswith("The baseline window is unknown, so nothing is predicted")
    assert (view.sidebar.state, view.sidebar.can_stop) == ("Waiting for the baseline", True)


# scoring off


def test_without_mapped_markers_scoring_is_off(recording: Recording, first_20_model: Path) -> None:
    settings = SessionSettings(MarkerMap(), FirstSeconds(20.0))

    view = classify_view(with_model(recording, 60.0, settings, first_20_model))

    off = (
        "No marker name matches the model's labels (rest, task): scoring off; map the marker "
        "values in Session"
    )
    assert view.scores.off == off
    assert view.scores.tiles == ()
    # No marker is in a class, so the model never predicts; the Now card says why.
    assert view.now.kind is NowKind.BETWEEN_TRIALS
    assert view.now.subline == off
    assert view.sidebar.scoring == off
    assert [row.label for row in view.strip.rows] == ["Predicted", "Confidence"]


def test_without_markers_scoring_is_off(recording: Recording, first_20_model: Path) -> None:
    silent = dataclasses.replace(recording, markers=())

    view = classify_view(with_model(silent, 60.0, FIRST_20, first_20_model))

    assert view.scores.off == "No markers: scoring off"
    assert view.now.expected == ExpectedLine("–", "No markers: scoring off", None, "")
    assert view.strip.ticks_note == "no marker stream"
    assert view.strip.ticks == ()
    assert view.scores.behaviour is not None


# behaviour


def test_the_behaviour_tiles_and_table(running: Snapshot) -> None:
    behaviour = classify_view(running).scores.behaviour

    tiles = behaviour.tiles
    assert [tile.caption for tile in tiles] == ["switches per minute", "median hold", "uncertain"]
    assert (tiles[0].sub_caption, tiles[2].sub_caption) == (
        "over 30 predictions",
        "P(predicted) < 0.60",
    )
    table = behaviour.per_class
    assert [cell.text for cell in table.columns] == [
        "Class",
        "Share",
        "Mean P when predicted",
        "Median hold",
    ]
    assert [(row.cells[0].text, row.cells[0].swatch) for row in table.rows] == [
        ("rest", NEUTRAL_CLASS),
        ("task", DATA_COLORS[0]),
    ]


def test_behaviour_follows_the_scores_when_scoring_is_on(running: Snapshot) -> None:
    scores = classify_view(running).scores

    assert scores.off is None
    assert scores.behaviour is not None


def test_a_hand_made_behaviour(running: Snapshot) -> None:
    # rest 30–31, task 32–34, rest 35 (running): holds of 2 and 3 s, task never below P 0.6
    ends = np.arange(30.0, 36.0)
    probabilities = np.array([[0.9, 0.1], [0.55, 0.45], [0.2, 0.8], [0.1, 0.9], [0.0, 1.0], [1, 0]])
    predictions = Predictions(ends, probabilities, np.full(6, np.nan), np.full(6, np.nan))
    model = dataclasses.replace(
        running.model, predictions=predictions, behaviour=behaviour(predictions, 2)
    )

    view = classify_view(dataclasses.replace(running, model=model)).scores.behaviour

    assert [tile.number for tile in view.tiles] == ["24.0", "2.5 s", "17 %"]
    assert view.tiles[1].sub_caption == "over 2 completed holds"
    assert [[cell.text for cell in row.cells[1:]] for row in view.per_class.rows] == [
        ["50 %", "0.82", "2.0 s"],
        ["50 %", "0.90", "3.0 s"],
    ]


# channels


def test_a_bad_pair_in_use_is_a_warning(first_20_model: Path) -> None:
    noisy = helpers.classify_recording(np.random.default_rng(SEED), uncoupled_pairs=(2,))

    lines = classify_view(with_model(noisy, 60.0, FIRST_20, first_20_model)).checks.lines

    bad = next(line for line in lines if line.label == "Bad channels")
    assert bad.status is Status.WARNING
    assert (bad.mono, bad.value) == ("S2_D2", "· filled from training statistics")


def test_flags_are_pending_before_the_baseline_ends(
    recording: Recording, first_20_model: Path
) -> None:
    lines = classify_view(with_model(recording, 12.0, FIRST_20, first_20_model)).checks.lines

    bad = next(line for line in lines if line.label == "Bad channels")
    assert bad.status is None
    assert bad.value == "pending · flags freeze at the baseline end"
