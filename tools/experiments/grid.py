"""Grids: a sweep's configurations from named axes, one factor at a time and a seeded sample.

A **point** gives every axis of ``AXES`` a value, plus the model's ``setting``: the signal
(``filter``, ``low_pass_hz``, ``high_pass``, ``order``, ``method``, ``common_average``, ``cbsi``),
the quality thresholds (``quality``), the windows (``window_seconds``, ``delay_seconds``) and the
input (``measures``, ``features``, ``kept``, ``spatial_pca``). ``Grid.configuration`` turns a model
and a point into a sweep ``Configuration``. Values are plain (text, numbers, None), so a point goes
into ``settings.json`` as it is, and a configuration's id is a short hash of its values: the same
point always gets the same id.

- **One factor at a time**: around the base point, every other value of every axis, for every
  model. RQ4's figure of accuracy against delay reads them.
- **A seeded random sample** of each model's valid joint space then fills every model up to the
  same count, so every model has the same budget (``sweep.check_budget``).
- **Normalised points**: a value that has no effect is set to None (the order of a detrend-only
  signal), and ``kept`` at or above the input's number of features becomes ``"all"``, so two
  points that make the same configuration are one point. A point no stage can build is left out:
  the standard Butterworth is a band-pass, so it needs a high-pass edge.
- **What a model reads**: a ``ModelSpec`` says which feature sets it accepts; a model that reads
  none of the base point's starts from the first one it accepts. A model that reads the input's
  layout (each channel's features as a series: the tangent space, MiniRocket) is given it, and
  keeps every feature.
- **Optional axes**: a grid may add ``resolution`` (each feature over the whole window, or per
  1 s part of it: ``segment_names``) and ``training_windows`` (``sweep.TRAINING_WINDOWS``) to
  ``AXES`` (``Grid.axis_names``). A grid without them makes the points and ids it always made.
- **Two blocks** (``Grid.blocks``): a factorial of some axes around the base point, then one factor
  at a time and a seeded random sample, every model filled up to the same count.
- **Wrapped estimators**: ``kept`` wraps the model's factory in ``select_best`` and
  ``spatial_pca`` wraps the result in ``spatial_pca`` (fitted on the ``rest`` class); each wrapper
  puts ``pipeline__`` before the model's parameter names.

``SPACE`` and ``BASE`` are the sweep plan's axes (``reports/sweep-plan.md``), and ``MODELS`` its
models with their settings.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from fnirs_analyses.analysis.quality import QualityThresholds
from fnirs_analyses.classify.features import SEGMENTED, segment_names
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.exponential_moving_average import ExponentialMovingAverageParams
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.frequency_response import preset_delays
from fnirs_analyses.processing.moving_average import MovingAverageParams
from fnirs_analyses.processing.presets import Preset, StageSettings
from tools.experiments.results import factory_name
from tools.experiments.sweep import ALL_WINDOWS, TRAINING_WINDOWS, Configuration
from tools.training.training import (
    EstimatorFactory,
    TrainingSetup,
    knn,
    logistic_regression,
    minirocket,
    rbf_svm,
    riemann_lr,
    select_best,
    shrinkage_lda,
    spatial_pca,
    svm,
    xgboost,
)

Value = str | int | float | None

BUTTERWORTH = "butterworth"
MOVING_AVERAGE = "moving_average"
EXPONENTIAL_MOVING_AVERAGE = "exponential_moving_average"
DETREND = "detrend"  # as a filter family: a linear detrend alone; as a high-pass: the detrend
NO_HIGH_PASS = "off"
OFF, ON = "off", "on"  # a stage of its own, left out or added after the filter
ALL_FEATURES = "all"
STANDARD = "standard"
TS_IMPLEMENTATION = "ts_implementation"
DATASET_THRESHOLDS = "dataset"  # the dataset's own quality thresholds
SEGMENTS = "segments-"  # a feature set of the k-segment means: "segments-10"
SIGNAL_AXES = ("filter", "low_pass_hz", "high_pass", "order", "method", "common_average", "cbsi")
AXES = (
    *SIGNAL_AXES,
    "quality",
    "window_seconds",
    "delay_seconds",
    "measures",
    "features",
    "kept",
    "spatial_pca",
)
RESOLUTION = "resolution"  # an optional axis: each feature over the whole window or per second
WHOLE_WINDOW, PER_SECOND = "window", "second"
TRAINING = "training_windows"  # an optional axis: which windows a model trains on
OPTIONAL_AXES = (RESOLUTION, TRAINING)
SETTING = "setting"  # the point's key for the model's setting
# What a model that reads the layout is given: each channel's features, and the measures.
FEATURES_PER_CHANNEL = "features_per_channel"
BLOCKS = "blocks"
STEP_SECONDS = 1.0
ID_LENGTH = 10  # hex digits of a configuration's id
MAX_DRAWS = 100_000  # per model, before a random sample gives up
NEVER_PERCENT = 1e9  # a CV no pair reaches: thresholds that flag no pair for its CV


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """A model of a grid.

    - ``name``: the sweep's model name (``"lda"``).
    - ``factory``: its estimator, with the program's imputer and scaler (``training.py``).
    - ``settings``: its hyperparameter settings by label, each the ``set_params`` values for its
      own pipeline's step names; the first is its default.
    - ``accepts``: the feature sets (``"mean+slope"``) it can read; None: every one.
    - ``layout``: for a model that reads each channel's features as a series, the ``set_params``
      names that take the input's layout, each ``FEATURES_PER_CHANNEL`` or ``BLOCKS`` (the
      measures). Such a model keeps every feature.
    """

    name: str
    factory: EstimatorFactory
    settings: Mapping[str, Mapping[str, object]]
    accepts: frozenset[str] | None = None
    layout: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.settings:
            raise ValueError(f"Model {self.name} needs one or more settings; the first is its own")
        for name, what in self.layout.items():
            if what not in (FEATURES_PER_CHANNEL, BLOCKS):
                raise ValueError(
                    f"Model {self.name}: {name} takes {what!r}; use {FEATURES_PER_CHANNEL} or "
                    f"{BLOCKS}"
                )

    @property
    def default_setting(self) -> str:
        """Return the label of its default setting, the first."""
        return next(iter(self.settings))

    def reads(self, features: str) -> bool:
        """Return whether it can read the feature set ``features``."""
        return self.accepts is None or features in self.accepts


@dataclass(frozen=True, slots=True, eq=False)
class Grid:
    """A label scheme's search space on one dataset.

    - ``scheme``: the label scheme's name.
    - ``setup``: the dataset's (``TrainingSetup.from_dataset``) for the scheme. Its classes,
      baseline rule, processing rate, tap and thresholds are kept; its preset gives the standard
      optical density and Beer–Lambert stages.
    - ``axes``: each axis of ``AXES`` and its values.
    - ``base``: the point one factor at a time varies from, without a setting: each model's is
      its default.
    - ``models``: the models, in order.
    - ``n_pairs``: the dataset's source–detector pairs, which set an input's number of features.
    - ``rest``: the class whose windows spatial PCA is fitted on, by name; None: every window.
    - ``axis_names``: ``AXES``, and any of ``OPTIONAL_AXES``.
    """

    scheme: str
    setup: TrainingSetup
    axes: Mapping[str, tuple[Value, ...]]
    base: Mapping[str, Value]
    models: tuple[ModelSpec, ...]
    n_pairs: int
    rest: str | None = None
    axis_names: tuple[str, ...] = AXES

    def __post_init__(self) -> None:
        extra = set(self.axis_names) - set(AXES)
        if not set(AXES) <= set(self.axis_names) or not extra <= set(OPTIONAL_AXES):
            raise ValueError(
                f"A grid's axes are {', '.join(AXES)} and any of {', '.join(OPTIONAL_AXES)}; got "
                f"{list(self.axis_names)}"
            )
        for what, found in (("axes", self.axes), ("base", self.base)):
            if set(found) != set(self.axis_names):
                raise ValueError(
                    f"A grid's {what} need exactly {', '.join(self.axis_names)}; got "
                    f"{sorted(found)}"
                )
        for value in self.axes.get(RESOLUTION, ()):
            if value not in (WHOLE_WINDOW, PER_SECOND):
                raise ValueError(
                    f"Unknown resolution {value!r}; use {WHOLE_WINDOW} or {PER_SECOND}"
                )
        for value in self.axes.get(TRAINING, ()):
            if value not in TRAINING_WINDOWS:
                raise ValueError(
                    f"Unknown training windows {value!r}; use one of {', '.join(TRAINING_WINDOWS)}"
                )
        for axis in self.axis_names:
            if self.base[axis] not in self.axes[axis]:
                raise ValueError(f"The base's {axis} {self.base[axis]!r} isn't one of its values")
        for label in self.axes["quality"]:
            if label != DATASET_THRESHOLDS and label not in QUALITY:
                raise ValueError(f"Unknown quality {label!r}; use one of {', '.join(QUALITY)}")
        if self.rest is not None and self.rest not in self.setup.classes.names:
            raise ValueError(
                f"Spatial PCA fits on the {self.rest} class, which {self.scheme} doesn't have"
            )
        names = [model.name for model in self.models]
        if not names or len(set(names)) != len(names):
            raise ValueError(f"A grid needs one or more models, each named once; got {names}")
        if self.n_pairs < 1:
            raise ValueError(f"A grid needs the dataset's number of pairs; got {self.n_pairs}")
        for model in self.models:
            if self.normalise(model, self.base_of(model)) is None:
                raise ValueError(f"The base point can't make a configuration of {model.name}")

    def n_features(self, point: Mapping[str, Value]) -> int:
        """Return the number of features the point's input has."""
        return self.n_pairs * len(_parts(point["measures"])) * len(input_features(point))

    def base_of(self, model: ModelSpec) -> dict[str, Value]:
        """Return the model's base point: the grid's, with its default setting and, when it
        can't read the base's features, the first feature set it can."""
        point = {**self.base, SETTING: model.default_setting}
        if not model.reads(str(point["features"])):
            readable = [value for value in self.axes["features"] if model.reads(str(value))]
            if readable:
                point["features"] = readable[0]
        return point

    def normalise(self, model: ModelSpec, point: Mapping[str, Value]) -> dict[str, Value] | None:
        """Return the point with every value that has no effect set to None or ``"all"``, or None
        when the model can't be built from it."""
        found = dict(point)
        if found.get(RESOLUTION) == PER_SECOND and len(_seconds(found)) == 1:
            found[RESOLUTION] = WHOLE_WINDOW  # a window of 1 s is its own only part
        if found["filter"] == DETREND:
            found.update(low_pass_hz=None, high_pass=None, order=None)
        elif found["filter"] == BUTTERWORTH and not _is_number(found["high_pass"]):
            return None
        if not model.reads(str(found["features"])) or found[SETTING] not in model.settings:
            return None
        if found["kept"] != ALL_FEATURES and int(found["kept"]) >= self.n_features(found):
            found["kept"] = ALL_FEATURES
        if model.layout and found["kept"] != ALL_FEATURES:
            return None  # selecting columns would lose the layout the model reads
        return found

    def one_at_a_time(self, model: ModelSpec) -> list[dict[str, Value]]:
        """Return the model's base point, then each other value of each axis in turn, then each
        other setting; a point that repeats one before it, or can't be built, is left out."""
        base = self.base_of(model)
        candidates = [base]
        for axis in self.axis_names:
            candidates += [
                {**base, axis: value} for value in self.axes[axis] if value != base[axis]
            ]
        candidates += [
            {**base, SETTING: label} for label in model.settings if label != base[SETTING]
        ]
        return _distinct(self.normalise(model, point) for point in candidates)

    def sample(
        self,
        model: ModelSpec,
        count: int,
        seed: int,
        exclude: Sequence[Mapping[str, Value]] = (),
    ) -> list[dict[str, Value]]:
        """Return ``count`` distinct points of the model's valid joint space, none in ``exclude``:
        each axis and the setting drawn uniformly, from a generator seeded by ``seed`` and the
        model's name, so adding a model doesn't change another's draws.

        Raise ``ValueError`` when ``MAX_DRAWS`` draws don't find enough.
        """
        rng = np.random.default_rng([seed, zlib.crc32(model.name.encode())])
        seen = {_key(point) for point in exclude}
        found: list[dict[str, Value]] = []
        settings = list(model.settings)
        for _ in range(MAX_DRAWS):
            if len(found) >= count:
                return found
            point = {
                axis: self.axes[axis][rng.integers(len(self.axes[axis]))]
                for axis in self.axis_names
            }
            point[SETTING] = settings[rng.integers(len(settings))]
            normalised = self.normalise(model, point)
            if normalised is not None and _key(normalised) not in seen:
                seen.add(_key(normalised))
                found.append(normalised)
        if len(found) >= count:
            return found
        raise ValueError(
            f"{model.name}: {MAX_DRAWS} draws found {len(found)} new points of {count}; ask for "
            "fewer or add values"
        )

    def points(
        self, *, one_at_a_time: bool = True, random_per_model: int = 0, seed: int = 0
    ) -> list[tuple[ModelSpec, dict[str, Value]]]:
        """Return each model's points, model by model: its one-factor-at-a-time points (or only
        its base point), then a random sample up to the same count for every model, which is the
        most any model has before sampling plus ``random_per_model``."""
        fixed = {
            model.name: self.one_at_a_time(model) if one_at_a_time else [self.base_of(model)]
            for model in self.models
        }
        total = max(len(points) for points in fixed.values()) + random_per_model
        found = []
        for model in self.models:
            own = fixed[model.name]
            drawn = self.sample(model, total - len(own), seed, own)
            found += [(model, point) for point in (*own, *drawn)]
        return found

    def factorial(
        self, model: ModelSpec, axes: Mapping[str, Sequence[Value]]
    ) -> list[dict[str, Value]]:
        """Return the model's base point under every combination of ``axes`` (each a grid axis
        and its values), in product order; a point that repeats one before it, or can't be built,
        is left out."""
        base = self.base_of(model)
        names = list(axes)
        for name in names:
            if name not in self.axis_names:
                raise ValueError(f"The factorial's axis {name!r} isn't one of this grid's")
        return _distinct(
            self.normalise(model, {**base, **dict(zip(names, values, strict=True))})
            for values in itertools.product(*(axes[name] for name in names))
        )

    def blocks(
        self, factorial: Mapping[str, Sequence[Value]], random_per_model: int, seed: int = 0
    ) -> list[tuple[ModelSpec, dict[str, Value]]]:
        """Return each model's points, model by model, in two blocks: the ``factorial`` around its
        base point, then the screen, its one-factor-at-a-time points not in the factorial and a
        seeded random sample, so every model has the same count: the most any model has before
        sampling plus ``random_per_model``."""
        fixed = {
            model.name: _distinct([*self.factorial(model, factorial), *self.one_at_a_time(model)])
            for model in self.models
        }
        total = max(len(points) for points in fixed.values()) + random_per_model
        found = []
        for model in self.models:
            own = fixed[model.name]
            drawn = self.sample(model, total - len(own), seed, own)
            found += [(model, point) for point in (*own, *drawn)]
        return found

    def configurations(
        self, *, one_at_a_time: bool = True, random_per_model: int = 0, seed: int = 0
    ) -> list[Configuration]:
        """Return the configurations of ``points``, in their order."""
        return [
            self.configuration(model, point)
            for model, point in self.points(
                one_at_a_time=one_at_a_time, random_per_model=random_per_model, seed=seed
            )
        ]

    def configuration(self, model: ModelSpec, point: Mapping[str, Value]) -> Configuration:
        """Return the configuration of ``model`` at the normalised ``point``."""
        measures, features = _parts(point["measures"]), input_features(point)
        factory, wrappers = model.factory, 0
        if point["kept"] != ALL_FEATURES:
            factory, wrappers = select_best(factory, int(point["kept"])), wrappers + 1
        if point["spatial_pca"]:
            fit_class = None if self.rest is None else self.setup.classes.names.index(self.rest)
            components = int(point["spatial_pca"])
            factory = spatial_pca(factory, components, len(features), fit_class)
            wrappers += 1
        prefix = "pipeline__" * wrappers  # each wrapper's last step is the estimator it wraps
        layout = {FEATURES_PER_CHANNEL: len(features), BLOCKS: len(measures)}
        parameters = {
            **model.settings[str(point[SETTING])],
            **{name: layout[what] for name, what in model.layout.items()},
        }
        setup = TrainingSetup(
            self.setup.classes,
            self.preset(point),
            self.setup.baseline_rule,
            self.setup.processing_sample_rate_hz,
            WindowSpec(float(point["window_seconds"]), STEP_SECONDS, float(point["delay_seconds"])),
            self.setup.tap,
            measures,
            features,
            self.thresholds(point),
        )
        return Configuration(
            point_id(point),
            self.scheme,
            model.name,
            setup,
            factory,
            {f"{prefix}{name}": value for name, value in parameters.items()},
            values=dict(point),
            training_windows=str(point.get(TRAINING, ALL_WINDOWS)),
        )

    def thresholds(self, point: Mapping[str, Value]) -> QualityThresholds | None:
        """Return the point's quality thresholds; the setup's for ``"dataset"``."""
        if point["quality"] == DATASET_THRESHOLDS:
            return self.setup.thresholds
        return QUALITY[str(point["quality"])]

    def preset(self, point: Mapping[str, Value]) -> Preset:
        """Return the point's preset; the dataset's own when its stages are the same."""
        if point["method"] == STANDARD:
            conversions = tuple(
                stage
                for stage in self.setup.preset.stages
                if stage.kind in ("optical_density", "beer_lambert")
            )
        else:
            conversions = (
                StageSettings("optical_density", TS_IMPLEMENTATION),
                StageSettings("beer_lambert", TS_IMPLEMENTATION),
            )
        stages = (*conversions, *_filter_stages(point), *_referencing_stages(point))
        if stages == self.setup.preset.stages:
            return self.setup.preset
        signal = ", ".join(
            f"{axis} {point[axis]}" for axis in SIGNAL_AXES if point[axis] is not None
        )
        return Preset(f"Sweep: {signal}", stages)

    def record(self) -> dict[str, object]:
        """Return the grid for ``settings.json``: its axes, base, models, number of pairs and the
        rest class."""
        return {
            "scheme": self.scheme,
            "axes": {axis: list(self.axes[axis]) for axis in self.axis_names},
            "base": {axis: self.base[axis] for axis in self.axis_names},
            "models": {
                model.name: {
                    "factory": factory_name(model.factory),
                    "settings": {label: dict(values) for label, values in model.settings.items()},
                    "accepts": None if model.accepts is None else sorted(model.accepts),
                    "layout": dict(model.layout),
                }
                for model in self.models
            },
            "n_pairs": self.n_pairs,
            "rest": self.rest,
            "quality": {label: QUALITY[label].to_dict() for label in QUALITY},
        }


def feature_names(value: Value) -> tuple[str, ...]:
    """Return the features of a feature set: ``"mean+slope"`` gives mean and slope,
    ``"segments-5"`` the five segment means."""
    text = str(value)
    if text.startswith(SEGMENTS):
        return segment_names(int(text.removeprefix(SEGMENTS)))
    return _parts(text)


def input_features(point: Mapping[str, Value]) -> tuple[str, ...]:
    """Return the features each channel of the point's input has: its feature set's, or at the
    per-second resolution each of ``SEGMENTED`` once per 1 s part of the window, in time order
    (``segment_names``), the others once over the whole window."""
    features = feature_names(point["features"])
    if point.get(RESOLUTION, WHOLE_WINDOW) == WHOLE_WINDOW:
        return features
    parts = len(_seconds(point))
    return tuple(
        name
        for feature in features
        for name in (segment_names(parts, feature) if feature in SEGMENTED else (feature,))
    )


def _seconds(point: Mapping[str, Value]) -> range:
    """Return the 1 s parts of the point's window: a whole number of seconds."""
    window = float(point["window_seconds"])
    if window != round(window) or window < 1:
        raise ValueError(f"Per second needs a window of whole seconds; got {window:g} s")
    return range(int(window))


def point_id(point: Mapping[str, Value]) -> str:
    """Return a point's id: the first ``ID_LENGTH`` hex digits of a hash of its values."""
    return hashlib.sha256(_key(point).encode()).hexdigest()[:ID_LENGTH]


def group_delay_seconds(preset: Preset, context: PipelineContext) -> float | None:
    """Return the preset's filter delay at ``DELAY_REFERENCE_HZ`` (0.1 Hz) in s, for the input
    ``context`` describes; None when a stage's delay isn't known (a linear detrend)."""
    delay = preset_delays(preset, context).chain.at_reference_seconds
    return None if math.isnan(delay) else float(delay)


def _filter_stages(point: Mapping[str, Value]) -> tuple[StageSettings, ...]:
    family, high_pass = point["filter"], point["high_pass"]
    if family == DETREND:
        return (StageSettings("linear_detrend"),)
    low_pass_hz, order = float(point["low_pass_hz"]), int(point["order"])
    if family == BUTTERWORTH:
        params = BandPassParams(low_hz=float(high_pass), high_hz=low_pass_hz, order=order)
        return (StageSettings("butterworth", STANDARD, params),)
    params_type = (
        MovingAverageParams if family == MOVING_AVERAGE else ExponentialMovingAverageParams
    )
    parts = {
        "low_pass": True,
        "low_pass_order": order,
        "low_pass_hz": low_pass_hz,
        "high_pass": _is_number(high_pass),
        "high_pass_order": order,
    }
    if _is_number(high_pass):
        parts["high_pass_hz"] = float(high_pass)
    stage = StageSettings(family, STANDARD, params_type(**parts))
    return (stage, StageSettings("linear_detrend")) if high_pass == DETREND else (stage,)


def _referencing_stages(point: Mapping[str, Value]) -> tuple[StageSettings, ...]:
    """Return the stages after the filter: the common average, then CBSI, each when on."""
    return tuple(StageSettings(kind) for kind in ("common_average", "cbsi") if point[kind] == ON)


def _parts(value: Value) -> tuple[str, ...]:
    return tuple(str(value).split("+"))


def _is_number(value: Value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _key(point: Mapping[str, Value]) -> str:
    return json.dumps(dict(point), sort_keys=True)


def _distinct(points: Iterable[dict[str, Value] | None]) -> list[dict[str, Value]]:
    """Return the points that aren't None, each once, in order."""
    found: dict[str, dict[str, Value]] = {}
    for point in points:
        if point is not None:
            found.setdefault(_key(point), point)
    return list(found.values())


# EDIT THESE CONSTANTS: the sweep plan's axes (reports/sweep-plan.md#what-is-tuned).
# The quality thresholds other than the dataset's own (finger-tapping-2025: SCI 0.6, CV 15 %).
QUALITY: dict[str, QualityThresholds] = {
    "none": QualityThresholds(sci_bad=-1.0, cv_bad_percent=NEVER_PERCENT),  # flags no pair
    "sci-0.75-cv-10": QualityThresholds(sci_bad=0.75, cv_bad_percent=10.0),
    "sci-0.8-cv-7.5": QualityThresholds(sci_bad=0.8, cv_bad_percent=7.5),
}
SEGMENT_SETS = tuple(f"{SEGMENTS}{count}" for count in (10, 5, 3, 2))
SPACE: dict[str, tuple[Value, ...]] = {
    "filter": (BUTTERWORTH, MOVING_AVERAGE, EXPONENTIAL_MOVING_AVERAGE, DETREND),
    "low_pass_hz": (0.2, 0.1, 0.15, 0.3, 0.5),
    "high_pass": (0.01, 0.005, 0.02, NO_HIGH_PASS, DETREND),
    "order": (2, 1, 3, 4),
    "method": (STANDARD, TS_IMPLEMENTATION),
    "common_average": (OFF, ON),
    "cbsi": (OFF, ON),
    "quality": (DATASET_THRESHOLDS, *QUALITY),
    # At most 10 s: finger-tapping-2025's second trial starts 10 s after the baseline ends, and a
    # longer window would grade it later than the others do (splits.first_gradable_offset).
    "window_seconds": (10.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0),
    "delay_seconds": (0.0, 1.0, 2.0, 3.0, 4.0),
    "measures": ("hbo+hbr", "hbo", "hbr", "hbt"),
    "features": (
        "mean+slope",
        "mean",
        "mean+peak",
        "mean+slope+peak+minimum",
        "mean+slope+peak+minimum+variance",
        "mean+slope+peak+minimum+variance+skewness+kurtosis",
        *SEGMENT_SETS,
    ),
    "kept": (ALL_FEATURES, 10, 20, 40, 80),
    "spatial_pca": (0, 1, 2),
}
# The program's defaults: the Reference preset's band-pass, the dataset's thresholds, 10 s
# windows, D = 0, mean and slope of HbO and HbR, every feature, no spatial PCA.
BASE: dict[str, Value] = {axis: values[0] for axis, values in SPACE.items()}
MODELS = (
    ModelSpec(
        "lda",
        shrinkage_lda,
        {
            f"shrinkage-{value}": {"lineardiscriminantanalysis__shrinkage": value}
            for value in ("auto", 0.1, 0.4, 0.8)
        },
    ),
    ModelSpec(
        "logistic",
        logistic_regression,
        {f"C-{value:g}": {"logisticregression__C": value} for value in (1.0, 0.01, 0.1, 10.0)},
    ),
    ModelSpec(
        "svm",
        svm,
        {
            f"C-{value:g}": {"calibratedclassifiercv__estimator__C": value}
            for value in (1.0, 0.01, 0.1, 10.0)
        },
    ),
    # Its default (depth 3, 200 trees), then the corners of depth {2, 4} × trees {100, 300}.
    ModelSpec(
        "xgboost",
        xgboost,
        {
            f"depth-{depth}-trees-{trees}": {
                "xgbclassifier__max_depth": depth,
                "xgbclassifier__n_estimators": trees,
            }
            for depth, trees in ((3, 200), (2, 100), (2, 300), (4, 100), (4, 300))
        },
    ),
    # C {1, 10} × γ {"scale", 0.001}; "scale" is 1 / the number of features, standardised.
    ModelSpec(
        "rbf_svm",
        rbf_svm,
        {
            f"C-{c:g}-gamma-{gamma}": {
                "calibratedclassifiercv__estimator__C": c,
                "calibratedclassifiercv__estimator__gamma": gamma,
            }
            for c, gamma in ((1.0, "scale"), (10.0, "scale"), (1.0, 0.001), (10.0, 0.001))
        },
    ),
    ModelSpec(
        "knn",
        knn,
        {f"k-{k}": {"kneighborsclassifier__n_neighbors": k} for k in (5, 11, 21, 41)},
    ),
    # Ledoit–Wolf or a fixed shrinkage × C {1, 0.1}, on 3 or more segment means: from 2, the
    # centred samples are x and −x, Ledoit–Wolf's shrinkage is 0 and no covariance is invertible.
    ModelSpec(
        "riemann",
        riemann_lr,
        {
            f"shrinkage-{shrinkage}-C-{c:g}": {
                "tangentspacefeatures__shrinkage": shrinkage,
                "logisticregression__C": c,
            }
            for shrinkage, c in (("auto", 1.0), ("auto", 0.1), (0.5, 1.0), (0.5, 0.1))
        },
        accepts=frozenset(SEGMENT_SETS) - {f"{SEGMENTS}2"},
        layout={
            "tangentspacefeatures__features_per_channel": FEATURES_PER_CHANNEL,
            "tangentspacefeatures__blocks": BLOCKS,
        },
    ),
    # On the 10 segment means: MiniRocket's kernels need 9 values or more.
    ModelSpec(
        "minirocket",
        minirocket,
        {
            f"alpha-{alpha:g}": {"calibratedclassifiercv__estimator__alpha": alpha}
            for alpha in (1.0, 0.1, 10.0, 100.0)
        },
        accepts=frozenset({f"{SEGMENTS}10"}),
        layout={"minirocket__features_per_channel": FEATURES_PER_CHANNEL},
    ),
)
