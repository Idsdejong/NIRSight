"""Training: recordings in, a bundle out.

Each run is processed in one chunk by the same ``FeatureStream`` that ``LiveModel`` uses, on the
session axis (seconds since the run's first sample), so a window's features are the numbers the
live model sees for the same file. Each run's own baseline flags make its bad pairs NaN before
fitting, as live does; the model's imputer fills them.

The steps are separate so batch can reuse them: ``prepare_run`` (runs.py), then ``run_features``
(no task needed, so computed once per run and model input), then the classes at ``e − D``
(``run_windows``), then ``fit_bundle``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.classify.bundle import Bundle, BundleInfo, TrainingFile
from fnirs_analyses.classify.checks import RATE_TOLERANCE, imputed_pairs
from fnirs_analyses.classify.feature_stream import FeatureStream
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.models import fit_model
from fnirs_analyses.classify.runs import PreparedRun, prepare_run
from fnirs_analyses.classify.scoring import score_seconds
from fnirs_analyses.classify.tasks import NO_CLASS, Classes, Task
from fnirs_analyses.classify.windows import WindowSpec, expected_classes
from fnirs_analyses.core.baseline import BaselineRule, FirstSeconds
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext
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
class RunFeatures:
    """The features of one run's windows, for any task.

    - ``ends``: ``(m,)`` s on the session axis.
    - ``features``: ``(m, n_features)``, NaN in the columns of ``imputed`` pairs.
    - ``imputed``: the pairs the model reads that the run's baseline flagged bad.
    """

    run: str
    ends: np.ndarray
    features: np.ndarray
    imputed: tuple[str, ...]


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


def run_features(
    run: PreparedRun, preset: Preset, window: WindowSpec, feature_input: FeatureInput
) -> RunFeatures:
    """Return the features of every window of the run, processed in one chunk as live does."""
    imputed = imputed_pairs(feature_input, run.flags)
    stream = FeatureStream(preset, feature_input, window, run.context())
    ends, features = stream.push(run.recording.times, run.recording.intensities)
    features = features.copy()
    features[:, feature_input.pair_mask(imputed)] = np.nan
    return RunFeatures(run.name, ends, features, imputed)


def with_classes(
    features: RunFeatures, run: PreparedRun, classes: Classes, delay_seconds: float
) -> RunWindows:
    """Return the run's windows with the class of the label at ``e − D`` per end."""
    labels = expected_classes(classes, run.recording.triggers, features.ends, delay_seconds)
    return RunWindows(features.run, features.ends, features.features, labels, features.imputed)


def run_windows(
    recording: Recording,
    protocol: Protocol,
    classes: Classes,
    settings: TrainingSettings,
    feature_input: FeatureInput,
    *,
    participant_age_years: int | None = None,
    processing_sample_rate_hz: float | None = None,
) -> RunWindows:
    """Return the run's windows, processed in one chunk on the session axis as live does.

    The age and the processing sample rate go to the pipeline (``prepare_run``).
    """
    run = prepare_run(
        recording,
        protocol,
        settings.baseline_rule,
        settings.thresholds,
        participant_age_years=participant_age_years,
        processing_sample_rate_hz=processing_sample_rate_hz,
    )
    features = run_features(run, settings.preset, settings.window, feature_input)
    return with_classes(features, run, classes, settings.window.delay_seconds)


def fit_bundle(
    windows: Sequence[RunWindows],
    classes: Classes,
    feature_input: FeatureInput,
    settings: TrainingSettings,
    *,
    sfreq: float,
    wavelengths_nm: Sequence[float],
    protocol_name: str,
    training_files: Sequence[TrainingFile] = (),
    git_commit: str | None = None,
    created: str | None = None,
) -> Bundle:
    """Return a bundle fitted on the windows whose class is one of ``classes``.

    ``sfreq`` and ``wavelengths_nm`` describe the training data; ``created`` defaults to now, in
    UTC. Raise ``ValueError`` when a class has no window.
    """
    features = np.vstack([run.features for run in windows])
    labels = np.concatenate([run.classes for run in windows])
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
        sfreq=sfreq,
        wavelengths_nm=tuple(wavelengths_nm),
        preset=settings.preset,
        baseline_rule=settings.baseline_rule,
        protocol_name=protocol_name,
        training_files=tuple(training_files),
        training_metrics=_metrics(classes, labels[used], predicted),
        seed=settings.seed,
        git_commit=git_commit,
        created=datetime.now(UTC).isoformat(timespec="seconds") if created is None else created,
    )
    return Bundle(info, model)


def train_bundle(
    recordings: Sequence[Recording],
    protocol: Protocol,
    settings: TrainingSettings,
    *,
    training_files: Sequence[TrainingFile] = (),
    git_commit: str | None = None,
    created: str | None = None,
    participant_age_years: int | None = None,
    processing_sample_rate_hz: float | None = None,
) -> Bundle:
    """Return a bundle fitted on the windows of ``recordings`` whose class is one of the task's.

    The task is resolved through ``protocol``. The runs need the same channels and wavelengths,
    and rates within 1 % of the first run's. ``created`` defaults to now, in UTC. The runs are one
    participant's: ``participant_age_years`` and ``processing_sample_rate_hz`` go to the
    pipeline and aren't stored in the bundle.
    """
    if not recordings:
        raise ValueError("train_bundle needs at least one recording")
    first = recordings[0]
    for recording in recordings[1:]:
        check_alike(first, recording)
    classes = settings.task.resolve(protocol)
    feature_input = model_input(
        first, settings.preset, settings.tap, settings.measures, settings.features
    )
    windows = [
        run_windows(
            recording,
            protocol,
            classes,
            settings,
            feature_input,
            participant_age_years=participant_age_years,
            processing_sample_rate_hz=processing_sample_rate_hz,
        )
        for recording in recordings
    ]
    return fit_bundle(
        windows,
        classes,
        feature_input,
        settings,
        sfreq=first.sfreq,
        wavelengths_nm=first.wavelengths,
        protocol_name=protocol.name,
        training_files=training_files,
        git_commit=git_commit,
        created=created,
    )


def model_input(
    recording: Recording,
    preset: Preset,
    tap: Tap,
    measures: Sequence[str],
    features: Sequence[str],
) -> FeatureInput:
    """Return the model input: the tap's channels of ``measures``, in tap order, each with
    ``features``."""
    context = PipelineContext(recording.channels, recording.sfreq, recording.montage, None)
    info = Pipeline.build(preset, context).tap(tap)
    return FeatureInput.from_tap(tap, info, measures, features)


def check_alike(first: Recording, other: Recording) -> None:
    """Raise ``ValueError`` unless ``other`` has ``first``'s channels and wavelengths and a rate
    within 1 % of it."""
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
