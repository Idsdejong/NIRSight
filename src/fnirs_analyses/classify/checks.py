"""Model checks: can this model run on this session's data, and which channels it fills in.

``check_model()`` returns eight checks in a fixed order. Each passed, gave a warning or failed; a
failure blocks the model, a warning doesn't. The model classifies the session's signal, so a
setting that shapes that signal differently from training (the baseline rule, the preset, the
processing sample rate) is a warning: the user decides. Trained time is never tested: on a
recording the model was trained on, it predicts only after the trained span, and when no window
fits after it, the Training data check fails. ``check_model()`` is pure, a function of
the model and the facts of the run (``RunFacts``): the session runs it when a model is loaded and
whenever those facts change.
``channel_use()`` lists the pairs the model reads that were flagged bad (their features become NaN
and the imputer fills them from training statistics) or check (kept).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.model import ModelInfo, RecordingRef
from fnirs_analyses.core.baseline import BaselineRule
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import Preset

RATE_TOLERANCE = 0.01  # a relative difference in sample rate the model tolerates
MAX_NAMED = 5  # missing pairs named in the Channels check before "and N more"


class CheckLevel(StrEnum):
    """How a check came out; only a failure blocks the model."""

    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Check:
    """One model check: its name (``"Channels"``), how it came out and what it found."""

    name: str
    level: CheckLevel
    text: str


@dataclass(frozen=True, slots=True)
class RunFacts:
    """What the checks compare a model with.

    - ``context``: the session's raw data; its baseline is ignored.
    - ``rule``: the session's baseline rule.
    - ``preset``: the view preset, whose signal the model classifies.
    - ``taps``: the view pipeline's available taps, with their channels.
    - ``unavailable``: why each of its missing taps is missing.
    - ``recording``: the dataset recording replayed; None for a stream.
    - ``length_seconds``: the recording's length; None for a stream.
    """

    context: PipelineContext
    rule: BaselineRule
    preset: Preset
    taps: Mapping[Tap, TapInfo]
    unavailable: Mapping[Tap, str]
    recording: RecordingRef | None = None
    length_seconds: float | None = None

    @classmethod
    def of(
        cls,
        pipeline: Pipeline,
        rule: BaselineRule,
        recording: RecordingRef | None = None,
        length_seconds: float | None = None,
    ) -> RunFacts:
        """Return the facts of a session whose view pipeline is ``pipeline``, replaying
        ``recording`` of ``length_seconds`` (None for both: a stream)."""
        taps = {tap: pipeline.tap(tap) for tap in pipeline.taps}
        return cls(
            pipeline.context,
            rule,
            pipeline.preset,
            taps,
            dict(pipeline.unavailable),
            recording,
            length_seconds,
        )


@dataclass(frozen=True, slots=True)
class ChannelUse:
    """The pairs a model reads, and those flagged at baseline.

    - ``imputed``: read and flagged bad: their features are NaN, filled from training statistics.
    - ``kept``: read and flagged check: kept as they are.
    - ``flags_known``: False while the flags are pending or quality is unavailable.
    """

    pairs: tuple[str, ...]
    imputed: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()
    flags_known: bool = False


def check_model(info: ModelInfo, facts: RunFacts) -> tuple[Check, ...]:
    """Return the Channels, Wavelengths, Rate, Baseline rule, Preset, Processing rate, Processing
    and Training data checks."""
    context = facts.context
    return (
        _channels(info, context),
        _wavelengths(info, context),
        _rate(info, context),
        _baseline_rule(info, facts.rule),
        _preset(info, facts.preset),
        _processing_rate(info, context),
        _processing(info, facts),
        _training_data(info, facts),
    )


def first_failure(checks: Sequence[Check]) -> Check | None:
    """Return the first check that failed, or None when none did (warnings don't block)."""
    return next((check for check in checks if check.level is CheckLevel.FAILED), None)


def imputed_pairs(feature_input: FeatureInput, flags: BaselineQuality | None) -> tuple[str, ...]:
    """Return the pairs the input reads that were flagged bad; none while flags are unknown."""
    if flags is None:
        return ()
    bad = set(flags.pairs_with(Flag.BAD))
    return tuple(pair for pair in feature_input.pairs() if pair in bad)


def channel_use(info: ModelInfo, flags: BaselineQuality | None) -> ChannelUse:
    """Return the pairs the model reads, with those flagged bad (imputed) and check (kept)."""
    pairs = info.feature_input.pairs()
    if flags is None:
        return ChannelUse(pairs)
    check = set(flags.pairs_with(Flag.CHECK))
    return ChannelUse(
        pairs,
        imputed_pairs(info.feature_input, flags),
        tuple(pair for pair in pairs if pair in check),
        flags_known=True,
    )


def _channels(info: ModelInfo, context: PipelineContext) -> Check:
    found: dict[str, set[float]] = {}
    for channel in context.channels:
        if channel.wavelength_nm is not None:
            found.setdefault(channel.pair, set()).add(channel.wavelength_nm)
    needed = set(info.wavelengths_nm)
    pairs = info.feature_input.pairs()
    missing = [pair for pair in pairs if not needed <= found.get(pair, set())]
    text = f"{len(pairs) - len(missing)} of {len(pairs)} matched"
    if not missing:
        return Check("Channels", CheckLevel.PASSED, text)
    named = ", ".join(missing[:MAX_NAMED])
    more = f" and {len(missing) - MAX_NAMED} more" if len(missing) > MAX_NAMED else ""
    return Check("Channels", CheckLevel.FAILED, f"{text}; missing {named}{more}")


def _wavelengths(info: ModelInfo, context: PipelineContext) -> Check:
    found = {c.wavelength_nm for c in context.channels if c.wavelength_nm is not None}
    if found == set(info.wavelengths_nm):
        return Check("Wavelengths", CheckLevel.PASSED, f"{_nm(found)}, as trained")
    trained = _nm(info.wavelengths_nm)
    return Check("Wavelengths", CheckLevel.FAILED, f"{_nm(found)}; trained with {trained}")


def _rate(info: ModelInfo, context: PipelineContext) -> Check:
    if abs(context.sfreq - info.sfreq) <= RATE_TOLERANCE * info.sfreq:
        return Check("Rate", CheckLevel.PASSED, f"{context.sfreq:.2f} Hz, as trained")
    return Check(
        "Rate",
        CheckLevel.FAILED,
        f"{context.sfreq:.2f} Hz; trained at {info.sfreq:.2f} Hz "
        f"(more than {RATE_TOLERANCE * 100:g} % apart)",
    )


def _baseline_rule(info: ModelInfo, rule: BaselineRule) -> Check:
    if rule == info.baseline_rule:
        return Check("Baseline rule", CheckLevel.PASSED, f"{rule.describe()}, as trained")
    return Check(
        "Baseline rule",
        CheckLevel.WARNING,
        f"{rule.describe()}; trained with {info.baseline_rule.describe()}",
    )


def _preset(info: ModelInfo, preset: Preset) -> Check:
    """Compare the stages, not the names: a renamed copy computes the same signal."""
    if preset.stages == info.preset.stages:
        return Check("Preset", CheckLevel.PASSED, f"{preset.name}, as trained")
    return Check(
        "Preset", CheckLevel.WARNING, f"{preset.name} is shown; trained with {info.preset.name}"
    )


def _processing_rate(info: ModelInfo, context: PipelineContext) -> Check:
    rate = context.processing_sample_rate_hz
    if rate == info.processing_sample_rate_hz:
        return Check("Processing rate", CheckLevel.PASSED, f"{_rate_text(rate)}, as trained")
    trained = _rate_text(info.processing_sample_rate_hz)
    return Check("Processing rate", CheckLevel.WARNING, f"{_rate_text(rate)}; trained at {trained}")


def _rate_text(rate_hz: float | None) -> str:
    return "the source rate" if rate_hz is None else f"{rate_hz:g} Hz"


def _processing(info: ModelInfo, facts: RunFacts) -> Check:
    tap = info.feature_input.tap
    if tap not in facts.taps:
        return Check("Processing", CheckLevel.FAILED, facts.unavailable[tap])
    found = {channel.name for channel in facts.taps[tap].channels}
    missing = [name for name in info.feature_input.channels if name not in found]
    if missing:
        named = ", ".join(missing[:MAX_NAMED])
        more = f" and {len(missing) - MAX_NAMED} more" if len(missing) > MAX_NAMED else ""
        return Check("Processing", CheckLevel.FAILED, f"the {tap} tap lacks {named}{more}")
    return Check("Processing", CheckLevel.PASSED, f"{tap} tap available")


def _training_data(info: ModelInfo, facts: RunFacts) -> Check:
    """Pass when the model wasn't trained on this recording, or a window fits after the trained
    span; fail when the span leaves no window to test."""
    trained = info.trained_span(facts.recording)
    if trained is None:
        return Check("Training data", CheckLevel.PASSED, "not trained on this recording")
    held_out = info.held_out_from(facts.recording)
    if facts.length_seconds is not None and held_out > facts.length_seconds:
        return Check("Training data", CheckLevel.FAILED, f"trained on all of {trained.describe()}")
    return Check(
        "Training data", CheckLevel.PASSED, f"trained on {trained.span()}; predicts after it"
    )


def _nm(wavelengths: Sequence[float] | set[float]) -> str:
    if not wavelengths:
        return "no wavelengths"
    return ", ".join(f"{nm:g}" for nm in sorted(wavelengths)) + " nm"
