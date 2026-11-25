"""The offline regimes: causal equals the sweep, zero-phase has no delay and replaces only the
band-pass, and k-fold never predicts a window with a model that trained on it."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import hilbert, sosfilt, sosfiltfilt

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score_trials
from fnirs_analyses.core.events import Marker
from fnirs_analyses.processing.common_average import CommonAverage
from fnirs_analyses.processing.filters import BandPassParams, bandpass_sos
from fnirs_analyses.processing.presets import (
    REFERENCE,
    SWEEP,
    TS_INSPIRED,
    Preset,
    StageSettings,
)
from fnirs_analyses.session.preparation import process_run
from tests.fnirs_analyses.helpers import REPO_ROOT
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import TAPS_PER_GROUP
from tools.experiments import offline_regimes
from tools.experiments.offline_regimes import (
    BOTH,
    CAUSAL,
    KFOLD,
    REGIMES,
    SWEEP_TEST,
    SWEEP_TIMES,
    ZERO_PHASE,
    ZeroPhaseCache,
    ZeroPhaseSignal,
    band_pass_of,
    check_reproduces,
    configuration_and_splits,
    fold_of,
    kfold_predictions,
    pooled_trial_scores,
    score_subject,
    sweep_curves,
    zero_phase,
)
from tools.experiments.signal_cache import SignalCache
from tools.experiments.splits import ALL_TRIALS, between_runs_split
from tools.experiments.sweep import Configuration, sweep
from tools.experiments.sweep_dataset import DATASETS, GRIDS, TEST, grids, stage_splits

FINGER_TAPPING = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
RATE_HZ = 3.91  # finger-tapping-2025's
# The chosen configuration's signal: the Sweep preset's band-pass, then the common average.
WITH_CAR = Preset("Sweep + CAR", (*SWEEP.stages, StageSettings("common_average")))


def envelope_delay(filtered: np.ndarray, times: np.ndarray, centre: float) -> float:
    """Return how far after ``centre`` the filtered packet's energy lies, in s: the centroid of
    its squared envelope, so the group delay at the packet's frequency."""
    energy = np.abs(hilbert(filtered)) ** 2
    return float(np.sum(times * energy) / np.sum(energy) - centre)


def test_the_zero_phase_band_pass_has_no_group_delay_and_the_causal_one_does() -> None:
    sos = bandpass_sos(SWEEP.stages[-1].params, RATE_HZ)
    times = np.arange(0.0, 1200.0, 1 / RATE_HZ)
    centre = 600.0
    # A 0.1 Hz wave packet, narrow in frequency: its envelope moves by the group delay there.
    packet = np.exp(-0.5 * ((times - centre) / 60.0) ** 2) * np.sin(
        2 * np.pi * 0.1 * (times - centre)
    )

    both_ways = zero_phase(sos, packet[:, None])[:, 0]
    one_way = sosfilt(sos, packet)  # the causal filter's direction

    assert abs(envelope_delay(both_ways, times, centre)) < 1e-3
    # The sweep's record: the chosen filter's group delay at 0.1 Hz is 1.91 s.
    assert envelope_delay(one_way, times, centre) == pytest.approx(1.91, abs=0.05)
    # Zero phase too: the output lines up with the input at lag 0, the causal one later.
    middle = slice(len(times) // 4, 3 * len(times) // 4)
    lags = np.arange(-20, 21)
    for out, lag in ((both_ways, 0), (one_way, 3)):  # 0.77 s phase delay at 3.91 Hz: 3 samples
        match = [np.dot(packet[middle], np.roll(out, -step)[middle]) for step in lags]
        assert lags[int(np.argmax(match))] == lag


def test_zero_phase_filters_each_columns_finite_samples_and_keeps_the_rest_nan() -> None:
    sos = bandpass_sos(BandPassParams(0.02, 0.2, 2), RATE_HZ)
    rng = np.random.default_rng(0)
    values = rng.normal(size=(400, 3))
    values[50:60, 1] = np.nan
    values[:, 2] = np.nan

    out = zero_phase(sos, values)

    assert np.allclose(out[:, 0], sosfiltfilt(sos, values[:, 0]))
    finite = np.isfinite(values[:, 1])
    assert np.isnan(out[~finite, 1]).all()
    assert np.allclose(out[finite, 1], sosfiltfilt(sos, values[finite, 1]))
    assert np.isnan(out[:, 2]).all()


def test_only_the_band_pass_then_the_common_average_has_a_zero_phase_version() -> None:
    assert band_pass_of(WITH_CAR) == BandPassParams(0.02, 0.2, 2)
    car_first = Preset(
        "CAR first", (*SWEEP.stages[:2], StageSettings("common_average"), SWEEP.stages[2])
    )
    for other in (SWEEP, REFERENCE, TS_INSPIRED, car_first):
        with pytest.raises(ValueError, match="standard band-pass, then the common average"):
            band_pass_of(other)


def test_folds_are_stratified_seeded_and_cover_every_labelled_window_once() -> None:
    classes = np.array([NO_CLASS] * 5 + [0] * 50 + [1] * 30 + [NO_CLASS] * 3)

    folds = fold_of(classes, 10, 0)

    assert np.array_equal(folds, fold_of(classes, 10, 0))
    assert not np.array_equal(folds, fold_of(classes, 10, 1))
    assert (folds[classes == NO_CLASS] == 0).all()
    labelled = classes != NO_CLASS
    for number in range(10):
        here = labelled & (folds == number)
        assert np.sum(classes[here] == 0) == 5 and np.sum(classes[here] == 1) == 3


@pytest.fixture
def study(tmp_path: Path, rng: np.random.Generator):  # noqa: ANN201 - a SweepDataset
    """Return a synthetic dataset of two subjects with two runs, as finger-tapping-2025's entry
    reads it, without its guard."""
    folder = rounds.new_dataset(tmp_path / "data")
    for subject in ("01", "02"):
        for run in (1, 2):
            rounds.add_run(folder, subject, run, rounds.tap_recording(rng))
    return replace(DATASETS["finger-tapping-2025"], name="study", path=folder, included=None)


def logistic(study) -> Configuration:  # noqa: ANN001 - a SweepDataset
    """Return the sweep's logistic regression at its base point on the synthetic dataset, with
    a signal like the chosen configuration's (band-pass, then common average) and a 4 s
    window."""
    (grid,) = grids(study)
    default = next(item for item in GRIDS["default"](grid) if item.model == "logistic")
    setup = replace(
        default.setup,
        preset=WITH_CAR,
        window=replace(default.setup.window, window_seconds=4.0),
    )
    return replace(default, setup=setup)


def splits_of(study):  # noqa: ANN001, ANN201
    """Return the synthetic subjects' test splits, run 1 → 2, cut for a 10 s W_max."""
    return stage_splits(study, TEST, 10.0)


def test_the_causal_regime_is_the_sweeps_causal_scoring(study) -> None:  # noqa: ANN001
    configuration = logistic(study)
    splits = splits_of(study)

    found = [score_subject(split, configuration, 10.0) for split in splits]
    swept = sweep(splits, [configuration], replays=1)

    for result, score in zip(found, swept.scores, strict=True):
        assert result.subject == score.subject
        expected = score.curves[ALL_TRIALS]
        assert np.array_equal(
            result.curves[CAUSAL].balanced_accuracy, expected.balanced_accuracy, equal_nan=True
        )
        assert np.array_equal(result.curves[CAUSAL].predicted, expected.predicted)
    assert set(found[0].curves) == set(REGIMES)
    every = {
        (score.subject, float(t)): float(value)
        for score in swept.scores
        for t, value in zip(
            score.curves[ALL_TRIALS].times_seconds,
            score.curves[ALL_TRIALS].balanced_accuracy,
            strict=True,
        )
    }
    # The sweep stores t = -5 … 10 s; the curves here run longer, and only its times count.
    wanted = {key: value for key, value in every.items() if key[1] in set(SWEEP_TIMES)}
    assert check_reproduces(found, wanted) == len(splits) * len(SWEEP_TIMES) == len(wanted)
    with pytest.raises(ValueError, match="has 32 values, the sweep 33"):
        check_reproduces(found, {**wanted, ("01", 11.0): 0.5})
    wanted[next(iter(wanted))] += 1e-12
    with pytest.raises(ValueError, match="differ from the sweep's"):
        check_reproduces(found, wanted)


def test_the_sweeps_curve_is_read_from_its_wide_selected_csv(tmp_path: Path, study) -> None:  # noqa: ANN001
    configuration = logistic(study)
    columns = [f"t{int(t):+d}" for t in SWEEP_TIMES]
    header = "pool,model,configuration,subject,objective_on_dev,objective," + ",".join(columns)

    def row(pool: str, model: str, subject: str, offset: float) -> str:
        values = ",".join(str(offset + index / 100) for index in range(len(columns)))
        return f"{pool},{model},{configuration.id},{subject},0.7,0.7,{values}"

    path = tmp_path / "selected.csv"
    lines = [
        header,
        row("lda", "lda", "01", 0.1),
        row("overall", configuration.model, "01", 0.2),
        row("overall", configuration.model, "02", 0.3),
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    found = sweep_curves(path, configuration)

    assert len(found) == 2 * len(SWEEP_TIMES)
    assert found[("01", -5.0)] == 0.2
    assert found[("02", 10.0)] == pytest.approx(0.3 + 0.15)


def test_the_zero_phase_signal_replaces_the_band_pass_and_nothing_else(study) -> None:  # noqa: ANN001
    configuration = logistic(study)
    (split, _) = splits_of(study)
    setup = configuration.setup
    causal = SignalCache()
    prepared = causal.prepared(split.test, setup)
    program = causal.signal(split.test, setup)

    signal = ZeroPhaseSignal(program)

    hb = program.history("hb")
    reference = CommonAverage(program.pipeline.tap("hb"))
    expected = reference.process(hb.times, zero_phase(signal.sos, hb.values))
    assert np.array_equal(signal.history("filtered").values, expected, equal_nan=True)
    # The common average is applied: without it the zero-phase signal differs.
    assert not np.allclose(
        signal.history("filtered").values, zero_phase(signal.sos, hb.values), equal_nan=True
    )
    assert not np.allclose(
        signal.history("filtered").values, program.history("filtered").values, equal_nan=True
    )
    for tap in ("raw", "od", "hb"):
        assert signal.history(tap) is program.history(tap)
    cache = ZeroPhaseCache(causal)
    assert cache.prepared(split.test, setup) is prepared
    zero, one_way = cache.windows(split.test, setup), causal.windows(split.test, setup)
    assert np.array_equal(zero.ends, one_way.ends)
    assert np.array_equal(zero.classes, one_way.classes)
    # The guard: a signal whose filtered tap isn't the causal band-pass and common average of its
    # hb tap is refused: here another band-pass, or the same one without the common average.
    for made_with in (Preset("Reference + CAR", (*REFERENCE.stages, WITH_CAR.stages[-1])), SWEEP):
        other = process_run(prepared, made_with, setup.processing_sample_rate_hz)
        with pytest.raises(ValueError, match="aren't the filtered tap"):
            ZeroPhaseSignal(_with_preset(other, WITH_CAR))


def _with_preset(signal, preset):  # noqa: ANN001, ANN202
    """Return ``signal`` claiming ``preset`` while its filtered tap was made with another."""

    class Claims:
        def __init__(self) -> None:
            self.pipeline = _PipelineClaiming(signal.pipeline, preset)

        def history(self, tap):  # noqa: ANN001, ANN202
            return signal.history(tap)

    return Claims()


class _PipelineClaiming:
    def __init__(self, pipeline, preset) -> None:  # noqa: ANN001
        self._pipeline = pipeline
        self.preset = preset
        self.context = pipeline.context

    def tap(self, name):  # noqa: ANN001, ANN202
        return self._pipeline.tap(name)


class Memorising:
    """An estimator that says class 1 with certainty for a window it trained on, else class 0."""

    def fit(self, features: np.ndarray, classes: np.ndarray) -> Memorising:
        self.seen = {np.nan_to_num(row).tobytes() for row in features}
        self.classes_ = np.unique(classes)
        return self

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        trained = np.array([np.nan_to_num(row).tobytes() in self.seen for row in features])
        return np.column_stack([~trained, trained]).astype(float)


def test_no_window_is_predicted_by_a_model_that_trained_on_it(study) -> None:  # noqa: ANN001
    configuration = replace(logistic(study), factory=lambda seed: Memorising(), parameters={})
    (split, _) = splits_of(study)
    signals = SignalCache()
    runs = [signals.windows(path, configuration.setup) for path in (split.train.path, split.test)]

    predictions, folds = kfold_predictions(runs, configuration, "memorising", 0)

    for found, run, fold in zip(predictions, runs, folds, strict=True):
        assert np.array_equal(found.ends, run.ends)  # every window, before onset too
        assert np.isfinite(found.probabilities).all()
        assert (found.probabilities[:, 1] == 0).all()  # none was in its model's training
        assert len(np.unique(fold[run.classes != NO_CLASS])) == 10
    # A model that trained on everything would know every labelled window: the check bites.
    whole = Memorising().fit(np.vstack([run.features for run in runs]), np.zeros(1))
    assert (whole.predict_proba(runs[1].features)[:, 1] == 1).all()


def test_pooled_trials_score_as_one_curve_over_both_runs() -> None:
    classes = Classes((("rest", ("rest",)), ("tapping", ("thumb",))))
    rng = np.random.default_rng(3)

    def run(n_trials: int) -> tuple[Predictions, tuple[Marker, ...]]:
        markers = tuple(
            Marker(20.0 + 10.0 * i, "thumb" if i % 2 else "rest") for i in range(n_trials)
        )
        ends = np.arange(10.0, 20.0 + 10.0 * n_trials + 15.0)
        p = rng.uniform(size=len(ends))
        unknown = np.full(len(ends), np.nan)
        return Predictions(ends, np.column_stack([p, 1 - p]), unknown, unknown), markers

    first, second = run(8), run(6)
    parts = [
        score_trials(predictions, classes, markers, within_trial=False)
        for predictions, markers in (first, second)
    ]

    one = pooled_trial_scores(parts[:1])
    assert np.array_equal(one.balanced_accuracy, parts[0].balanced_accuracy, equal_nan=True)
    assert np.array_equal(one.n_trials, parts[0].n_trials)
    # Both runs on one axis, far apart, score the same as the pooled curve.
    offset = 10_000.0
    shifted = Predictions(
        np.concatenate([first[0].ends, second[0].ends + offset]),
        np.vstack([first[0].probabilities, second[0].probabilities]),
        np.full(len(first[0].ends) + len(second[0].ends), np.nan),
        np.full(len(first[0].ends) + len(second[0].ends), np.nan),
    )
    gap = (Marker(first[1][-1].time + 30.0, "final rest"),)
    markers = first[1] + gap + tuple(Marker(m.time + offset, m.value) for m in second[1])
    together = score_trials(shifted, classes, markers, within_trial=False)
    pooled = pooled_trial_scores(parts)
    assert np.allclose(pooled.balanced_accuracy, together.balanced_accuracy, equal_nan=True)
    assert np.array_equal(pooled.n_trials, together.n_trials)


@pytest.mark.data
def test_on_finger_tapping_the_causal_regime_reproduces_the_sweeps_selected_csv() -> None:
    if not FINGER_TAPPING.is_dir():
        pytest.skip(f"needs the dataset {FINGER_TAPPING}")
    configuration, splits, longest = configuration_and_splits()
    split = next(item for item in splits if item.subject == "01")

    result = score_subject(split, configuration, longest)

    wanted = {
        key: value
        for key, value in sweep_curves(SWEEP_TEST / "selected.csv", configuration).items()
        if key[0] == "01"
    }
    assert check_reproduces([result], wanted) == len(SWEEP_TIMES)
    assert configuration.name == offline_regimes.CONFIGURATION
    assert result.trials[CAUSAL] == result.trials[ZERO_PHASE]
    assert result.trials[KFOLD] > result.trials[CAUSAL]  # both runs' trials
    run_1 = between_runs_split("01", split.test, split.train.path, TAPS_PER_GROUP, longest)
    classes = configuration.setup.classes
    in_run_1 = [m for m in run_1.test_trials[ALL_TRIALS] if classes.index_of(m.value) != NO_CLASS]
    assert result.trials[KFOLD] == result.trials[CAUSAL] + len(in_run_1)


def test_the_kfold_run_two_curve_scores_causals_trials_from_the_pooled_predictions(
    study,  # noqa: ANN001
) -> None:
    configuration = logistic(study)
    (split, _) = splits_of(study)

    result = score_subject(split, configuration, 10.0)

    for regime in (KFOLD, BOTH):
        run_two = result.run_two[regime]
        assert np.array_equal(run_two.onsets, result.curves[CAUSAL].onsets)
        pooled = result.curves[regime]
        # The pooled curve's last trials are run 2's, scored on the same predictions.
        assert np.array_equal(pooled.predicted[-len(run_two.onsets) :], run_two.predicted)
        assert len(pooled.onsets) > len(run_two.onsets)
