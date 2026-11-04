"""Tests for session/status_line.py: a finished synthetic run and each part's states, the model's
included."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineWindow, FirstSeconds
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.session.commands import LoadModel
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import (
    BaselineStatus,
    Behaviour,
    ModelState,
    RunState,
    Snapshot,
)
from fnirs_analyses.session.status_line import status_line
from tests.fnirs_analyses import helpers


@pytest.fixture
def finished() -> Snapshot:
    recording = helpers.as_recording(helpers.synthetic_recording())
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers())
    session = Session(helpers.recording_feed(recording, [480]), settings)
    session.step()
    return session.snapshot()


def parts(snapshot: Snapshot) -> list[str]:
    return status_line(snapshot).split(" · ")


def test_a_finished_run(finished: Snapshot) -> None:
    # The synthetic baseline is flat, so its SCI is NaN and every pair is flagged bad.
    assert status_line(finished) == (
        "119.8 / 119.8 s · finished · backlog 0.0 s · baseline 0.0–20.0 s · "
        "0 good, 0 check, 4 bad · marker 2 · rest at 105.0 s"
    )


def test_before_any_sample(finished: Snapshot) -> None:
    stream = replace(
        finished.stream, state=RunState.WAITING, newest_time=None, backlog_seconds=None
    )
    snapshot = replace(
        finished,
        stream=stream,
        source=replace(finished.source, length_seconds=None),
        baseline=BaselineStatus(None, complete=False),
        quality=replace(finished.quality, baseline=None),
        markers=(),
    )

    assert status_line(snapshot) == (
        "– s · waiting · backlog – · baseline pending · flags pending · no markers"
    )


def test_an_incomplete_baseline_shows_how_far_it_is(finished: Snapshot) -> None:
    snapshot = replace(
        finished,
        stream=replace(finished.stream, newest_time=12.0),
        baseline=BaselineStatus(BaselineWindow(0.0, 20.0), complete=False),
    )

    assert parts(snapshot)[3] == "baseline 12.0 of 20.0 s"


def test_unavailable_quality(finished: Snapshot) -> None:
    quality = replace(finished.quality, baseline=None, unavailable="one wavelength")

    assert parts(replace(finished, quality=quality))[4] == "quality unavailable"


def test_a_failed_run_shows_its_error(finished: Snapshot) -> None:
    stream = replace(finished.stream, state=RunState.FAILED, error="RuntimeError: device lost")

    assert parts(replace(finished, stream=stream))[1] == "failed: RuntimeError: device lost"


def test_an_unmapped_marker_shows_its_value(finished: Snapshot) -> None:
    snapshot = replace(
        finished,
        settings=replace(finished.settings, markers=MarkerMap()),
        markers=finished.markers[:2],
    )

    assert parts(snapshot)[-1] == "marker 3 at 20.0 s"


# ---------------------------------------------------------------------------
# the model's parts
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def with_model(tmp_path_factory: pytest.TempPathFactory) -> Snapshot:
    recording = helpers.classify_recording(np.random.default_rng(6))
    path = tmp_path_factory.mktemp("models") / "lda"
    helpers.fixture_model(path, recording, window=WindowSpec(delay_seconds=5.0))
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))
    session = Session(helpers.recording_feed(recording, [480]), settings)
    session.step([LoadModel(path)])
    return session.snapshot()


def model_parts(snapshot: Snapshot, **changes: object) -> list[str]:
    """Return the parts after the marker, with ``changes`` made to the model's status."""
    if changes:
        snapshot = replace(snapshot, model=replace(snapshot.model, **changes))
    line, without = status_line(snapshot), status_line(replace(snapshot, model=None))
    assert line.startswith(without)
    return line[len(without) :].split(" · ")[1:]


def test_a_running_model_shows_its_prediction_and_scores(with_model: Snapshot) -> None:
    # Perfect at e − 5 s, so wrong at t = 1–5 s and right at t = 6–10 s: grading shows the lag. The
    # block before the first prediction isn't scored, and the mean probability still gets the rest.
    assert model_parts(with_model) == [
        "rest P 1.00 since 110.5 s",
        "bal. acc 0.50 (chance 0.50, 7 trials)",
        "6 of 6 blocks",
    ]


def test_a_blocked_model_shows_why(with_model: Snapshot) -> None:
    reason = "Baseline rule: baseline markers; trained with first 20 s"

    found = model_parts(with_model, state=ModelState.BLOCKED, blocked_reason=reason)

    assert found == [f"model blocked: {reason}"]


def test_a_warming_up_model_shows_its_first_prediction(with_model: Snapshot) -> None:
    found = model_parts(with_model, state=ModelState.WARMING_UP, now=None)

    assert found == ["warming up, first prediction at 30.5 s"]


def test_a_warming_up_model_waits_for_the_baseline(with_model: Snapshot) -> None:
    found = model_parts(
        with_model, state=ModelState.WARMING_UP, now=None, first_prediction_seconds=None
    )

    assert found == ["warming up, waiting for the baseline"]


def test_a_held_out_model_shows_its_first_prediction_after_the_trained_time(
    with_model: Snapshot,
) -> None:
    found = model_parts(
        with_model, state=ModelState.WARMING_UP, now=None, first_prediction_seconds=260.5
    )

    assert found == ["warming up, first prediction at 260.5 s"]


def test_a_waiting_model_shows_its_last_prediction(with_model: Snapshot) -> None:
    found = model_parts(with_model, state=ModelState.WAITING, first_end_seconds=None)

    assert found[0] == "waiting for the baseline"
    assert found[1] == "last rest P 1.00 at 119.5 s"
    assert found[2:] == model_parts(with_model)[1:]


def test_a_stopped_model_says_so(with_model: Snapshot) -> None:
    found = model_parts(with_model, state=ModelState.STOPPED)

    assert found[0] == "stopped"
    assert found[1:] == model_parts(with_model)


def test_a_stopped_model_without_predictions(with_model: Snapshot) -> None:
    found = model_parts(with_model, state=ModelState.STOPPED, now=None, scores=None, behaviour=None)

    assert found == ["stopped"]


def shares(share: np.ndarray, switches: int, switches_per_minute: float) -> Behaviour:
    """Return a behaviour with these shares and switches; the rest is unknown."""
    unknown = np.full(len(share), np.nan)
    return Behaviour(
        share, switches, switches_per_minute, unknown, math.nan, unknown.copy(), math.nan
    )


def test_without_scores_the_shares_and_switches_show(with_model: Snapshot) -> None:
    behaviour = shares(np.array([0.52, 0.48]), switches=5, switches_per_minute=3.06)

    found = model_parts(
        with_model, scores=None, scoring_off="No marker stream: scoring off", behaviour=behaviour
    )

    assert found[1:] == ["rest 52 %, task 48 %", "3.1 switches/min"]


def test_unknown_numbers_show_a_dash(with_model: Snapshot) -> None:
    scores = with_model.model.scores
    empty = np.full(len(scores.trials.times_seconds), math.nan)
    trials = replace(
        scores.trials, balanced_accuracy=empty, n_trials=np.zeros(len(empty), dtype=np.int64)
    )
    behaviour = shares(np.array([1.0, 0.0]), switches=0, switches_per_minute=math.nan)

    with_nan = model_parts(with_model, scores=replace(scores, trials=trials))
    off = model_parts(with_model, scores=None, behaviour=behaviour)

    assert with_nan[1] == "bal. acc – (chance 0.50, 0 trials)"
    assert off[2] == "– switches/min"
