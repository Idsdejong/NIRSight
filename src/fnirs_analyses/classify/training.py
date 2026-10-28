"""Training: recordings in, a bundle out.

Each run is processed in one chunk by the same ``FeatureStream`` that ``LiveModel`` uses, on the
session axis (seconds since the run's first sample), so a window's features are the numbers the
live model sees for the same file. Each run's own baseline flags make its bad pairs NaN before
fitting, as live does; the model's imputer fills them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.analysis.quality_tracker import BaselineQuality, QualityTracker
from fnirs_analyses.classify.bundle import Bundle, BundleInfo, TrainingFile
from fnirs_analyses.classify.checks import RATE_TOLERANCE, imputed_pairs
from fnirs_analyses.classify.feature_stream import FeatureStream
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.models import fit_model
from fnirs_analyses.classify.scoring import score_seconds
from fnirs_analyses.classify.tasks import NO_CLASS, Classes, Task
from fnirs_analyses.classify.windows import WindowSpec, expected_classes
from fnirs_analyses.core.baseline import BaselineRule, BaselineWindow, FirstSeconds, resolve
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import REFERENCE, Preset


@dataclass(frozen=True, slots=True)
class TrainingSettings:
    """How to train a bundle: its name, the task, the model, the processing, the windows and the
    model input (a tap, the measures read from it and the features per channel)."""

    name: str
    task: Task
    model_kind: str = "lda"
    preset: Preset = REFERENCE
    baseline_rule: BaselineRule = FirstSeconds()
    window: WindowSpec = WindowSpec()
    tap: Tap = "filtered"
    measures: tuple[str, ...] = ("hbo", "hbr")
    features: tuple[str, ...] = ("mean", "slope")
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS
    seed: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "measures", tuple(self.measures))
        object.__setattr__(self, "features", tuple(self.features))


@dataclass(frozen=True, slots=True, eq=False)
class RunWindows:
    """The windows of one run.

    - ``ends``: ``(m,)`` s on the session axis.
    - ``features``: ``(m, n_features)``, NaN in the columns of ``imputed`` pairs.
    - ``classes``: ``(m,)`` class index at ``e − D``; ``NO_CLASS`` for windows not used.
    - ``imputed``: the pairs the model reads that the run's baseline flagged bad.
    """

    run: str
    ends: np.ndarray
    features: np.ndarray
    classes: np.ndarray
    imputed: tuple[str, ...]


def run_windows(
    recording: Recording,
    protocol: Protocol,
    classes: Classes,
    settings: TrainingSettings,
    feature_input: FeatureInput,
) -> RunWindows:
    """Return the run's windows, processed in one chunk on the session axis as live does."""
    origin = float(recording.times[0])
    times = recording.times - origin
    triggers = tuple(
        Trigger(trigger.time - origin, trigger.value) for trigger in recording.triggers
    )
    rule = settings.baseline_rule
    window = resolve(rule, 0.0, triggers, protocol)
    if window is None:
        raise ValueError(
            f"{recording.name}: the baseline ({rule.describe()}) can't be resolved; check the "
            f"run's triggers against protocol {protocol.name} or train with another rule"
        )
    flags = _baseline_flags(recording, times, window, settings.thresholds)
    imputed = imputed_pairs(feature_input, flags)
    context = PipelineContext(recording.channels, recording.sfreq, recording.montage, window)
    stream = FeatureStream(settings.preset, feature_input, settings.window, context)
    ends, features = stream.push(times, recording.intensities)
    features = features.copy()
    features[:, feature_input.pair_mask(imputed)] = np.nan
    labels = expected_classes(classes, triggers, ends, settings.window.delay_seconds)
    return RunWindows(recording.name, ends, features, labels, imputed)


def train_bundle(
    recordings: Sequence[Recording],
    protocol: Protocol,
    settings: TrainingSettings,
    *,
    training_files: Sequence[TrainingFile] = (),
    git_commit: str | None = None,
    created: str | None = None,
) -> Bundle:
    """Return a bundle fitted on the windows of ``recordings`` whose class is one of the task's.

    The task is resolved through ``protocol``. The runs need the same channels and wavelengths,
    and rates within 1 % of the first run's. ``created`` defaults to now, in UTC.
    """
    if not recordings:
        raise ValueError("train_bundle needs at least one recording")
    first = recordings[0]
    for recording in recordings[1:]:
        _check_alike(first, recording)
    classes = settings.task.resolve(protocol)
    feature_input = _feature_input(first, settings)
    runs = [run_windows(rec, protocol, classes, settings, feature_input) for rec in recordings]
    features = np.vstack([run.features for run in runs])
    labels = np.concatenate([run.classes for run in runs])
    used = labels != NO_CLASS
    model = fit_model(
        settings.model_kind, features[used], labels[used], len(classes), settings.seed
    )
    predicted = np.argmax(model.predict_proba(features[used]), axis=1)
    info = BundleInfo(
        name=settings.name,
        task=settings.task,
        classes=classes,
        model_kind=settings.model_kind,
        feature_input=feature_input,
        window=settings.window,
        sfreq=first.sfreq,
        wavelengths_nm=tuple(first.wavelengths),
        preset=settings.preset,
        baseline_rule=settings.baseline_rule,
        protocol_name=protocol.name,
        training_files=tuple(training_files),
        training_metrics=_metrics(classes, labels[used], predicted),
        seed=settings.seed,
        git_commit=git_commit,
        created=datetime.now(UTC).isoformat(timespec="seconds") if created is None else created,
    )
    return Bundle(info, model)


def _baseline_flags(
    recording: Recording,
    times: np.ndarray,
    window: BaselineWindow,
    thresholds: QualityThresholds,
) -> BaselineQuality | None:
    """Return the run's frozen baseline flags; None when quality is unavailable for this data."""
    try:
        tracker = QualityTracker(recording.channels, recording.sfreq, window, thresholds)
    except StageUnavailable:
        return None
    tracker.push(times, recording.intensities)
    return tracker.baseline


def _feature_input(recording: Recording, settings: TrainingSettings) -> FeatureInput:
    """Return the model input: the tap's channels of the chosen measures, in tap order."""
    context = PipelineContext(recording.channels, recording.sfreq, recording.montage, None)
    tap = Pipeline.build(settings.preset, context).tap(settings.tap)
    return FeatureInput.from_tap(settings.tap, tap, settings.measures, settings.features)


def _check_alike(first: Recording, other: Recording) -> None:
    if [c.name for c in other.channels] != [c.name for c in first.channels]:
        raise ValueError(
            f"{other.name}: its channels differ from {first.name}'s; train on runs with the "
            "same channels"
        )
    if other.wavelengths != first.wavelengths:
        raise ValueError(
            f"{other.name}: wavelengths {other.wavelengths} nm differ from {first.name}'s "
            f"{first.wavelengths} nm; train on runs with the same wavelengths"
        )
    if abs(other.sfreq - first.sfreq) > RATE_TOLERANCE * first.sfreq:
        raise ValueError(
            f"{other.name}: {other.sfreq:.2f} Hz is more than 1 % from {first.name}'s "
            f"{first.sfreq:.2f} Hz; train on runs with the same rate"
        )


def _metrics(classes: Classes, expected: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    """Return the window counts, overall and per class, and the in-sample balanced accuracy."""
    counts = np.bincount(expected, minlength=len(classes))
    seconds = score_seconds(expected, predicted, len(classes))
    return {
        "windows": float(len(expected)),
        **{f"windows {name}": float(n) for name, n in zip(classes.names, counts, strict=True)},
        "training balanced accuracy": seconds.balanced_accuracy,
    }
