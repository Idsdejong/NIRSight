"""Tests for classify/evaluation.py: folds, replay equal to a session, and per-run scores."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.bundle import Bundle, save_bundle
from fnirs_analyses.classify.evaluation import (
    EVALUATIONS,
    Fold,
    last_run_held_out,
    replay,
    run_scores,
)
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.runs import prepare_run
from fnirs_analyses.classify.scoring import behaviour, score
from fnirs_analyses.classify.windows import label_margins
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import LoadBundle
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
RULE = FirstSeconds(20.0)


@pytest.fixture(scope="module")
def bundle() -> Bundle:
    return helpers.synthetic_bundle(helpers.classify_recording(np.random.default_rng(1)))


@pytest.fixture(scope="module")
def test_run() -> Recording:
    """A run with pair 2 uncoupled, so the model fills it in."""
    return helpers.classify_recording(np.random.default_rng(2), uncoupled_pairs=(2,))


# folds


def test_ts_style_tests_on_each_groups_last_run() -> None:
    folds = last_run_held_out(
        {"S01": ["S01R1", "S01R2", "S01R3"], "S15": ["S15R1"], "S02": ["S02R1", "S02R2"]}
    )

    assert folds == (
        Fold("S01", "S01", ("S01R1", "S01R2"), "S01R3"),
        Fold("S02", "S02", ("S02R1",), "S02R2"),
    )
    assert EVALUATIONS["last_run_held_out"] is last_run_held_out


def test_a_fold_needs_training_runs_apart_from_its_test_run() -> None:
    with pytest.raises(ValueError, match="no training runs"):
        Fold("S01", "S01", (), "S01R1")
    with pytest.raises(ValueError, match="tests on S01R1, a training run"):
        Fold("S01", "S01", ("S01R1",), "S01R1")


# replay


def test_replay_equals_a_session_exactly(
    bundle: Bundle, test_run: Recording, tmp_path: Path
) -> None:
    folder = tmp_path / "bundle"
    save_bundle(bundle, folder)
    session = Session(
        helpers.recording_feed(test_run, [37] * 12 + [36]), SessionSettings(PROTOCOL, RULE)
    )
    session.step([LoadBundle(folder)])
    for _ in range(20):
        session.step()
    live = session.snapshot().model

    predictions = replay(bundle, prepare_run(test_run, PROTOCOL, RULE))

    assert live.channels.imputed == ("S2_D2",)
    assert len(predictions) == len(live.predictions) == 90
    np.testing.assert_array_equal(predictions.ends, live.predictions.ends)
    np.testing.assert_array_equal(predictions.probabilities, live.predictions.probabilities)
    assert np.all(np.isnan(predictions.lag_seconds))


def test_replay_fills_in_the_runs_bad_pairs(bundle: Bundle, test_run: Recording) -> None:
    run = prepare_run(test_run, PROTOCOL, RULE)
    unflagged = replace(run, flags=None)

    filled, kept = replay(bundle, run), replay(bundle, unflagged)

    assert not np.array_equal(filled.probabilities, kept.probabilities)


def test_replay_refuses_a_blocked_bundle(bundle: Bundle, test_run: Recording) -> None:
    run = prepare_run(test_run, PROTOCOL, ProtocolBaseline())

    with pytest.raises(ValueError, match="Model blocked on synthetic: Baseline rule: protocol"):
        replay(bundle, run)


# scores


def test_run_scores_flatten_the_scores(bundle: Bundle, test_run: Recording) -> None:
    run = prepare_run(test_run, PROTOCOL, RULE)
    predictions = replay(bundle, run)
    classes = bundle.info.classes
    triggers = run.recording.triggers

    found = run_scores(predictions, classes, triggers, 5.0)

    expected = score(predictions, classes, triggers, 5.0)
    seconds, blocks = expected.seconds, expected.blocks
    assert found.n_predictions == 90
    assert found.n_scored == seconds.n_scored
    assert found.balanced_accuracy == seconds.balanced_accuracy
    assert found.accuracy == np.trace(seconds.confusion) / seconds.n_scored
    assert found.chance == 0.5
    assert found.recall == tuple(seconds.recall)
    assert found.confusion == tuple(map(tuple, seconds.confusion.tolist()))
    assert (found.blocks_right, found.blocks_completed) == (blocks.n_right, len(blocks.completed))
    assert found.median_switch_seconds == pytest.approx(blocks.median_switch_seconds)
    assert found.uncertain_share == behaviour(predictions, 2).uncertain_share
    assert found.min_label_margin_seconds == label_margins(triggers, predictions.ends, 5.0).min()
    assert found.min_label_margin_seconds == pytest.approx(0.5)


def test_run_scores_without_predictions_or_triggers(bundle: Bundle) -> None:
    found = run_scores(Predictions.empty(2), bundle.info.classes, (), 5.0)

    assert (found.n_predictions, found.n_scored, found.blocks_completed) == (0, 0, 0)
    assert math.isnan(found.balanced_accuracy) and math.isnan(found.accuracy)
    assert math.isnan(found.median_switch_seconds) and math.isnan(found.uncertain_share)
    assert found.min_label_margin_seconds == math.inf
