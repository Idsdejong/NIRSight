"""Model checks: can this model run on this session's data, and which channels it fills in.

``check_model()`` returns six checks in a fixed order; any failure blocks the model. It is pure,
a function of the model and the facts of the run (``RunFacts``): the session runs it when a model
is loaded and whenever those facts change.
``channel_use()`` lists the pairs the model reads that were flagged bad (their features become NaN
and the imputer fills them from training statistics) or check (kept).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.model import ModelInfo
from fnirs_analyses.core.baseline import BaselineRule
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline

RATE_TOLERANCE = 0.01  # a relative difference in sample rate the model tolerates
MAX_NAMED = 5  # missing pairs named in the Channels check before "and N more"


@dataclass(frozen=True, slots=True)
class Check:
    """One model check: its name (``"Channels"``), whether it passed and what it found."""

    name: str
    ok: bool
    text: str


@dataclass(frozen=True, slots=True)
class RunFacts:
    """What the checks compare a model with.

    - ``context``: the session's raw data; its baseline is ignored.
    - ``rule``: the session's baseline rule.
    """

    context: PipelineContext
    rule: BaselineRule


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
    """Return the Channels, Wavelengths, Rate, Baseline rule, Preset and Processing checks."""
    context = facts.context
    return (
        _channels(info, context),
        _wavelengths(info, context),
        _rate(info, context),
        _baseline_rule(info, facts.rule),
        _preset(info),
        _processing(info, context),
    )


def first_failure(checks: Sequence[Check]) -> Check | None:
    """Return the first check that failed, or None when all pass."""
    return next((check for check in checks if not check.ok), None)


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
        return Check("Channels", True, text)
    named = ", ".join(missing[:MAX_NAMED])
    more = f" and {len(missing) - MAX_NAMED} more" if len(missing) > MAX_NAMED else ""
    return Check("Channels", False, f"{text}; missing {named}{more}")


def _wavelengths(info: ModelInfo, context: PipelineContext) -> Check:
    found = {c.wavelength_nm for c in context.channels if c.wavelength_nm is not None}
    if found == set(info.wavelengths_nm):
        return Check("Wavelengths", True, f"{_nm(found)}, as trained")
    return Check("Wavelengths", False, f"{_nm(found)}; trained with {_nm(info.wavelengths_nm)}")


def _rate(info: ModelInfo, context: PipelineContext) -> Check:
    if abs(context.sfreq - info.sfreq) <= RATE_TOLERANCE * info.sfreq:
        return Check("Rate", True, f"{context.sfreq:.2f} Hz, as trained")
    return Check(
        "Rate",
        False,
        f"{context.sfreq:.2f} Hz; trained at {info.sfreq:.2f} Hz "
        f"(more than {RATE_TOLERANCE * 100:g} % apart)",
    )


def _baseline_rule(info: ModelInfo, rule: BaselineRule) -> Check:
    if rule == info.baseline_rule:
        return Check("Baseline rule", True, f"{rule.describe()}, as trained")
    return Check(
        "Baseline rule", False, f"{rule.describe()}; trained with {info.baseline_rule.describe()}"
    )


def _preset(info: ModelInfo) -> Check:
    missing = info.preset.unimplemented()
    if missing:
        return Check(
            "Preset", False, f"{info.preset.name} uses placeholder methods: {', '.join(missing)}"
        )
    return Check("Preset", True, f"{info.preset.name}, as trained")


def _processing(info: ModelInfo, context: PipelineContext) -> Check:
    tap = info.feature_input.tap
    if info.preset.unimplemented():
        return Check("Processing", False, "not built: the preset uses placeholder methods")
    pipeline = Pipeline.build(info.preset, replace(context, baseline=None))
    if tap in pipeline.taps:
        return Check("Processing", True, f"{tap} tap available")
    return Check("Processing", False, pipeline.unavailable[tap])


def _nm(wavelengths: Sequence[float] | set[float]) -> str:
    if not wavelengths:
        return "no wavelengths"
    return ", ".join(f"{nm:g}" for nm in sorted(wavelengths)) + " nm"
