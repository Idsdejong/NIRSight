"""RQ4's redone sweep: its grid's two blocks, the resolution and training-window axes, the
class-balanced models and the nested leave-one-run-out fits."""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from fnirs_analyses.classify.features import segment_names
from fnirs_analyses.classify.model import Classes
from fnirs_analyses.classify.steps import BalancedClasses
from fnirs_analyses.core.events import Marker
from tools.datasets.finger_tapping import L1
from tools.experiments import rq4_grid
from tools.experiments.grid import PER_SECOND, RESOLUTION, TRAINING, WHOLE_WINDOW, input_features
from tools.experiments.rq4_sweep import own_fits
from tools.experiments.sweep import ALL_WINDOWS, WITHIN_ONE_TRIAL, windows_to_train_on
from tools.training.training import TrainingSetup

N_PAIRS = 48
GRID = rq4_grid.grid("L1", TrainingSetup(L1.classes), N_PAIRS, "rest")


@pytest.fixture(scope="module")
def configurations() -> list:
    return rq4_grid.configurations(GRID)


def test_every_model_gets_the_factorial_and_the_same_budget(configurations: list) -> None:
    counts = Counter((item.model, rq4_grid.block_of(item)) for item in configurations)
    models = [model.name for model in rq4_grid.MODELS]
    # 6 sets × (2 resolutions × 9 windows of 2–10 s + 1 s) × 3 counts kept × 2 references.
    assert all(counts[model, "factorial"] == 6 * (2 * 9 + 1) * 3 * 2 for model in models)
    assert len({counts[model, "screen"] for model in models}) == 1


def test_per_second_reads_each_feature_once_per_second_and_skewness_whole(
    configurations: list,
) -> None:
    point = {
        **rq4_grid.BASE,
        "window_seconds": 3.0,
        "features": "mean+slope+skewness+kurtosis",
        RESOLUTION: PER_SECOND,
    }
    assert input_features(point) == (
        *segment_names(3, "mean"),
        *segment_names(3, "slope"),
        "skewness",
        "kurtosis",
    )
    assert input_features({**point, RESOLUTION: WHOLE_WINDOW}) == (
        "mean",
        "slope",
        "skewness",
        "kurtosis",
    )
    one_second = [item for item in configurations if item.values["window_seconds"] == 1.0]
    assert {item.values[RESOLUTION] for item in one_second} == {WHOLE_WINDOW}


def test_the_screen_varies_label_delay_and_training_windows(configurations: list) -> None:
    assert {item.values["delay_seconds"] for item in configurations} == {0.0, 3.0, 6.0}
    assert {item.training_windows for item in configurations} == {ALL_WINDOWS, WITHIN_ONE_TRIAL}
    assert all(item.training_windows == item.values[TRAINING] for item in configurations)


def test_within_one_trial_keeps_only_windows_without_a_marker_inside() -> None:
    markers = [Marker(10.0, "rest"), Marker(20.0, "thumb"), Marker(30.0, "rest")]
    ends = np.arange(12.5, 40.0, 1.0)
    windows = SimpleNamespace(ends=ends, subset=lambda keep: ends[keep])
    configuration = SimpleNamespace(
        training_windows=WITHIN_ONE_TRIAL,
        setup=SimpleNamespace(window=SimpleNamespace(window_seconds=4.0, delay_seconds=3.0)),
    )

    kept = windows_to_train_on(configuration, windows, markers)

    # Label time e − 3 with its span [e − 7, e − 3): no marker at 10, 20 or 30 s inside.
    spans = [(end - 7.0, end - 3.0) for end in kept]
    assert all(not (start <= time < stop) for start, stop in spans for time in (10, 20, 30))
    assert 26.5 not in kept and 27.5 in kept and 33.5 not in kept


def test_balanced_classes_gives_lda_equal_priors_and_others_balanced_weights() -> None:
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.linear_model import LogisticRegression

    rng = np.random.default_rng(0)
    features = rng.normal(size=(120, 3))
    classes = np.array([0] * 100 + [1] * 20)
    lda = BalancedClasses(LinearDiscriminantAnalysis()).fit(features, classes)
    assert lda.estimator_.priors == pytest.approx([0.5, 0.5])
    weighted = BalancedClasses(LogisticRegression()).fit(features, classes)
    plain = LogisticRegression(class_weight="balanced").fit(features, classes)
    assert weighted.predict_proba(features) == pytest.approx(plain.predict_proba(features))
    assert list(weighted.classes_) == [0, 1]


def test_the_nested_fits_leave_out_each_run_and_each_pair() -> None:
    fits = own_fits((1, 2, 3, 4, 5))

    assert len(fits) == 15
    assert fits[:5] == [((run,), (run,)) for run in (1, 2, 3, 4, 5)]
    assert ((2, 4), (2, 4)) in fits
    assert len(own_fits((1, 2, 3, 4))) == 10


def test_ids_are_the_same_on_every_dataset() -> None:
    other = rq4_grid.grid(
        "L1",
        TrainingSetup(Classes((("rest", ("still",)), ("tapping", ("thumb",))))),
        N_PAIRS,
        "rest",
    )
    assert [item.id for item in rq4_grid.configurations(other)][:50] == [
        item.id for item in rq4_grid.configurations(GRID)
    ][:50]


def test_batched_predictions_give_every_window_the_sessions_class() -> None:
    from fnirs_analyses.classify.model import Model
    from tools.experiments.batch_scoring import TIE_MARGIN, batched_probabilities

    class Estimator:
        """Rounds a batch differently from single rows, as BLAS does."""

        def predict_proba(self, rows: np.ndarray) -> np.ndarray:
            p = rows[:, :1] + (1e-15 if len(rows) > 1 else 0.0)
            return np.hstack([p, 1 - p])

    info = SimpleNamespace(feature_input=SimpleNamespace(names=lambda: ("a",)), classes=(0, 1))
    model = Model(info, Estimator())
    rows = np.array([[0.2], [0.5], [0.5 + TIE_MARGIN / 10], [0.9]])

    found = batched_probabilities(model, rows)

    assert np.array_equal(found[1:3], model.predict_proba(rows[1:3]))  # near a tie: one by one
    assert np.array_equal(found.argmax(1), model.predict_proba(rows).argmax(1))
