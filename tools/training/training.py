"""Training: dataset recordings in, a model out, saved in every dataset it was trained on.

A recording's windows come in three steps, so a caller can keep the earlier ones and vary the
later ones:

1. **Prepare** (``prepare_recording``, the program's): read with its BIDS files and held as a
   session holds it, with the same code: the session axis, the baseline from the setup's rule and
   the dataset's marker map, and the quality flags frozen with the setup's thresholds.
2. **Process** (``process_run``, the program's): the run through the setup's preset in one push.
3. **Cut and label** (``cut_windows``, then ``label_windows``): the model's tap cut by the live
   model's ``WindowCutter``, so a window's features are the numbers a session computes at the same
   end (the pipeline is causal). Pairs the run's flags call bad are NaN, as live; the estimator's
   imputer fills them.

``recording_windows`` does all three. The setup (preset, baseline rule, processing rate, windows,
model input, classes, quality thresholds) is the same for every recording; per dataset comes only
its marker map, from its ``nirsight.json``, and its thresholds when the setup has none.

The model records what it was trained on (``ModelInfo.training``), so a session never predicts
over that time.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, RidgeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline as Estimator
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from fnirs_analyses.analysis.quality import QualityThresholds
from fnirs_analyses.classify.checks import RATE_TOLERANCE, imputed_pairs
from fnirs_analyses.classify.feature_stream import WindowCutter
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.minirocket import MiniRocket
from fnirs_analyses.classify.model import (
    NO_CLASS,
    Classes,
    Model,
    ModelInfo,
    RecordingRef,
    TrainedRecording,
    save_model,
)
from fnirs_analyses.classify.riemann import TangentSpaceFeatures
from fnirs_analyses.classify.steps import BalancedClasses, SpatialPCA
from fnirs_analyses.classify.windows import WindowSpec, expected_classes, in_trial
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineRule
from fnirs_analyses.processing.pipeline import Tap
from fnirs_analyses.processing.presets import REFERENCE, Preset
from fnirs_analyses.session.dataset import dataset_of, load_config, model_path, prepare_recording
from fnirs_analyses.session.preparation import PreparedRun, process_run
from fnirs_analyses.session.view_pipeline import ViewPipeline

EstimatorFactory = Callable[[int], Any]


@dataclass(frozen=True, slots=True)
class TrainingSetup:
    """What a model is trained with, the same for every recording.

    - ``classes``: the marker names each class accepts.
    - ``preset``, ``baseline_rule`` and ``processing_sample_rate_hz`` (None: the source's rate):
      the signal; a session that shows another one warns.
    - ``window``: window length, step and label delay.
    - ``tap``, ``measures`` and ``features``: the model input, the tap's channels of ``measures``
      with ``features`` each.
    - ``thresholds``: when a pair is flagged bad, so the model reads its features as missing; None:
      the dataset's. The model doesn't hold them, so a session that predicts with it needs the
      same thresholds in its settings.
    """

    classes: Classes
    preset: Preset = REFERENCE
    baseline_rule: BaselineRule = BaselineMarkers()
    processing_sample_rate_hz: float | None = None
    window: WindowSpec = WindowSpec()
    tap: Tap = "filtered"
    measures: tuple[str, ...] = ("hbo", "hbr")
    features: tuple[str, ...] = ("mean", "slope")
    thresholds: QualityThresholds | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "measures", tuple(self.measures))
        object.__setattr__(self, "features", tuple(self.features))

    @classmethod
    def from_dataset(
        cls, dataset: str | os.PathLike[str], classes: Classes, **options: Any
    ) -> TrainingSetup:
        """Return the setup with the preset, baseline rule, processing rate and quality
        thresholds of the dataset's ``nirsight.json``; ``options`` set the other fields."""
        settings = load_config(dataset).settings
        return cls(
            classes,
            settings.view_preset,
            settings.baseline_rule,
            settings.processing_sample_rate_hz,
            **{"thresholds": settings.thresholds, **options},
        )


@dataclass(frozen=True, slots=True)
class TrainingItem:
    """A dataset recording to train on: its file, and the last window end used in s on the
    session axis (None: the whole run)."""

    path: Path
    until_seconds: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", Path(self.path))


@dataclass(frozen=True, slots=True, eq=False)
class RecordingWindows:
    """A recording's windows.

    - ``recording``: the recording in its dataset.
    - ``ends``: ``(m,)`` s on the session axis.
    - ``features``: ``(m, n_features)``, NaN in the columns of ``imputed`` pairs.
    - ``classes``: ``(m,)`` class index at ``e − D``; ``NO_CLASS`` for a window in no class.
    - ``imputed``: the pairs the input reads that the run's baseline flagged bad.
    - ``feature_input``, ``sfreq`` and ``wavelengths_nm``: what the windows were cut from.
    - ``in_trial``: ``(m,)`` bool, the ends a session predicts on: in a trial at ``e``
      (``windows.in_trial``).
    """

    recording: RecordingRef
    ends: np.ndarray
    features: np.ndarray
    classes: np.ndarray
    imputed: tuple[str, ...]
    feature_input: FeatureInput
    sfreq: float
    wavelengths_nm: tuple[float, ...]
    in_trial: np.ndarray

    def used(self, until_seconds: float | None = None) -> RecordingWindows:
        """Return the windows with a class whose end is ≤ ``until_seconds`` (None: any end)."""
        keep = self.classes != NO_CLASS
        if until_seconds is not None:
            keep &= self.ends <= until_seconds
        return self.subset(keep)

    def subset(self, keep: np.ndarray) -> RecordingWindows:
        """Return the windows where ``keep (m,)`` is true."""
        return RecordingWindows(
            self.recording,
            self.ends[keep],
            self.features[keep],
            self.classes[keep],
            self.imputed,
            self.feature_input,
            self.sfreq,
            self.wavelengths_nm,
            self.in_trial[keep],
        )

    def trained(self, window_seconds: float) -> TrainedRecording:
        """Return the span the windows cover, from the first window's start (first end − W) to
        the last end; raise ``ValueError`` without windows."""
        if len(self.ends) == 0:
            raise ValueError(f"{self.recording.describe()} has no training windows")
        start = float(self.ends[0]) - window_seconds
        return TrainedRecording(self.recording, start, float(self.ends[-1]))


@dataclass(frozen=True, slots=True, eq=False)
class CutWindows:
    """A processed signal's windows, before any labels.

    - ``ends``: ``(m,)`` s on the session axis.
    - ``features``: ``(m, n_features)``, NaN in the columns of ``imputed`` pairs.
    - ``imputed``: the pairs the input reads that the run's baseline flagged bad.
    - ``feature_input``: what the windows were cut from.
    """

    ends: np.ndarray
    features: np.ndarray
    imputed: tuple[str, ...]
    feature_input: FeatureInput


def cut_windows(prepared: PreparedRun, signal: ViewPipeline, setup: TrainingSetup) -> CutWindows:
    """Return the windows of the processed ``signal`` of ``prepared``, as a session cuts them, for
    the setup's tap, measures, features and windows."""
    tap = signal.pipeline.tap(setup.tap)
    feature_input = FeatureInput.from_tap(setup.tap, tap, setup.measures, setup.features)
    cutter = WindowCutter(feature_input, setup.window, tap.channels, prepared.baseline.end)
    history = signal.history(setup.tap)
    ends, features = cutter.push(history.times, history.values)
    imputed = imputed_pairs(feature_input, prepared.flags)
    features = features.copy()
    features[:, feature_input.pair_mask(imputed)] = np.nan
    return CutWindows(ends, features, imputed, feature_input)


def label_windows(
    prepared: PreparedRun, cut: CutWindows, classes: Classes, delay_seconds: float
) -> RecordingWindows:
    """Return ``cut`` with the class of each end at ``e − delay_seconds``, and which ends lie in a
    trial."""
    markers = prepared.translated_markers
    labels = expected_classes(classes, markers, cut.ends, delay_seconds)
    return RecordingWindows(
        prepared.ref,
        cut.ends,
        cut.features,
        labels,
        cut.imputed,
        cut.feature_input,
        prepared.recording.sfreq,
        prepared.recording.wavelengths,
        in_trial(classes, markers, cut.ends),
    )


def prepared_windows(prepared: PreparedRun, setup: TrainingSetup) -> RecordingWindows:
    """Return every window of ``prepared``, processing and cutting it for ``setup``."""
    signal = process_run(prepared, setup.preset, setup.processing_sample_rate_hz)
    cut = cut_windows(prepared, signal, setup)
    return label_windows(prepared, cut, setup.classes, setup.window.delay_seconds)


def recording_windows(path: str | os.PathLike[str], setup: TrainingSetup) -> RecordingWindows:
    """Return every window of the dataset recording at ``path``, as a session cuts them.

    Raise ``ValueError`` for a file in no dataset or with no BIDS name, or when the baseline
    can't be resolved.
    """
    return prepared_windows(prepare_recording(path, setup.baseline_rule, setup.thresholds), setup)


def training_windows(
    path: str | os.PathLike[str], setup: TrainingSetup, until_seconds: float | None = None
) -> RecordingWindows:
    """Return the windows of the recording at ``path`` to train on: those with a class whose
    end is ≤ ``until_seconds`` (None: the whole run)."""
    return recording_windows(path, setup).used(until_seconds)


def shrinkage_lda(seed: int) -> Estimator:
    """Return an unfitted LDA with Ledoit–Wolf shrinkage of its covariance; it uses no seed."""
    # Shrinkage keeps the covariance usable with more features than independent windows.
    return _with_imputer(LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"))


def svm(seed: int) -> Estimator:
    """Return an unfitted linear SVM with Platt-scaled probabilities."""
    # SVC(probability=True) is deprecated in sklearn 1.9; this is its replacement: Platt scaling
    # fitted over 5 stratified folds, then one SVC on all the data.
    model = SVC(kernel="linear", C=1.0, random_state=seed)
    return _with_imputer(CalibratedClassifierCV(model, method="sigmoid", cv=5, ensemble=False))


def logistic_regression(seed: int) -> Estimator:
    """Return an unfitted logistic regression."""
    return _with_imputer(LogisticRegression(C=1.0, max_iter=1000, random_state=seed))


def balanced_logistic_regression(seed: int) -> Estimator:
    """Return an unfitted logistic regression whose classes weigh the same in total
    (``class_weight="balanced"``), for runs with far fewer windows of one class."""
    return _with_imputer(
        LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000, random_state=seed)
    )


def xgboost(seed: int) -> Estimator:
    """Return unfitted gradient-boosted trees (XGBoost)."""
    # Imported here so that loading the module doesn't load xgboost. One thread keeps it
    # deterministic and stops it starting a thread pool next to the session.
    from xgboost import XGBClassifier

    return _with_imputer(
        XGBClassifier(
            n_estimators=200,
            max_depth=3,
            learning_rate=0.1,
            tree_method="hist",
            n_jobs=1,
            random_state=seed,
        )
    )


def rbf_svm(seed: int) -> Estimator:
    """Return an unfitted SVM with an RBF kernel (γ ``"scale"``) and Platt-scaled
    probabilities, as ``svm``."""
    model = SVC(kernel="rbf", C=1.0, gamma="scale", random_state=seed)
    return _with_imputer(CalibratedClassifierCV(model, method="sigmoid", cv=5, ensemble=False))


def balanced_shrinkage_lda(seed: int) -> Estimator:
    """Return ``shrinkage_lda`` with equal class priors (``BalancedClasses``); it uses no seed."""
    return _with_imputer(
        BalancedClasses(LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"))
    )


def balanced_svm(seed: int) -> Estimator:
    """Return ``svm`` with ``class_weight="balanced"``."""
    model = SVC(kernel="linear", C=1.0, class_weight="balanced", random_state=seed)
    return _with_imputer(CalibratedClassifierCV(model, method="sigmoid", cv=5, ensemble=False))


def balanced_xgboost(seed: int) -> Estimator:
    """Return ``xgboost`` fitted with balanced sample weights (``BalancedClasses``)."""
    from xgboost import XGBClassifier

    return _with_imputer(
        BalancedClasses(
            XGBClassifier(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.1,
                tree_method="hist",
                n_jobs=1,
                random_state=seed,
            )
        )
    )


def balanced_rbf_svm(seed: int) -> Estimator:
    """Return ``rbf_svm`` with ``class_weight="balanced"``."""
    model = SVC(kernel="rbf", C=1.0, gamma="scale", class_weight="balanced", random_state=seed)
    return _with_imputer(CalibratedClassifierCV(model, method="sigmoid", cv=5, ensemble=False))


def knn(seed: int) -> Estimator:
    """Return an unfitted k-nearest-neighbours classifier, k = 5 on the standardised features;
    it uses no seed. Its probabilities are the shares of the neighbours' classes."""
    return _with_imputer(KNeighborsClassifier(n_neighbors=5))


def riemann_lr(seed: int) -> Estimator:
    """Return an unfitted logistic regression on the tangent space of each window's block
    covariances (``TangentSpaceFeatures``, Ledoit–Wolf shrinkage; the ``riemann`` extra).

    Its input's layout must be set before it is fitted:
    ``tangentspacefeatures__features_per_channel`` and ``tangentspacefeatures__blocks``.
    """
    return make_pipeline(
        SimpleImputer(keep_empty_features=True),
        TangentSpaceFeatures(),
        LogisticRegression(C=1.0, max_iter=1000, random_state=seed),
    )


def minirocket(seed: int) -> Estimator:
    """Return unfitted MiniRocket features (``MiniRocket``), standardised, with a ridge
    classifier (α 1) and Platt-scaled probabilities, as ``svm``.

    Its input's layout must be set before it is fitted: ``minirocket__features_per_channel``, at
    least 9.
    """
    ridge = RidgeClassifier(alpha=1.0)
    return make_pipeline(
        SimpleImputer(keep_empty_features=True),
        MiniRocket(random_state=seed),
        StandardScaler(),
        CalibratedClassifierCV(ridge, method="sigmoid", cv=5, ensemble=False),
    )


def describe_factory(factory: EstimatorFactory) -> str:
    """Return a factory's name for a record: its ``describe()``, else its ``__name__``."""
    describe = getattr(factory, "describe", None)
    if callable(describe):
        return str(describe())
    return getattr(factory, "__name__", repr(factory))


@dataclass(frozen=True, slots=True)
class SelectBest:
    """A factory for the estimator of ``factory`` reading only the ``count`` features with the
    highest ANOVA F, chosen when it is fitted, so from the training windows alone.

    A value, not a closure: two with the same factory and count are equal, so a sweep sees them
    as one configuration, and ``describe`` names both for a record. The estimator of ``factory``
    is the pipeline's last step, ``"pipeline"``, so its parameters are ``pipeline__<name>``.
    """

    factory: EstimatorFactory
    count: int

    def __post_init__(self) -> None:
        if isinstance(self.count, bool) or not isinstance(self.count, int) or self.count < 1:
            raise ValueError(f"select_best keeps a whole number ≥ 1 of features; got {self.count}")

    def __call__(self, seed: int) -> Estimator:
        # SelectKBest refuses NaN, so a bad pair's features are filled first; a pair bad in every
        # training window is constant then, has no F, and is not chosen.
        return make_pipeline(
            SimpleImputer(keep_empty_features=True),
            SelectKBest(f_classif, k=self.count),
            self.factory(seed),
        )

    def describe(self) -> str:
        """Return ``"select_best(shrinkage_lda, 20)"``."""
        return f"select_best({describe_factory(self.factory)}, {self.count})"


def select_best(factory: EstimatorFactory, count: int) -> SelectBest:
    """Return a factory for the estimator of ``factory`` reading only the ``count`` features with
    the highest ANOVA F (``SelectBest``)."""
    return SelectBest(factory, count)


@dataclass(frozen=True, slots=True)
class WithSpatialPCA:
    """A factory for the estimator of ``factory`` after ``SpatialPCA``: the first ``components``
    principal components across channels removed from each feature, fitted on the training
    windows of class ``fit_class`` (None: every window).

    ``features_per_channel`` is the input's. A value, as ``SelectBest``; the estimator of
    ``factory`` is the pipeline's last step, so its parameters are ``pipeline__<name>``. Put it
    outside a ``SelectBest``, which keeps a subset of the columns and loses the layout.
    """

    factory: EstimatorFactory
    components: int
    features_per_channel: int
    fit_class: int | None = None

    def __call__(self, seed: int) -> Estimator:
        return make_pipeline(
            SimpleImputer(keep_empty_features=True),
            SpatialPCA(self.components, self.features_per_channel, self.fit_class),
            self.factory(seed),
        )

    def describe(self) -> str:
        """Return ``"spatial_pca(shrinkage_lda, 1)"``."""
        return f"spatial_pca({describe_factory(self.factory)}, {self.components})"


def spatial_pca(
    factory: EstimatorFactory,
    components: int,
    features_per_channel: int,
    fit_class: int | None = None,
) -> WithSpatialPCA:
    """Return a factory for the estimator of ``factory`` after removing the first
    ``components`` spatial principal components (``WithSpatialPCA``)."""
    return WithSpatialPCA(factory, components, features_per_channel, fit_class)


def train(
    items: Sequence[TrainingItem],
    setup: TrainingSetup,
    name: str,
    algorithm: str,
    factory: EstimatorFactory,
    seed: int = 0,
) -> Model:
    """Return a model ``name`` fitted on the training windows of ``items`` (``fit``)."""
    windows = [training_windows(item.path, setup, item.until_seconds) for item in items]
    return fit(windows, setup, name, algorithm, factory, seed)


def fit(
    windows: Sequence[RecordingWindows],
    setup: TrainingSetup,
    name: str,
    algorithm: str,
    factory: EstimatorFactory,
    seed: int = 0,
) -> Model:
    """Return a model ``name`` fitted on ``windows``, each recording's training windows.

    ``factory(seed)`` gives the unfitted estimator; ``algorithm`` names it for people. The
    recordings need the same model input and wavelengths and rates within 1 % of the first's;
    every class needs a window. The model records each recording's span as its training data.
    """
    if not windows:
        raise ValueError("Training needs at least one recording")
    first = windows[0]
    for other in windows[1:]:
        _check_alike(first, other)
    features = np.vstack([run.features for run in windows])
    classes = np.concatenate([run.classes for run in windows])
    counts = class_counts(windows, setup.classes)
    empty = [class_name for class_name, count in counts.items() if count == 0]
    if empty:
        raise ValueError(f"Classes {', '.join(empty)} have no training windows")
    estimator = factory(seed)
    estimator.fit(features, classes)
    info = ModelInfo(
        name=name,
        classes=setup.classes,
        algorithm=algorithm,
        feature_input=first.feature_input,
        window=setup.window,
        sfreq=first.sfreq,
        wavelengths_nm=first.wavelengths_nm,
        preset=setup.preset,
        baseline_rule=setup.baseline_rule,
        processing_sample_rate_hz=setup.processing_sample_rate_hz,
        training=tuple(run.trained(setup.window.window_seconds) for run in windows),
    )
    return Model(info, estimator)


def class_counts(windows: Sequence[RecordingWindows], classes: Classes) -> dict[str, int]:
    """Return the number of windows per class name, in class order."""
    labels = np.concatenate([run.classes for run in windows]) if windows else np.empty(0, int)
    counts = np.bincount(labels[labels != NO_CLASS], minlength=len(classes))
    return {name: int(count) for name, count in zip(classes.names, counts, strict=True)}


def summary(model: Model, windows: Sequence[RecordingWindows], paths: Sequence[Path] = ()) -> str:
    """Return the windows per class, the trained spans and the saved files as text lines."""
    counts = class_counts(windows, model.info.classes)
    return "\n".join(
        [
            *(f"{name}: {count} windows" for name, count in counts.items()),
            *(f"trained on {trained.describe()}" for trained in model.info.training),
            *(f"saved to {path}" for path in paths),
        ]
    )


def save_in_datasets(model: Model, items: Sequence[TrainingItem]) -> list[Path]:
    """Save ``model`` as ``<name>.json`` in the models folder of every dataset of ``items``;
    return the files.

    Raise ``FileExistsError`` before writing any when the name is taken in one of them.
    """
    datasets = list(dict.fromkeys(dataset_of(item.path) for item in items))
    if None in datasets:
        raise ValueError("Every training recording must be in a dataset")
    paths = [model_path(dataset, model.info.name) for dataset in datasets if dataset is not None]
    for path in paths:
        for taken in (path, path.with_suffix(".joblib")):
            if taken.exists():
                raise FileExistsError(f"{taken} exists; choose another model name")
    for path in paths:
        save_model(path, model)
    return paths


def _with_imputer(model: object) -> Estimator:
    # A NaN feature (a bad pair, a short window) is filled with its training mean.
    return make_pipeline(SimpleImputer(keep_empty_features=True), StandardScaler(), model)


def _check_alike(first: RecordingWindows, other: RecordingWindows) -> None:
    """Raise ``ValueError`` unless ``other`` was cut like ``first``."""
    name, against = other.recording.describe(), first.recording.describe()
    if other.feature_input != first.feature_input:
        raise ValueError(f"{name}: its model input differs from {against}'s")
    if other.wavelengths_nm != first.wavelengths_nm:
        raise ValueError(f"{name}: its wavelengths differ from {against}'s")
    if abs(other.sfreq - first.sfreq) > RATE_TOLERANCE * first.sfreq:
        raise ValueError(
            f"{name}: {other.sfreq:.2f} Hz is more than 1 % from {against}'s {first.sfreq:.2f} Hz"
        )
