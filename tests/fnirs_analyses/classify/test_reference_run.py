"""The reference run (spec "Reference numbers"): LDA rest vs tapping trained on S01R1 as
train_bundle.py does, replayed on S01R2 through a Session, with a snapshot at 215.0 s and at the
end.

Our numbers are frozen here as the regression test; spec "Reference numbers" says why they differ
from the prototype's. Change them only with a note there saying why.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from fnirs_analyses import train_bundle as train_launcher
from fnirs_analyses.classify.bundle import Bundle, load_bundle
from fnirs_analyses.classify.training import TrainingSettings, run_windows
from fnirs_analyses.core.protocol import Protocol, load_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats import read_recording
from fnirs_analyses.session.commands import LoadBundle
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelStatus, Snapshot
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.data

SPLIT_SECONDS = 215.0


@dataclass(frozen=True, slots=True)
class ReferenceRun:
    bundle: Bundle
    protocol: Protocol
    test_run: Recording
    at_split: Snapshot
    at_end: Snapshot


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> ReferenceRun:
    files = [helpers.DATASET_DIR / "S01" / f"S01R{run}_TRIM.nirs" for run in (1, 2)]
    if not all(path.is_file() for path in files):
        pytest.skip("needs S01R1 and S01R2")
    folder = tmp_path_factory.mktemp("bundles") / "s01r1_lda"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(train_launcher, "FILES", files[:1])
        patch.setattr(train_launcher, "OUTPUT", folder)
        assert train_launcher.main() == 0
    protocol = load_protocol(train_launcher.PROTOCOL)
    test_run = read_recording(files[1])
    times = test_run.times - test_run.times[0]
    first_chunk = int(np.searchsorted(times, SPLIT_SECONDS, side="left")) + 1
    feed = helpers.recording_feed(test_run, [first_chunk, len(times) - first_chunk])
    session = Session(feed, SessionSettings(protocol, train_launcher.BASELINE))
    session.step([LoadBundle(folder)])
    at_split = session.snapshot()
    session.step()
    return ReferenceRun(load_bundle(folder), protocol, test_run, at_split, session.snapshot())


def model(snapshot: Snapshot) -> ModelStatus:
    assert snapshot.model is not None
    return snapshot.model


def test_the_split_is_at_215_s(reference: ReferenceRun) -> None:
    assert reference.at_split.stream.newest_time == pytest.approx(SPLIT_SECONDS, abs=0.3)
    assert model(reference.at_split).predictions.ends[-1] < SPLIT_SECONDS


def test_the_first_prediction_follows_the_protocol_baseline(reference: ReferenceRun) -> None:
    # .nirs snaps the trigger after the initial rest to a sample: 19.968 s, not 20.0 s.
    assert model(reference.at_end).first_end_seconds == pytest.approx(29.968, abs=1e-9)


def test_the_test_runs_baseline_quality(reference: ReferenceRun) -> None:
    channels = model(reference.at_end).channels

    assert channels.imputed == ()
    assert channels.kept == ("S3_D3",)


def test_batch_windows_give_the_sessions_predictions(reference: ReferenceRun) -> None:
    info = reference.bundle.info
    settings = TrainingSettings(
        info.name,
        info.task,
        preset=info.preset,
        baseline_rule=info.baseline_rule,
        window=info.window,
    )

    run = run_windows(
        reference.test_run, reference.protocol, info.classes, settings, info.feature_input
    )

    predictions = model(reference.at_end).predictions
    np.testing.assert_array_equal(run.ends, predictions.ends)
    np.testing.assert_array_equal(
        reference.bundle.predict_proba(run.features), predictions.probabilities
    )


def test_the_scores_at_215_s(reference: ReferenceRun) -> None:
    scores = model(reference.at_split).scores
    seconds, blocks = scores.seconds, scores.blocks

    assert seconds.balanced_accuracy == pytest.approx(0.6990055504162813, abs=1e-12)
    assert seconds.chance == 0.5
    assert seconds.n_scored == 186
    assert seconds.confusion.tolist() == [[65, 29], [27, 65]]
    assert (blocks.n_right, len(blocks.completed)) == (12, 19)
    assert blocks.median_switch_seconds == pytest.approx(6.968, abs=1e-9)
    assert len(blocks.switch_seconds) == 18


def test_the_prediction_at_215_s(reference: ReferenceRun) -> None:
    now = model(reference.at_split).now

    assert reference.bundle.info.classes.names[now.predicted] == "tapping"
    assert now.probability == pytest.approx(0.9991556338874686, abs=1e-12)
    assert now.since_seconds == pytest.approx(212.968, abs=1e-9)


def test_the_scores_over_the_whole_run(reference: ReferenceRun) -> None:
    scores = model(reference.at_end).scores
    seconds, blocks = scores.seconds, scores.blocks

    assert seconds.balanced_accuracy == pytest.approx(0.7744360902255639, abs=1e-12)
    assert seconds.n_scored == 306
    assert seconds.confusion.tolist() == [[121, 33], [36, 116]]
    assert (blocks.n_right, len(blocks.completed)) == (23, 31)
