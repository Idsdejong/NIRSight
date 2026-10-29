"""The reference run (spec "Reference numbers"): LDA rest vs tapping trained on S01R1 as
train_bundle.py does, replayed on S01R2 through a Session, with a snapshot at 215.0 s and at the
end.

Our numbers are frozen here as the regression test; spec "Reference numbers" says why they differ
from the prototype's. Change them only with a note there saying why.
"""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.training import TrainingSettings, run_windows
from fnirs_analyses.classify.windows import label_margins
from fnirs_analyses.session.commands import LoadBundle, Seek
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.snapshot import ModelStatus, Snapshot
from fnirs_analyses.sources.file import FileSource
from fnirs_analyses.sources.reader import SyncFeed
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.helpers import ReferenceRun

pytestmark = pytest.mark.data

SPLIT_SECONDS = helpers.REFERENCE_SPLIT_SECONDS


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> ReferenceRun:
    if not all(path.is_file() for path in helpers.REFERENCE_FILES):
        pytest.skip("needs S01R1 and S01R2")
    return helpers.reference_run(tmp_path_factory.mktemp("bundles") / "s01r1_lda")


def model(snapshot: Snapshot) -> ModelStatus:
    assert snapshot.model is not None
    return snapshot.model


def test_the_split_is_at_215_s(reference: ReferenceRun) -> None:
    assert reference.at_split.stream.newest_time == pytest.approx(SPLIT_SECONDS, abs=0.3)
    assert model(reference.at_split).predictions.ends[-1] < SPLIT_SECONDS


def test_the_first_prediction_follows_the_protocol_baseline(reference: ReferenceRun) -> None:
    # .nirs snaps the trigger after the initial rest to a sample: 19.968 s, not 20.0 s. Label
    # times sit half a step after it, so the first end is 19.968 + 5 + 5.5 s.
    assert model(reference.at_end).first_end_seconds == pytest.approx(30.468, abs=1e-9)


def test_no_label_time_is_near_a_trigger(reference: ReferenceRun) -> None:
    snapshot = reference.at_end

    margins = label_margins(snapshot.triggers, model(snapshot).predictions.ends, 5.0)

    assert margins.min() == pytest.approx(0.308, abs=1e-9)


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

    assert seconds.balanced_accuracy == pytest.approx(0.7839181286549708, abs=1e-12)
    assert seconds.chance == 0.5
    assert seconds.n_scored == 185
    assert seconds.confusion.tolist() == [[74, 21], [19, 71]]
    assert (blocks.n_right, len(blocks.completed)) == (16, 18)
    assert blocks.median_switch_seconds == pytest.approx(6.372, abs=1e-9)
    assert len(blocks.switch_seconds) == 17


def test_the_prediction_at_215_s(reference: ReferenceRun) -> None:
    now = model(reference.at_split).now

    assert reference.bundle.info.classes.names[now.predicted] == "tapping"
    assert now.probability == pytest.approx(0.9175082963725171, abs=1e-12)
    assert now.since_seconds == pytest.approx(213.468, abs=1e-9)


def test_a_seek_to_215_s_gives_the_same_result(reference: ReferenceRun) -> None:
    expected = reference.at_split
    clock = helpers.FakeClock()
    source = FileSource(reference.test_run, clock=clock)
    session = Session(
        SyncFeed(source, clock=clock), expected.settings, transport=source, clock=clock
    )
    session.step([LoadBundle(expected.model.path)])

    # The packet of the split's newest sample ends within 0.25 s of it.
    session.step([Seek(expected.stream.newest_time + 0.25)])
    while source.progress.seek_to_seconds is not None or session.behind:
        session.step()
    found = session.snapshot()

    assert found.stream.newest_time == expected.stream.newest_time
    assert found.triggers == expected.triggers
    np.testing.assert_array_equal(found.model.predictions.ends, model(expected).predictions.ends)
    np.testing.assert_array_equal(
        found.model.predictions.probabilities, model(expected).predictions.probabilities
    )
    assert found.model.scores.seconds.balanced_accuracy == pytest.approx(
        0.7839181286549708, abs=1e-12
    )
    assert found.model.scores.blocks.n_right == 16


def test_the_scores_over_the_whole_run(reference: ReferenceRun) -> None:
    scores = model(reference.at_end).scores
    seconds, blocks = scores.seconds, scores.blocks

    assert seconds.balanced_accuracy == pytest.approx(0.8262365591397849, abs=1e-12)
    assert seconds.n_scored == 305
    assert seconds.confusion.tolist() == [[128, 27], [26, 124]]
    assert (blocks.n_right, len(blocks.completed)) == (29, 31)
