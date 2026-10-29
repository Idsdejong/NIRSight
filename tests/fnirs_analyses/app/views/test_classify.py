"""Tests for app/views/classify: the Classify view in each state, from synthetic sessions.

The synthetic recording has a baseline block (value 1) from 0 s, then task (3) and rest (2)
blocks; the synthetic bundle is LDA rest vs task with a 10 s window, 1 s step and 5 s delay.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.theme import DATA_COLORS, NEUTRAL_CLASS
from fnirs_analyses.app.views.classify import classify_view
from fnirs_analyses.app.views.classify.now import ExpectedLine, NowKind
from fnirs_analyses.app.views.common import Definition, Status
from fnirs_analyses.classify.bundle import save_bundle
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import behaviour
from fnirs_analyses.core.baseline import BaselineRule, FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import LoadBundle, SetProtocol, StopModel
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
FIRST_20 = SessionSettings(PROTOCOL, FirstSeconds(20.0))
BY_PROTOCOL = SessionSettings(PROTOCOL, ProtocolBaseline())
TIMED = Protocol(
    "timed",
    (
        TriggerEntry(1, "baseline", Role.BASELINE, 20.0),
        TriggerEntry(2, "rest", Role.REST),
        TriggerEntry(3, "task", Role.TASK),
    ),
)
SEED = 20251028


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(SEED))


def bundle_folder(
    tmp_path_factory: pytest.TempPathFactory, recording: Recording, rule: BaselineRule
) -> Path:
    folder = tmp_path_factory.mktemp("bundle") / "bundle"
    save_bundle(helpers.synthetic_bundle(recording, rule=rule), folder)
    return folder


@pytest.fixture(scope="module")
def first_20_bundle(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    return bundle_folder(tmp_path_factory, recording, FirstSeconds(20.0))


@pytest.fixture(scope="module")
def protocol_bundle(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    return bundle_folder(tmp_path_factory, recording, ProtocolBaseline())


def with_bundle(
    recording: Recording, seconds: float, settings: SessionSettings, bundle: Path
) -> Snapshot:
    return helpers.session_at(recording, seconds, settings, [LoadBundle(bundle)])


# no model


def test_without_a_model_only_the_now_card_shows(recording: Recording) -> None:
    view = classify_view(helpers.session_at(recording, 50.0, FIRST_20))

    assert view.context == "synthetic at 50.0 s"
    assert view.now.kind is NowKind.NO_MODEL
    assert view.now.headline == "No model"
    assert (view.checks, view.strip, view.scores) == (None, None, None)
    assert view.sidebar.bundle_name == "No bundle loaded"
    assert not view.sidebar.can_stop


# warm-up


def test_warm_up_under_first_seconds(recording: Recording, first_20_bundle: Path) -> None:
    now = classify_view(with_bundle(recording, 12.0, FIRST_20, first_20_bundle)).now

    assert now.kind is NowKind.WARMING_UP
    assert now.subline == "first prediction at 30.5 s"
    assert now.progress == pytest.approx(12.0 / 30.5)
    assert now.definitions == (
        Definition("Baseline", "12.0 of 20.0 s", "· first 20 s"),
        Definition("First window", "fills from 20.5 to 30.5 s"),
    )
    assert now.note == "No prediction until the baseline and the first 10 s window are full."


def test_warm_up_before_the_baseline_trigger(recording: Recording, protocol_bundle: Path) -> None:
    late = dataclasses.replace(recording, triggers=recording.triggers[1:])

    now = classify_view(with_bundle(late, 10.0, BY_PROTOCOL, protocol_bundle)).now

    assert now.subline == "waiting for trigger 1 · baseline"
    assert now.progress is None


def test_warm_up_after_the_baseline_trigger_uses_its_duration(
    recording: Recording, protocol_bundle: Path
) -> None:
    settings = SessionSettings(TIMED, ProtocolBaseline())

    now = classify_view(with_bundle(recording, 10.0, settings, protocol_bundle)).now

    assert now.subline == "first prediction at about 30.5 s"
    assert now.progress == pytest.approx(10.0 / 30.5)
    assert now.definitions == (
        Definition("Baseline", "10.0 s since 1 · baseline", "· ends at the next trigger"),
        Definition("First window", "fills from about 20.5 to 30.5 s"),
    )


def test_warm_up_after_the_baseline_trigger_without_a_duration(
    recording: Recording, protocol_bundle: Path
) -> None:
    now = classify_view(with_bundle(recording, 10.0, BY_PROTOCOL, protocol_bundle)).now

    assert now.subline == "first prediction once the baseline ends at the next trigger"
    assert now.progress is None


def test_warm_up_once_the_protocol_baseline_is_known(
    recording: Recording, protocol_bundle: Path
) -> None:
    now = classify_view(with_bundle(recording, 25.0, BY_PROTOCOL, protocol_bundle)).now

    assert now.subline == "first prediction at 30.5 s"
    assert now.definitions[0] == Definition(
        "Baseline", "0.0–20.0 s", "· protocol baseline, 1 · baseline"
    )


def test_warm_up_under_the_protocol_rule_needs_a_protocol(
    recording: Recording, protocol_bundle: Path
) -> None:
    settings = SessionSettings(None, ProtocolBaseline())

    now = classify_view(with_bundle(recording, 10.0, settings, protocol_bundle)).now

    assert now.kind is NowKind.WARMING_UP
    assert now.subline == "needs a protocol: add one in Session, or use first N s"


# running


@pytest.fixture(scope="module")
def running(recording: Recording, first_20_bundle: Path) -> Snapshot:
    return with_bundle(recording, 60.0, FIRST_20, first_20_bundle)


def test_running_shows_the_prediction_and_the_expected_class(running: Snapshot) -> None:
    view = classify_view(running)
    now, model = view.now, running.model

    assert now.kind is NowKind.PREDICTING
    assert now.headline == model.bundle.classes.names[model.now.predicted]
    assert now.probability == f"P {model.now.probability:.2f}"
    assert now.since == f"since {model.now.since_seconds:.1f} s"
    # The newest end is 59.5 s, so its label is read at 54.5 s, before the 55.0 s rest trigger.
    assert now.expected.class_name == "task"
    assert now.expected.detail == "trigger 3 · task at 45.0 s + 5 s delay"
    matches = now.headline == "task"
    assert (now.expected.status, now.expected.verdict) == (
        (Status.GOOD, "matches") if matches else (Status.BAD, "differs")
    )
    assert now.definitions == (
        Definition(
            "Predicting",
            "every 1 s since 30.5 s",
            "· after the baseline (0.0–20.0 s) and the first 10 s window",
        ),
    )


def test_running_lists_the_bundle_in_the_sidebar(running: Snapshot) -> None:
    sidebar = classify_view(running).sidebar

    assert sidebar.bundle_name == "synthetic lda"
    assert sidebar.definitions[0] == Definition("Classes", "rest ← 2 · rest\ntask ← 3 · task")
    assert Definition("Window", "10 s, step 1 s") in sidebar.definitions
    assert Definition("Label delay", "5 s") in sidebar.definitions
    assert (sidebar.state, sidebar.can_stop) == ("Running", True)
    assert sidebar.scoring.startswith("Uses the triggers and protocol synthetic.")


def test_running_checks_pass_and_the_flags_are_known(running: Snapshot) -> None:
    lines = classify_view(running).checks.lines

    assert [line.label for line in lines[:6]] == [
        "Channels",
        "Wavelengths",
        "Rate",
        "Baseline rule",
        "Preset",
        "Processing",
    ]
    assert all(line.status is Status.GOOD for line in lines[:6])
    assert lines[6].value == "none in use · flags from the baseline"
    assert [line.label for line in lines[-2:]] == ["Lag", "Backlog"]


def test_running_scores(running: Snapshot) -> None:
    scores = classify_view(running).scores
    seconds = running.model.scores.seconds

    assert scores.off is None
    assert scores.up_to == "up to 60.0 s"
    assert scores.tiles[0].suffix == "chance 0.50"
    assert scores.tiles[0].sub_caption == f"over {seconds.n_scored} scored seconds"
    assert [cell.text for cell in scores.confusion.columns] == [
        "Expected",
        "Predicted rest",
        "Predicted task",
        "Recall",
    ]
    assert [row.cells[0].text for row in scores.confusion.rows] == ["rest", "task"]
    assert scores.blocks.rows[0].cells[1].muted_prefix in ("2 ·", "3 ·")


# blocked and stopped


def test_a_blocked_bundle_says_why(recording: Recording, first_20_bundle: Path) -> None:
    view = classify_view(with_bundle(recording, 60.0, BY_PROTOCOL, first_20_bundle))

    assert view.now.kind is NowKind.BLOCKED
    assert view.now.subline == "Baseline rule: protocol baseline; trained with first 20 s"
    assert view.checks.lines[0].label == "Baseline rule"
    assert view.checks.lines[0].status is Status.BAD
    assert view.sidebar.state.startswith("Blocked: Baseline rule")


def test_a_stopped_model_keeps_its_last_prediction(
    recording: Recording, first_20_bundle: Path
) -> None:
    session = helpers.session_until(recording, 60.0, FIRST_20, [LoadBundle(first_20_bundle)])
    session.step([StopModel()])

    view = classify_view(session.snapshot())

    assert view.now.kind is NowKind.PREDICTING
    assert view.now.definitions == (
        Definition("Predicting", "stopped", "· 30 predictions up to 59.5 s"),
    )
    assert (view.sidebar.state, view.sidebar.can_stop) == ("Stopped", False)


def test_a_lost_baseline_makes_the_model_wait(recording: Recording, protocol_bundle: Path) -> None:
    session = helpers.session_until(recording, 60.0, BY_PROTOCOL, [LoadBundle(protocol_bundle)])
    session.step([SetProtocol(None)])
    model = session.snapshot().model

    view = classify_view(session.snapshot())

    name = model.bundle.classes.names[model.now.predicted]
    assert view.now.kind is NowKind.WAITING
    assert view.now.headline == "Waiting for the baseline"
    assert view.now.subline == "needs a protocol: add one in Session, or use first N s"
    assert view.now.progress is None
    assert view.now.definitions == (
        Definition("Baseline", "unknown", "· protocol baseline"),
        Definition(
            "Last prediction",
            f"{name} P {model.now.probability:.2f} at 59.5 s",
            "· 30 predictions",
        ),
    )
    assert view.now.note.startswith("The baseline window is unknown, so nothing is predicted")
    assert (view.sidebar.state, view.sidebar.can_stop) == ("Waiting for the baseline", True)


# scoring off


def test_without_a_protocol_scoring_is_off(recording: Recording, first_20_bundle: Path) -> None:
    settings = SessionSettings(None, FirstSeconds(20.0))

    view = classify_view(with_bundle(recording, 60.0, settings, first_20_bundle))

    off = "Add a protocol in Session to score"
    assert view.scores.off == off
    assert view.scores.tiles == ()
    assert view.now.expected == ExpectedLine(
        "54.5 s", f"5 s label delay · {off}", None, "", "Refers to"
    )
    assert view.sidebar.scoring == off
    assert [row.label for row in view.strip.rows] == [
        "Time",
        "Predicted",
        "Confidence",
        "Refers to",
    ]


def test_without_a_marker_stream_scoring_is_off(
    recording: Recording, first_20_bundle: Path
) -> None:
    silent = dataclasses.replace(recording, triggers=())

    view = classify_view(with_bundle(silent, 60.0, FIRST_20, first_20_bundle))

    assert view.scores.off == "No marker stream: scoring off"
    assert view.now.expected.term == "Refers to"
    assert view.now.expected.detail == "5 s label delay · No marker stream: scoring off"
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


def test_a_bad_pair_in_use_is_a_warning(first_20_bundle: Path) -> None:
    noisy = helpers.classify_recording(np.random.default_rng(SEED), uncoupled_pairs=(2,))

    lines = classify_view(with_bundle(noisy, 60.0, FIRST_20, first_20_bundle)).checks.lines

    bad = next(line for line in lines if line.label == "Bad channels")
    assert bad.status is Status.WARNING
    assert (bad.mono, bad.value) == ("S2_D2", "· filled from training statistics")


def test_flags_are_pending_before_the_baseline_ends(
    recording: Recording, first_20_bundle: Path
) -> None:
    lines = classify_view(with_bundle(recording, 12.0, FIRST_20, first_20_bundle)).checks.lines

    bad = next(line for line in lines if line.label == "Bad channels")
    assert bad.status is None
    assert bad.value == "pending · flags freeze at the baseline end"
