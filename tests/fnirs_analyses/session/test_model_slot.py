"""Tests for session/model_slot.py, through a Session: chunk invariance, warm-up, blocking, window
changes, bad pairs, scoring and stopping."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.bundle import Bundle, save_bundle
from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score
from fnirs_analyses.core.baseline import (
    BaselineRule,
    BaselineWindow,
    FirstSeconds,
    ProtocolBaseline,
)
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.presets import TS_INSPIRED
from fnirs_analyses.session.commands import (
    LoadBundle,
    SetBaselineRule,
    SetParticipantAge,
    SetProcessingSampleRate,
    SetProtocol,
    StopModel,
)
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import (
    NO_CLASS,
    ExpectedNow,
    Level,
    ModelState,
    ModelStatus,
)
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
TWO_SECONDS = [8] * 60  # 2 s chunks of the 120 s synthetic recording at 4 Hz
WINDOW = BaselineWindow(0.0, 20.0)


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(3))


@pytest.fixture(scope="module")
def bundle(recording: Recording) -> Bundle:
    return helpers.synthetic_bundle(recording)


@pytest.fixture(scope="module")
def bundle_path(bundle: Bundle, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("bundles") / "first_seconds"
    save_bundle(bundle, path)
    return path


@pytest.fixture(scope="module")
def protocol_bundle(recording: Recording) -> Bundle:
    return helpers.synthetic_bundle(recording, rule=ProtocolBaseline())


@pytest.fixture(scope="module")
def protocol_bundle_path(protocol_bundle: Bundle, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("bundles") / "protocol"
    save_bundle(protocol_bundle, path)
    return path


def settings_with(rule: BaselineRule, protocol: Protocol | None = PROTOCOL) -> SessionSettings:
    return SessionSettings(protocol=protocol, baseline_rule=rule)


def loaded(
    recording: Recording,
    sizes: Sequence[int],
    path: Path,
    settings: SessionSettings | None = None,
) -> Session:
    """Return a session that loaded ``path`` in its first step, which drains the first chunk."""
    session = Session(
        helpers.recording_feed(recording, sizes), settings or settings_with(FirstSeconds(20.0))
    )
    session.step([LoadBundle(path)])
    return session


def steps(session: Session, count: int) -> ModelStatus:
    for _ in range(count):
        session.step()
    return session.snapshot().model


def live_oracle(
    bundle: Bundle,
    recording: Recording,
    window: BaselineWindow = WINDOW,
    imputed: Collection[str] = (),
    processing_sample_rate_hz: float | None = None,
    participant_age_years: int | None = None,
) -> Predictions:
    """Return the predictions of a LiveModel pushed the whole recording at once."""
    context = PipelineContext(
        recording.channels,
        recording.sfreq,
        recording.montage,
        window,
        participant_age_years=participant_age_years,
        processing_sample_rate_hz=processing_sample_rate_hz,
    )
    model = LiveModel(bundle, context)
    model.set_imputed_pairs(imputed)
    return model.push(recording.times - recording.times[0], recording.intensities)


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
    recording: Recording, bundle: Bundle, bundle_path: Path
) -> None:
    expected = live_oracle(bundle, recording)
    assert len(expected) == 90

    for name, sizes in {"one chunk": [480], **helpers.chunkings(480, seed=0)}.items():
        model = steps(loaded(recording, sizes, bundle_path), len(sizes))
        try:
            assert_same_predictions(model.predictions, expected)
        except AssertionError as error:
            raise AssertionError(f"{name}: {error}") from error


def test_warming_up_until_the_first_window_is_full(recording: Recording, bundle_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, bundle_path)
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
    recording: Recording, protocol_bundle_path: Path
) -> None:
    session = loaded(
        recording, TWO_SECONDS, protocol_bundle_path, settings_with(ProtocolBaseline())
    )

    assert session.snapshot().model.first_end_seconds is None
    assert session.snapshot().model.state is ModelState.WARMING_UP

    model = steps(session, 10)  # the 20.0 s trigger arrives

    assert model.first_end_seconds == 30.5


def test_the_newest_prediction_and_how_long_it_held(
    recording: Recording, bundle_path: Path
) -> None:
    model = steps(loaded(recording, [480], bundle_path), 1)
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


def test_a_failed_check_blocks_the_model_until_the_rule_matches(
    recording: Recording, bundle: Bundle, bundle_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, bundle_path, settings_with(ProtocolBaseline()))
    model = steps(session, 60)

    assert model.state is ModelState.BLOCKED
    assert model.blocked_reason == "Baseline rule: protocol baseline; trained with first 20 s"
    assert [check.ok for check in model.checks] == [True, True, True, False, True, True]
    assert len(model.predictions) == 0
    assert texts(session, Level.WARNING)[-1] == f"Model blocked: {model.blocked_reason}"

    session.step([SetBaselineRule(FirstSeconds(20.0))])
    model = session.snapshot().model

    assert model.state is ModelState.RUNNING
    assert model.blocked_reason is None
    assert_same_predictions(model.predictions, live_oracle(bundle, recording))
    assert "Bundle checks pass" in texts(session, Level.INFO)


def test_issued_predictions_survive_a_window_change(
    recording: Recording, protocol_bundle: Bundle, protocol_bundle_path: Path
) -> None:
    # Without the 20.0 s trigger the protocol baseline runs to the 30.0 s trigger. That trigger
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
        helpers.ScriptedFeed(FileSource(recording).info, chunks), settings_with(ProtocolBaseline())
    )
    session.step([LoadBundle(protocol_bundle_path)])
    model = steps(session, 24)  # through the chunk at 48 s
    np.testing.assert_array_equal(model.predictions.ends, np.arange(40.5, 50.0))
    issued = model.predictions.probabilities.copy()

    model = steps(session, 35)

    early = live_oracle(protocol_bundle, recording, BaselineWindow(0.0, 30.0))
    later = live_oracle(protocol_bundle, recording, WINDOW)
    np.testing.assert_array_equal(model.predictions.ends, np.arange(40.5, 120.0))
    np.testing.assert_array_equal(model.predictions.probabilities[:10], issued)
    np.testing.assert_array_equal(model.predictions.probabilities[:10], early.probabilities[:10])
    np.testing.assert_array_equal(model.predictions.probabilities[10:], later.probabilities[20:])
    assert any(text.startswith("Baseline changed to 0.0–20.0 s") for text in texts(session))


def test_a_ts_rate_change_rebuilds_the_model_and_keeps_issued_predictions(
    recording: Recording, tmp_path: Path
) -> None:
    bundle = helpers.synthetic_bundle(recording, preset=TS_INSPIRED, participant_age_years=30)
    save_bundle(bundle, tmp_path / "ts")
    settings = replace(settings_with(FirstSeconds(20.0)), participant_age_years=30)
    session = loaded(recording, TWO_SECONDS, tmp_path / "ts", settings)
    issued = steps(session, 24).predictions.probabilities.copy()

    session.step([SetProcessingSampleRate(4.5)])
    model = steps(session, 35)

    later = live_oracle(bundle, recording, processing_sample_rate_hz=4.5, participant_age_years=30)
    np.testing.assert_array_equal(model.predictions.probabilities[: len(issued)], issued)
    np.testing.assert_array_equal(
        model.predictions.probabilities[len(issued) :], later.probabilities[len(issued) :]
    )
    assert not np.array_equal(issued, later.probabilities[: len(issued)])


def test_a_ts_model_cant_run_until_the_age_is_set(recording: Recording, tmp_path: Path) -> None:
    bundle = helpers.synthetic_bundle(recording, preset=TS_INSPIRED, participant_age_years=30)
    save_bundle(bundle, tmp_path / "ts")
    session = loaded(recording, TWO_SECONDS, tmp_path / "ts")
    model = steps(session, 24)

    assert model.state is ModelState.BLOCKED
    assert "needs the participant's age" in model.blocked_reason

    session.step([SetParticipantAge(30)])
    assert len(steps(session, 35).predictions) > 0


def test_bad_pairs_are_filled_in(bundle: Bundle, bundle_path: Path) -> None:
    recording = helpers.classify_recording(np.random.default_rng(4), uncoupled_pairs=(2,))
    session = loaded(recording, TWO_SECONDS, bundle_path)
    model = steps(session, 60)

    assert model.channels.imputed == ("S2_D2",)
    assert model.channels.flags_known
    assert "Model fills bad channels from training statistics: S2_D2" in texts(
        session, Level.WARNING
    )
    expected = live_oracle(bundle, recording, imputed={"S2_D2"})
    assert_same_predictions(model.predictions, expected)
    unmasked = live_oracle(bundle, recording)
    assert not np.array_equal(expected.probabilities, unmasked.probabilities)


# ---------------------------------------------------------------------------
# scoring
# ---------------------------------------------------------------------------


def test_scores_come_from_the_predictions_and_triggers(
    recording: Recording, bundle_path: Path
) -> None:
    session = loaded(recording, TWO_SECONDS, bundle_path)
    model = steps(session, 60)
    snapshot = session.snapshot()

    classes = helpers.REST_VS_TASK.resolve(PROTOCOL)
    expected = score(model.predictions, classes, snapshot.triggers, 5.0)
    assert model.scoring_off is None
    np.testing.assert_array_equal(model.scores.seconds.confusion, expected.seconds.confusion)
    assert model.scores.seconds.balanced_accuracy == expected.seconds.balanced_accuracy
    assert model.scores.blocks == expected.blocks
    assert model.expected == ExpectedNow(119.5, classes.index_of(2), Trigger(105.0, 2))
    assert model.behaviour is not None


def test_scores_are_cached_until_something_changes(recording: Recording, bundle_path: Path) -> None:
    session = loaded(recording, [480], bundle_path)
    session.step()

    first, second = session.snapshot().model, session.snapshot().model

    assert second.scores is first.scores
    assert second.behaviour is first.behaviour


def test_without_a_protocol_scoring_is_off(recording: Recording, bundle_path: Path) -> None:
    session = loaded(recording, [480], bundle_path, settings_with(FirstSeconds(20.0), None))
    model = steps(session, 1)

    assert model.scoring_off == "Add a protocol in Session to score"
    assert model.scores is None
    assert model.expected is None
    assert model.behaviour.share.sum() == pytest.approx(1.0)


def test_without_a_marker_stream_scoring_is_off(recording: Recording, bundle_path: Path) -> None:
    unmarked = replace(recording, triggers=())
    model = steps(loaded(unmarked, [480], bundle_path), 1)

    assert model.scoring_off == "No marker stream: scoring off"
    assert model.scores is None


def test_a_protocol_that_cannot_score_the_task_says_why(
    recording: Recording, bundle_path: Path
) -> None:
    other = Protocol("other", tuple(replace(e, name=f"x{e.value}") for e in PROTOCOL.entries))
    session = loaded(recording, [480], bundle_path, settings_with(FirstSeconds(20.0), other))
    model = steps(session, 1)

    assert model.scoring_off.startswith("Protocol other can't score this task: ")
    assert model.scores is None


def test_a_protocol_change_rescores_without_reprocessing(
    recording: Recording, bundle_path: Path
) -> None:
    session = loaded(recording, [480], bundle_path, settings_with(FirstSeconds(20.0), None))
    before = steps(session, 1)

    session.step([SetProtocol(PROTOCOL)])
    after = session.snapshot().model

    assert before.scores is None
    assert after.scores is not None
    assert after.expected.expected != NO_CLASS
    assert np.shares_memory(after.predictions.probabilities, before.predictions.probabilities)
    np.testing.assert_array_equal(after.predictions.ends, before.predictions.ends)


def test_a_lost_baseline_window_makes_the_model_wait(
    recording: Recording, protocol_bundle_path: Path
) -> None:
    session = loaded(
        recording, TWO_SECONDS, protocol_bundle_path, settings_with(ProtocolBaseline())
    )
    issued = steps(session, 24).predictions.ends.copy()

    session.step([SetProtocol(None)])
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

    session.step([SetProtocol(PROTOCOL)])
    model = steps(session, 5)

    assert model.state is ModelState.RUNNING
    np.testing.assert_array_equal(model.predictions.ends[: len(issued)], issued)
    assert len(model.predictions) > len(issued)
    assert np.all(np.diff(model.predictions.ends) > 0)


def test_stopped_wins_over_waiting(recording: Recording, protocol_bundle_path: Path) -> None:
    session = loaded(
        recording, TWO_SECONDS, protocol_bundle_path, settings_with(ProtocolBaseline())
    )
    steps(session, 24)

    session.step([SetProtocol(None)])
    session.step([StopModel()])

    assert session.snapshot().model.state is ModelState.STOPPED


# ---------------------------------------------------------------------------
# stopping and snapshots
# ---------------------------------------------------------------------------


def test_a_stopped_model_keeps_its_predictions(recording: Recording, bundle_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, bundle_path)
    steps(session, 24)
    issued = len(session.snapshot().model.predictions)

    session.step([StopModel()])
    model = steps(session, 30)

    assert model.state is ModelState.STOPPED
    assert len(model.predictions) == issued == 20
    assert "Model stopped" in texts(session, Level.INFO)


def test_model_arrays_are_stable_read_only_views(recording: Recording, bundle_path: Path) -> None:
    session = loaded(recording, TWO_SECONDS, bundle_path)
    early = steps(session, 20).predictions
    copies = early.ends.copy(), early.probabilities.copy()

    steps(session, 39)

    np.testing.assert_array_equal(early.ends, copies[0])
    np.testing.assert_array_equal(early.probabilities, copies[1])
    assert not early.probabilities.flags.writeable
    assert not early.ends.flags.writeable
