"""Tests for classify/training.py: batch windows equal live, the session axis, masking bad pairs,
mismatched runs and the bundle's metrics."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from fnirs_analyses.classify.bundle import TrainingFile
from fnirs_analyses.classify.feature_stream import FeatureStream
from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.runs import prepare_run
from fnirs_analyses.classify.tasks import NO_CLASS
from fnirs_analyses.classify.training import (
    RunWindows,
    TrainingSettings,
    fit_bundle,
    run_features,
    run_windows,
    train_bundle,
    with_classes,
)
from fnirs_analyses.core.baseline import BaselineWindow, FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.presets import TS_INSPIRED
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
SETTINGS = TrainingSettings("synthetic lda", helpers.REST_VS_TASK, baseline_rule=FirstSeconds(20.0))


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(4))


def windows(recording: Recording, settings: TrainingSettings = SETTINGS) -> RunWindows:
    bundle = train_bundle([recording], PROTOCOL, settings)
    classes = settings.task.resolve(PROTOCOL)
    return run_windows(recording, PROTOCOL, classes, settings, bundle.info.feature_input)


def context(recording: Recording) -> PipelineContext:
    return PipelineContext(
        recording.channels, recording.sfreq, recording.montage, BaselineWindow(0.0, 20.0)
    )


def test_run_windows_equal_a_stream_fed_in_chunks(recording: Recording) -> None:
    run = windows(recording)
    feature_input = train_bundle([recording], PROTOCOL, SETTINGS).info.feature_input
    stream = FeatureStream(SETTINGS.preset, feature_input, SETTINGS.window, context(recording))

    pushed = [
        stream.push(recording.times[i : i + 7], recording.intensities[i : i + 7])
        for i in range(0, len(recording.times), 7)
    ]

    np.testing.assert_array_equal(np.concatenate([ends for ends, _ in pushed]), run.ends)
    np.testing.assert_array_equal(np.vstack([rows for _, rows in pushed]), run.features)
    assert run.ends[0] == 30.5
    assert len(run.ends) == 90


def test_the_bundle_on_batch_windows_equals_the_live_model(recording: Recording) -> None:
    bundle = train_bundle([recording], PROTOCOL, SETTINGS)
    run = windows(recording)
    model = LiveModel(bundle, context(recording))

    for i in range(0, len(recording.times), 7):
        model.push(recording.times[i : i + 7], recording.intensities[i : i + 7])

    predictions = model.log.view()
    np.testing.assert_array_equal(predictions.ends, run.ends)
    np.testing.assert_array_equal(predictions.probabilities, bundle.predict_proba(run.features))


def test_train_bundle_is_prepare_then_features_then_fit(recording: Recording) -> None:
    created = "2026-01-01T00:00:00+00:00"
    bundle = train_bundle([recording], PROTOCOL, SETTINGS, created=created)
    feature_input, classes = bundle.info.feature_input, bundle.info.classes

    run = prepare_run(recording, PROTOCOL, SETTINGS.baseline_rule)
    features = run_features(run, SETTINGS.preset, SETTINGS.window, feature_input)
    windows = with_classes(features, run, classes, SETTINGS.window.delay_seconds)
    fitted = fit_bundle(
        [windows],
        classes,
        feature_input,
        SETTINGS,
        sfreq=recording.sfreq,
        wavelengths_nm=recording.wavelengths,
        protocol_name=PROTOCOL.name,
        created=created,
    )

    assert fitted.info.to_dict() == bundle.info.to_dict()
    np.testing.assert_array_equal(
        fitted.predict_proba(windows.features), bundle.predict_proba(windows.features)
    )
    np.testing.assert_array_equal(
        windows.ends, run_windows(recording, PROTOCOL, classes, SETTINGS, feature_input).ends
    )


def test_the_age_and_ts_rate_reach_ts_methods_but_not_the_bundle(recording: Recording) -> None:
    settings = replace(SETTINGS, preset=TS_INSPIRED)
    ts = {"participant_age_years": 30, "processing_sample_rate_hz": 4.5}
    bundle = train_bundle([recording], PROTOCOL, settings, **ts)
    classes = settings.task.resolve(PROTOCOL)

    run = run_windows(recording, PROTOCOL, classes, settings, bundle.info.feature_input, **ts)
    model = LiveModel(bundle, replace(context(recording), **ts))
    model.push(recording.times, recording.intensities)

    np.testing.assert_array_equal(
        model.log.view().probabilities, bundle.predict_proba(run.features)
    )
    plain = run_windows(recording, PROTOCOL, classes, settings, bundle.info.feature_input)
    assert not np.array_equal(plain.features, run.features)
    assert "participant_age_years" not in str(bundle.info.to_dict())


def test_windows_are_on_the_session_axis(recording: Recording) -> None:
    shifted = replace(
        recording,
        times=recording.times + 1000.0,
        triggers=tuple(Trigger(t.time + 1000.0, t.value) for t in recording.triggers),
    )

    run, moved = windows(recording), windows(shifted)

    np.testing.assert_array_equal(moved.ends, run.ends)
    np.testing.assert_array_equal(moved.features, run.features)
    np.testing.assert_array_equal(moved.classes, run.classes)


def test_classes_come_from_the_label_at_the_delay(recording: Recording) -> None:
    run = windows(recording)

    # The label at e − 5 s: task (index 1) from 20 s, rest (0) from 30 s, task from 45 s, …
    assert run.classes[run.ends == 30.5] == [1]
    assert run.classes[run.ends == 34.5] == [1]
    assert run.classes[run.ends == 35.5] == [0]
    assert run.classes[run.ends == 50.5] == [1]
    assert NO_CLASS not in run.classes


def test_an_unresolvable_baseline_names_the_run(recording: Recording) -> None:
    settings = replace(SETTINGS, baseline_rule=ProtocolBaseline())
    without_triggers = replace(recording, name="no markers", triggers=())

    with pytest.raises(ValueError, match="no markers: the baseline \\(protocol baseline\\)"):
        train_bundle([without_triggers], PROTOCOL, settings)


def test_bad_pairs_are_nan_in_the_training_windows() -> None:
    recording = helpers.classify_recording(np.random.default_rng(4), uncoupled_pairs=(2,))
    feature_input = train_bundle([recording], PROTOCOL, SETTINGS).info.feature_input

    run = windows(recording)

    mask = feature_input.pair_mask({"S2_D2"})
    assert run.imputed == ("S2_D2",)
    assert mask.sum() == 4  # hbo and hbr, mean and slope each
    assert np.isnan(run.features[:, mask]).all()
    assert np.isfinite(run.features[:, ~mask]).all()


def test_good_pairs_are_kept(recording: Recording) -> None:
    run = windows(recording)

    assert run.imputed == ()
    assert np.isfinite(run.features).all()


def test_the_bundle_info(recording: Recording) -> None:
    files = (TrainingFile("synthetic.nirs", "ab" * 32),)

    bundle = train_bundle(
        [recording], PROTOCOL, SETTINGS, training_files=files, git_commit="c" * 40
    )

    info = bundle.info
    assert info.name == "synthetic lda"
    assert info.classes.names == ("rest", "task")
    assert info.feature_input.tap == "filtered"
    assert info.feature_input.names()[:2] == ("S1_D1 hbo mean", "S1_D1 hbo slope")
    assert info.sfreq == recording.sfreq
    assert info.wavelengths_nm == (760.0, 850.0)
    assert info.baseline_rule == FirstSeconds(20.0)
    assert info.protocol_name == "synthetic"
    assert info.training_files == files
    assert info.git_commit == "c" * 40
    assert datetime.fromisoformat(info.created).utcoffset().total_seconds() == 0


def test_the_metrics_count_windows_per_class(recording: Recording) -> None:
    metrics = train_bundle([recording], PROTOCOL, SETTINGS).info.training_metrics

    assert set(metrics) == {
        "windows",
        "windows rest",
        "windows task",
        "training balanced accuracy",
    }
    assert metrics["windows"] == 90
    assert metrics["windows rest"] + metrics["windows task"] == 90
    assert 0.5 < metrics["training balanced accuracy"] <= 1.0


def test_several_runs_are_stacked(recording: Recording) -> None:
    other = helpers.classify_recording(np.random.default_rng(5))

    metrics = train_bundle([recording, other], PROTOCOL, SETTINGS).info.training_metrics

    assert metrics["windows"] == 180


def test_runs_with_other_channels_are_rejected(recording: Recording) -> None:
    three_pairs = helpers.as_recording(helpers.synthetic_recording(n_pairs=3), name="three")

    with pytest.raises(ValueError, match="three: its channels differ"):
        train_bundle([recording, three_pairs], PROTOCOL, SETTINGS)


def test_runs_at_another_rate_are_rejected(recording: Recording) -> None:
    faster = helpers.as_recording(helpers.synthetic_recording(sfreq=8.0), name="faster")

    with pytest.raises(ValueError, match=re.escape("faster: 8.00 Hz is more than 1 %")):
        train_bundle([recording, faster], PROTOCOL, SETTINGS)


def test_a_class_without_windows_is_rejected(rng: np.random.Generator) -> None:
    synthetic = helpers.synthetic_recording(
        blocks=((1, 20.0), (2, 100.0)), noise=0.002, pulse_amplitude=0.01, rng=rng
    )

    with pytest.raises(ValueError, match="has no training windows"):
        train_bundle([helpers.as_recording(synthetic)], PROTOCOL, SETTINGS)


def test_no_recordings_is_an_error() -> None:
    with pytest.raises(ValueError, match="at least one recording"):
        train_bundle([], PROTOCOL, SETTINGS)
