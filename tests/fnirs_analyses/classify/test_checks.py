"""Tests for classify/checks.py: the six bundle checks and the channels a model fills in."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, Flag, QualityMetrics
from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.classify.bundle import BundleInfo
from fnirs_analyses.classify.checks import (
    ChannelUse,
    Check,
    channel_use,
    check_bundle,
    first_failure,
    imputed_pairs,
)
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.core.baseline import BaselineWindow, FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import REFERENCE, Preset
from tests.fnirs_analyses import helpers

RULE = FirstSeconds(20.0)


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(1))


@pytest.fixture(scope="module")
def info(recording: Recording) -> BundleInfo:
    return helpers.synthetic_bundle(recording).info


def context_of(recording: Recording) -> PipelineContext:
    return PipelineContext(recording.channels, recording.sfreq, recording.montage)


def check_named(checks: tuple[Check, ...], name: str) -> Check:
    return next(check for check in checks if check.name == name)


def test_every_check_passes_for_matching_data(info: BundleInfo, recording: Recording) -> None:
    checks = check_bundle(info, context_of(recording), RULE)

    assert checks == (
        Check("Channels", True, "4 of 4 matched"),
        Check("Wavelengths", True, "760, 850 nm, as trained"),
        Check("Rate", True, "4.00 Hz, as trained"),
        Check("Baseline rule", True, "first 20 s, as trained"),
        Check("Preset", True, "Reference, as trained"),
        Check("Processing", True, "filtered tap available"),
    )
    assert first_failure(checks) is None


def test_a_missing_pair_fails_channels(info: BundleInfo) -> None:
    three_pairs = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))

    checks = check_bundle(info, context_of(three_pairs), RULE)

    assert first_failure(checks) == Check("Channels", False, "3 of 4 matched; missing S4_D4")


def test_at_most_five_missing_pairs_are_named(info: BundleInfo, recording: Recording) -> None:
    channels = tuple(f"S{i}_D{i} hbo" for i in range(1, 11))
    wide = replace(info, feature_input=FeatureInput("filtered", channels, ("mean",)))

    check = check_bundle(wide, context_of(recording), RULE)[0]

    assert check.text == ("4 of 10 matched; missing S5_D5, S6_D6, S7_D7, S8_D8, S9_D9 and 1 more")


def test_other_wavelengths_fail(info: BundleInfo, recording: Recording) -> None:
    names = [channel.name.replace("850", "830") for channel in recording.channels]
    context = replace(context_of(recording), channels=describe_channels(names))

    checks = check_bundle(info, context, RULE)

    assert check_named(checks, "Wavelengths") == Check(
        "Wavelengths", False, "760, 830 nm; trained with 760, 850 nm"
    )
    assert not check_named(checks, "Channels").ok


@pytest.mark.parametrize(("sfreq", "ok"), [(4.03, True), (3.97, True), (8.0, False)])
def test_rate_within_one_percent(
    sfreq: float, ok: bool, info: BundleInfo, recording: Recording
) -> None:
    context = replace(context_of(recording), sfreq=sfreq)

    check = check_named(check_bundle(info, context, RULE), "Rate")

    assert check.ok == ok
    if not ok:
        assert check.text == "8.00 Hz; trained at 4.00 Hz (more than 1 % apart)"


@pytest.mark.parametrize(
    ("rule", "text"),
    [
        (ProtocolBaseline(), "protocol baseline; trained with first 20 s"),
        (FirstSeconds(30.0), "first 30 s; trained with first 20 s"),
    ],
)
def test_another_baseline_rule_fails(
    rule: FirstSeconds | ProtocolBaseline, text: str, info: BundleInfo, recording: Recording
) -> None:
    checks = check_bundle(info, context_of(recording), rule)

    assert first_failure(checks) == Check("Baseline rule", False, text)


def test_a_placeholder_preset_fails_preset_and_processing(
    info: BundleInfo, recording: Recording, placeholder_preset: Preset
) -> None:
    checks = check_bundle(replace(info, preset=placeholder_preset), context_of(recording), RULE)

    preset = check_named(checks, "Preset")
    assert not preset.ok
    assert preset.text.startswith(
        "With a placeholder uses placeholder methods: Test placeholder (placeholder)"
    )
    assert check_named(checks, "Processing") == Check(
        "Processing", False, "not built: the preset uses placeholder methods"
    )


def test_no_montage_fails_processing_with_the_pipeline_reason(
    info: BundleInfo, recording: Recording
) -> None:
    context = replace(context_of(recording), montage=None)
    reason = Pipeline.build(REFERENCE, context).unavailable["filtered"]

    checks = check_bundle(info, context, RULE)

    assert first_failure(checks) == Check("Processing", False, reason)


def test_the_context_baseline_is_ignored(info: BundleInfo, recording: Recording) -> None:
    context = replace(context_of(recording), baseline=BaselineWindow(0.0, 20.0))

    assert check_bundle(info, context, RULE) == check_bundle(info, context_of(recording), RULE)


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
    info: BundleInfo,
) -> None:
    # S5_D5 is flagged but the model doesn't read it.
    quality = flags(bad=("S2_D2", "S5_D5"), check=("S3_D3",))

    use = channel_use(info, quality)

    assert use == ChannelUse(
        ("S1_D1", "S2_D2", "S3_D3", "S4_D4"), ("S2_D2",), ("S3_D3",), flags_known=True
    )
    assert imputed_pairs(info.feature_input, quality) == ("S2_D2",)


def test_channel_use_without_flags(info: BundleInfo) -> None:
    use = channel_use(info, None)

    assert use == ChannelUse(("S1_D1", "S2_D2", "S3_D3", "S4_D4"))
    assert not use.flags_known
    assert imputed_pairs(info.feature_input, None) == ()
