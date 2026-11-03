"""Tests for classify/checks.py: the eight model checks, their levels and the channels a model
fills in."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, Flag, QualityMetrics
from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.classify.checks import (
    ChannelUse,
    Check,
    CheckLevel,
    RunFacts,
    channel_use,
    check_model,
    first_failure,
    imputed_pairs,
)
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.model import ModelInfo, RecordingRef, TrainedRecording
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineRule, BaselineWindow, FirstSeconds
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, Preset
from tests.fnirs_analyses import helpers

RULE = FirstSeconds(20.0)
PASSED, WARNING, FAILED = CheckLevel.PASSED, CheckLevel.WARNING, CheckLevel.FAILED
# The Reference stages without the band-pass: the filtered tap is Hb.
MINE = Preset("Mine", (*REFERENCE.stages[:2], replace(REFERENCE.stages[2], enabled=False)))


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(1))


@pytest.fixture(scope="module")
def info(recording: Recording) -> ModelInfo:
    return helpers.synthetic_model(recording).info


def context_of(recording: Recording) -> PipelineContext:
    return PipelineContext.of(recording)


def facts(
    context: PipelineContext, rule: BaselineRule = RULE, preset: Preset = REFERENCE
) -> RunFacts:
    """Return the facts of a session viewing ``preset`` on ``context``'s data."""
    return RunFacts.of(Pipeline.build(preset, context), rule)


def check_named(checks: tuple[Check, ...], name: str) -> Check:
    return next(check for check in checks if check.name == name)


def test_every_check_passes_for_matching_data(info: ModelInfo, recording: Recording) -> None:
    checks = check_model(info, facts(context_of(recording)))

    assert checks == (
        Check("Channels", PASSED, "4 of 4 matched"),
        Check("Wavelengths", PASSED, "760, 850 nm, as trained"),
        Check("Rate", PASSED, "4.00 Hz, as trained"),
        Check("Baseline rule", PASSED, "first 20 s, as trained"),
        Check("Preset", PASSED, "Reference, as trained"),
        Check("Processing rate", PASSED, "the source rate, as trained"),
        Check("Processing", PASSED, "filtered tap available"),
        Check("Training data", PASSED, "not trained on this recording"),
    )
    assert first_failure(checks) is None


def test_a_missing_pair_fails_channels(info: ModelInfo) -> None:
    three_pairs = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))

    checks = check_model(info, facts(context_of(three_pairs)))

    assert first_failure(checks) == Check("Channels", FAILED, "3 of 4 matched; missing S4_D4")


def test_at_most_five_missing_pairs_are_named(info: ModelInfo, recording: Recording) -> None:
    channels = tuple(f"S{i}_D{i} hbo" for i in range(1, 11))
    wide = replace(info, feature_input=FeatureInput("filtered", channels, ("mean",)))

    check = check_model(wide, facts(context_of(recording)))[0]

    assert check.text == ("4 of 10 matched; missing S5_D5, S6_D6, S7_D7, S8_D8, S9_D9 and 1 more")


def test_other_wavelengths_fail(info: ModelInfo, recording: Recording) -> None:
    names = [channel.name.replace("850", "830") for channel in recording.channels]
    context = replace(context_of(recording), channels=describe_channels(names))

    checks = check_model(info, facts(context))

    assert check_named(checks, "Wavelengths") == Check(
        "Wavelengths", FAILED, "760, 830 nm; trained with 760, 850 nm"
    )
    assert check_named(checks, "Channels").level is FAILED


@pytest.mark.parametrize(("sfreq", "level"), [(4.03, PASSED), (3.97, PASSED), (8.0, FAILED)])
def test_rate_within_one_percent(
    sfreq: float, level: CheckLevel, info: ModelInfo, recording: Recording
) -> None:
    context = replace(context_of(recording), sfreq=sfreq)

    check = check_named(check_model(info, facts(context)), "Rate")

    assert check.level is level
    if level is FAILED:
        assert check.text == "8.00 Hz; trained at 4.00 Hz (more than 1 % apart)"


@pytest.mark.parametrize(
    ("rule", "text"),
    [
        (BaselineMarkers(), "baseline markers; trained with first 20 s"),
        (FirstSeconds(30.0), "first 30 s; trained with first 20 s"),
    ],
)
def test_another_baseline_rule_warns_without_blocking(
    rule: FirstSeconds | BaselineMarkers, text: str, info: ModelInfo, recording: Recording
) -> None:
    checks = check_model(info, facts(context_of(recording), rule))

    assert check_named(checks, "Baseline rule") == Check("Baseline rule", WARNING, text)
    assert first_failure(checks) is None


def test_another_view_preset_warns_and_a_renamed_copy_passes(
    info: ModelInfo, recording: Recording
) -> None:
    other = check_model(info, facts(context_of(recording), preset=MINE))
    copy = check_model(info, facts(context_of(recording), preset=replace(REFERENCE, name="Copy")))

    assert check_named(other, "Preset") == Check(
        "Preset", WARNING, "Mine is shown; trained with Reference"
    )
    assert first_failure(other) is None
    assert check_named(copy, "Preset") == Check("Preset", PASSED, "Copy, as trained")


@pytest.mark.parametrize(
    ("trained", "session", "level", "text"),
    [
        (None, 4.5, WARNING, "4.5 Hz; trained at the source rate"),
        (4.5, None, WARNING, "the source rate; trained at 4.5 Hz"),
        (4.5, 3.0, WARNING, "3 Hz; trained at 4.5 Hz"),
        (4.5, 4.5, PASSED, "4.5 Hz, as trained"),
    ],
)
def test_another_processing_rate_warns_without_blocking(
    trained: float | None,
    session: float | None,
    level: CheckLevel,
    text: str,
    info: ModelInfo,
    recording: Recording,
) -> None:
    context = PipelineContext.of(recording, processing_sample_rate_hz=session)

    checks = check_model(replace(info, processing_sample_rate_hz=trained), facts(context))

    assert check_named(checks, "Processing rate") == Check("Processing rate", level, text)
    assert first_failure(checks) is None


def test_a_view_without_the_tap_fails_processing_with_the_pipeline_reason(
    info: ModelInfo, recording: Recording
) -> None:
    context = replace(context_of(recording), montage=None)
    reason = Pipeline.build(REFERENCE, context).unavailable["filtered"]

    checks = check_model(info, facts(context))

    assert first_failure(checks) == Check("Processing", FAILED, reason)


def test_a_ts_view_without_the_age_fails_processing(info: ModelInfo, recording: Recording) -> None:
    checks = check_model(info, facts(context_of(recording), preset=TS_INSPIRED))

    processing = check_named(checks, "Processing")
    assert processing.level is FAILED
    assert "needs the participant's age" in processing.text


def test_a_tap_without_an_input_channel_fails_processing(
    info: ModelInfo, recording: Recording
) -> None:
    extra = replace(info, feature_input=FeatureInput("filtered", ("S9_D9 hbo",), ("mean",)))

    checks = check_model(extra, facts(context_of(recording)))

    assert check_named(checks, "Processing") == Check(
        "Processing", FAILED, "the filtered tap lacks S9_D9 hbo"
    )


RUN_1 = RecordingRef("study", (("sub", "01"), ("run", "01")))


@pytest.mark.parametrize(
    ("recording_ref", "length", "level", "text"),
    [
        (None, None, PASSED, "not trained on this recording"),
        (
            RecordingRef("study", (("sub", "01"), ("run", "02"))),
            300.0,
            PASSED,
            "not trained on this recording",
        ),
        (RecordingRef("other", RUN_1.entities), 300.0, PASSED, "not trained on this recording"),
        (RUN_1, 300.0, PASSED, "trained on 25.5–250.0 s; predicts after it"),
        (RUN_1, 260.0, PASSED, "trained on 25.5–250.0 s; predicts after it"),
        (RUN_1, 259.9, FAILED, "trained on all of study sub-01 run-01, 25.5–250.0 s"),
    ],
)
def test_training_data_holds_out_the_trained_span(
    recording_ref: RecordingRef | None,
    length: float | None,
    level: CheckLevel,
    text: str,
    info: ModelInfo,
    recording: Recording,
) -> None:
    trained = replace(info, training=(TrainedRecording(RUN_1, 25.5, 250.0),))
    pipeline = Pipeline.build(REFERENCE, context_of(recording))

    checks = check_model(trained, RunFacts.of(pipeline, RULE, recording_ref, length))

    assert checks[-1] == Check("Training data", level, text)


def test_the_context_baseline_is_ignored(info: ModelInfo, recording: Recording) -> None:
    context = replace(context_of(recording), baseline=BaselineWindow(0.0, 20.0))

    assert check_model(info, facts(context)) == check_model(info, facts(context_of(recording)))


def flags(bad: tuple[str, ...], check: tuple[str, ...]) -> BaselineQuality:
    pairs = ("S1_D1", "S2_D2", "S3_D3", "S4_D4", "S5_D5")
    metrics = QualityMetrics(
        pairs=pairs,
        wavelengths_nm=(760.0, 850.0),
        n_samples=80,
        cv_percent=np.ones((5, 2)),
        sci=np.ones(5),
        cardiac_percent=np.ones((5, 2)),
    )
    found = tuple(
        Flag.BAD if pair in bad else Flag.CHECK if pair in check else Flag.GOOD for pair in pairs
    )
    return BaselineQuality(BaselineWindow(0.0, 20.0), metrics, DEFAULT_THRESHOLDS, found)


def test_channel_use_lists_bad_pairs_as_imputed_and_check_pairs_as_kept(
    info: ModelInfo,
) -> None:
    # S5_D5 is flagged but the model doesn't read it.
    quality = flags(bad=("S2_D2", "S5_D5"), check=("S3_D3",))

    use = channel_use(info, quality)

    assert use == ChannelUse(
        ("S1_D1", "S2_D2", "S3_D3", "S4_D4"), ("S2_D2",), ("S3_D3",), flags_known=True
    )
    assert imputed_pairs(info.feature_input, quality) == ("S2_D2",)


def test_channel_use_without_flags(info: ModelInfo) -> None:
    use = channel_use(info, None)

    assert use == ChannelUse(("S1_D1", "S2_D2", "S3_D3", "S4_D4"))
    assert not use.flags_known
    assert imputed_pairs(info.feature_input, None) == ()
