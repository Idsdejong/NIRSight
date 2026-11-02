"""Models: a fitted estimator and what is needed to feed it, as ``<name>.json`` + ``<name>.joblib``.

The JSON sidecar holds ``ModelInfo``: the classes (the marker names each accepts), the model input,
the windows, the sample rate and wavelengths it expects, the frozen preprocessing preset and the
baseline rule. ``algorithm`` and ``training_recordings`` are informational only. The joblib file
holds the fitted estimator (an sklearn pipeline). Snapshots carry the info only.

joblib files can run code when loaded: load only models you made.
"""

from __future__ import annotations

import os
import pickle
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineRule, baseline_rule_from_dict
from fnirs_analyses.core.json_files import (
    check_header,
    check_keys,
    header,
    read_json,
    require_list,
    require_number,
    require_object,
    require_text,
    write_json,
)
from fnirs_analyses.processing.presets import Preset

FORMAT = "fnirs-analyses/model"
VERSION = 1
NO_CLASS = -1  # a label in none of the classes, or no label yet

_KEYS = (
    "format",
    "version",
    "name",
    "classes",
    "algorithm",
    "feature_input",
    "window",
    "sfreq",
    "wavelengths_nm",
    "preset",
    "baseline_rule",
    "training_recordings",
)


@dataclass(frozen=True, slots=True)
class Classes:
    """The model's classes as ``(name, labels)`` pairs, in the column order of its probabilities.

    Each class lists the marker names it accepts (``rest ← rest``, ``active ← left, right``), so the
    grouping belongs to the model, not the dataset. Two or more classes with unique names, each
    with one or more labels; a label is in one class at most.
    """

    classes: tuple[tuple[str, tuple[str, ...]], ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "classes", tuple((name, tuple(labels)) for name, labels in self.classes)
        )
        if len(self.classes) < 2:
            raise ValueError(f"A model needs 2 or more classes; got {len(self.classes)}")
        owner: dict[str, str] = {}
        for name, labels in self.classes:
            if not name.strip():
                raise ValueError(f"A class with labels {list(labels)} has an empty name")
            if not labels:
                raise ValueError(f"Class '{name}' has no labels; give it one or more")
            for label in labels:
                if label in owner:
                    raise ValueError(
                        f"Label '{label}' is in both '{owner[label]}' and '{name}'; give each "
                        "label one class"
                    )
                owner[label] = name
        duplicates = sorted({name for name in self.names if self.names.count(name) > 1})
        if duplicates:
            raise ValueError(f"Class names {duplicates} are used twice; make them unique")

    @property
    def names(self) -> tuple[str, ...]:
        """Return the class names in column order."""
        return tuple(name for name, _ in self.classes)

    def __len__(self) -> int:
        return len(self.classes)

    def index_of(self, label: str | None) -> int:
        """Return the class index of a marker name; ``NO_CLASS`` for None or a name in none."""
        for index, (_, labels) in enumerate(self.classes):
            if label in labels:
                return index
        return NO_CLASS

    def to_dict(self) -> list[dict[str, object]]:
        """Return ``[{"name", "labels"}, ...]`` in column order."""
        return [{"name": name, "labels": list(labels)} for name, labels in self.classes]

    @classmethod
    def from_dict(cls, data: Sequence[object]) -> Classes:
        """Return the classes stored by ``to_dict()``; unknown and missing keys are errors."""
        classes = []
        for item in require_list(data, "The classes"):
            item = require_object(item, "A class")
            check_keys(item, ("name", "labels"), "A class")
            labels = require_list(item["labels"], "A class's 'labels'")
            classes.append(
                (
                    require_text(item["name"], "A class name"),
                    tuple(require_text(label, "A class label") for label in labels),
                )
            )
        return cls(tuple(classes))


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """Everything in the JSON sidecar.

    - ``classes``: the marker names each class accepts; column order of the estimator.
    - ``algorithm``: what the estimator is (``"lda"``), for people; informational only.
    - ``sfreq``: the training sample rate in Hz; ``wavelengths_nm`` the training wavelengths.
    - ``preset``: the frozen preprocessing; editing the view preset never changes it.
    - ``training_recordings``: the recordings it was fitted on, informational only.
    """

    name: str
    classes: Classes
    algorithm: str
    feature_input: FeatureInput
    window: WindowSpec
    sfreq: float
    wavelengths_nm: tuple[float, ...]
    preset: Preset
    baseline_rule: BaselineRule
    training_recordings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "wavelengths_nm", tuple(float(nm) for nm in self.wavelengths_nm))
        object.__setattr__(self, "training_recordings", tuple(self.training_recordings))

    def to_dict(self) -> dict[str, object]:
        """Return the info as a JSON-ready dict, header included."""
        return {
            **header(FORMAT, VERSION),
            "name": self.name,
            "classes": self.classes.to_dict(),
            "algorithm": self.algorithm,
            "feature_input": self.feature_input.to_dict(),
            "window": self.window.to_dict(),
            "sfreq": self.sfreq,
            "wavelengths_nm": list(self.wavelengths_nm),
            "preset": self.preset.to_dict(),
            "baseline_rule": self.baseline_rule.to_dict(),
            "training_recordings": list(self.training_recordings),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> ModelInfo:
        """Return the info stored by ``to_dict()``; unknown and missing keys are errors."""
        check_header(data, FORMAT, VERSION)
        check_keys(data, _KEYS, "A model")
        return cls(
            name=require_text(data["name"], "The model name"),
            classes=Classes.from_dict(require_list(data["classes"], "The classes")),
            algorithm=require_text(data["algorithm"], "The algorithm"),
            feature_input=FeatureInput.from_dict(
                require_object(data["feature_input"], "The model input")
            ),
            window=WindowSpec.from_dict(require_object(data["window"], "The window settings")),
            sfreq=require_number(data["sfreq"], "The sample rate"),
            wavelengths_nm=tuple(
                require_number(nm, "A wavelength")
                for nm in require_list(data["wavelengths_nm"], "The wavelengths")
            ),
            preset=Preset.from_dict(require_object(data["preset"], "The preset")),
            baseline_rule=baseline_rule_from_dict(
                require_object(data["baseline_rule"], "The baseline rule")
            ),
            training_recordings=tuple(
                require_text(name, "A training recording")
                for name in require_list(data["training_recordings"], "The training recordings")
            ),
        )


@dataclass(frozen=True, slots=True, eq=False)
class Model:
    """A fitted estimator with its info; ``estimator.predict_proba`` gives the class columns."""

    info: ModelInfo
    estimator: Any

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        """Return the probabilities ``(k, n_classes)`` for features ``(k, n_features)``.

        Columns are the classes in ``info.classes`` order; each row depends on its own window only,
        whatever the batch. Raise ``ValueError`` for a wrong feature count.
        """
        features = np.asarray(features, dtype=np.float64)
        n_features = len(self.info.feature_input.names())
        if features.ndim != 2 or features.shape[1] != n_features:
            raise ValueError(
                f"Model '{self.info.name}' reads {n_features} features per window; got "
                f"{features.shape}"
            )
        if len(features) == 0:
            return np.empty((0, len(self.info.classes)))
        # One window at a time: BLAS rounds a batch of rows differently from single rows, and a
        # window's probabilities must not depend on how many windows a chunk completed.
        rows = [self.estimator.predict_proba(features[i : i + 1]) for i in range(len(features))]
        return np.vstack(rows).astype(np.float64, copy=False)


def save_model(json_path: str | os.PathLike[str], model: Model) -> None:
    """Write ``<stem>.json`` and ``<stem>.joblib``; raise ``FileExistsError`` if either exists."""
    json_path = Path(json_path)
    joblib_path = json_path.with_suffix(".joblib")
    for path in (json_path, joblib_path):
        if path.exists():
            raise FileExistsError(f"{path} exists; choose another model name")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model.estimator, joblib_path)
    write_json(json_path, model.info.to_dict())


def load_model(json_path: str | os.PathLike[str]) -> Model:
    """Return the model of ``<stem>.json`` and ``<stem>.joblib``; every problem is a
    ``ValueError`` naming the file."""
    json_path = Path(json_path)
    joblib_path = json_path.with_suffix(".joblib")
    for path in (json_path, joblib_path):
        if not path.is_file():
            raise ValueError(f"{path} is missing; a model is <name>.json with <name>.joblib")
    try:
        info = ModelInfo.from_dict(read_json(json_path))
    except ValueError as error:
        raise ValueError(f"{json_path}: {error}") from error
    try:
        estimator = joblib.load(joblib_path)
    except (
        OSError,
        EOFError,
        pickle.UnpicklingError,
        AttributeError,
        ImportError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    ) as error:
        # The errors a corrupt or foreign pickle raises; anything else is a bug worth seeing.
        raise ValueError(f"{joblib_path} could not be loaded: {error}") from error
    return Model(info, estimator)
