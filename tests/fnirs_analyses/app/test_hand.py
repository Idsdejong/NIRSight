"""Tests for app/hand.py: the hand follows a running model only while it predicts always, once per
prediction, and the app hears when the hand connects or is lost."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.hand import MIN_HOLD_SECONDS, Hand, hand_order
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import LoadModel, SetPredictAlways
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelState, Snapshot
from fnirs_bci import HandStatus
from tests.fnirs_analyses import helpers

FIRST_20 = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))


class FakeFollower:
    def __init__(self) -> None:
        self.orders: list[tuple[str, tuple[str, ...], float]] = []
        self.released = 0
        self.closed = False
        self.status = HandStatus()

    def follow_class(self, name: str, labels: tuple[str, ...], hold_seconds: float) -> None:
        self.orders.append((name, labels, hold_seconds))

    def release(self) -> None:
        self.released += 1

    def close(self) -> None:
        self.closed = True


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(20251028))


@pytest.fixture(scope="module")
def model(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    path = tmp_path_factory.mktemp("models") / "model.json"
    helpers.fixture_model(path, recording, rule=FirstSeconds(20.0))
    return path


@pytest.fixture(scope="module")
def always(recording: Recording, model: Path) -> Snapshot:
    return helpers.session_at(recording, 60.0, FIRST_20, [SetPredictAlways(True), LoadModel(model)])


@pytest.fixture(scope="module")
def during_trials(recording: Recording, model: Path) -> Snapshot:
    return helpers.session_at(recording, 60.0, FIRST_20, [LoadModel(model)])


def test_a_model_that_predicts_always_orders_its_newest_class(always: Snapshot) -> None:
    order = hand_order(always)
    now, info = always.model.now, always.model.info

    assert always.model.state is ModelState.RUNNING
    assert (order.name, order.labels) == info.classes.classes[now.predicted]
    assert order.end_seconds == now.end_seconds
    assert order.hold_seconds == max(MIN_HOLD_SECONDS, 3 * info.window.step_seconds)


def test_during_trials_or_without_a_model_there_is_no_order(
    during_trials: Snapshot, recording: Recording
) -> None:
    assert hand_order(during_trials) is None
    assert hand_order(helpers.session_at(recording, 60.0, FIRST_20)) is None
    assert hand_order(None) is None


def test_a_stopped_model_gives_no_order(always: Snapshot) -> None:
    stopped = replace(always, model=replace(always.model, state=ModelState.STOPPED))

    assert hand_order(stopped) is None


def test_the_hand_follows_each_prediction_once_and_is_released_after(
    always: Snapshot, during_trials: Snapshot
) -> None:
    follower = FakeFollower()
    hand = Hand(lambda: follower)

    hand.follow(always)
    hand.follow(always)  # the same prediction: the hold is not renewed
    hand.follow(during_trials)
    hand.close()

    assert len(follower.orders) == 1 and follower.released == 1 and follower.closed


def test_no_follower_starts_without_an_order(during_trials: Snapshot) -> None:
    started = []
    hand = Hand(lambda: started.append(1) or FakeFollower())

    hand.follow(during_trials)
    hand.follow(None)

    assert started == [] and hand.news() is None


def test_the_app_hears_when_the_hand_connects_and_is_lost(always: Snapshot) -> None:
    follower = FakeFollower()
    hand = Hand(lambda: follower)
    hand.follow(always)

    follower.status = HandStatus(None, "No Arduino board found; plug the hand in by USB")
    assert hand.news() is None
    follower.status = HandStatus("COM9")
    assert hand.news() == ("Robotic hand connected on COM9", True)
    assert hand.news() is None
    follower.status = HandStatus(None, "connection lost: device disconnected")
    assert hand.news() == (
        "Robotic hand on COM9 lost: connection lost: device disconnected; reconnecting",
        False,
    )
