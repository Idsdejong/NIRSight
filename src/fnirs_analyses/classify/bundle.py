"""Bundles: a trained model and everything needed to feed it, as a folder.

``bundle.json`` holds ``BundleInfo``: the task and its classes, the model kind, the model input,
the windows, what the model was trained on (rate, wavelengths, preset, baseline rule, files) and
how. ``model.joblib`` holds the fitted sklearn pipeline. Snapshots carry the info only.

joblib files can run code when loaded: load only bundles you made.
"""

from __future__ import annotations

import os
import pickle
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

import joblib
import numpy as np

from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.models import MODEL_KINDS, Classifier
from fnirs_analyses.classify.tasks import Classes, Task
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

FORMAT = "fnirs-analyses/bundle"
VERSION = 1
INFO_FILE = "bundle.json"
MODEL_FILE = "model.joblib"

_KEYS = (
    "format",
    "version",
    "name",
    "task",
    "classes",
    "model_kind",
    "feature_input",
    "window",
    "sfreq",
    "wavelengths_nm",
    "preset",
    "baseline_rule",
    "protocol_name",
    "training_files",
    "training_metrics",
    "seed",
    "git_commit",
    "created",
)


@dataclass(frozen=True, slots=True)
class TrainingFile:
    """A file a bundle was trained on: its name and the SHA-256 of its bytes (hex)."""

    name: str
    sha256: str


@dataclass(frozen=True, slots=True)
class BundleInfo:
    """Everything in bundle.json: the task, how to feed the model, and what it was trained on.

    - ``classes``: the task resolved through the training protocol; column order of the model.
    - ``sfreq``: the training sample rate in Hz; ``wavelengths_nm`` the training wavelengths.
    - ``preset``: a full snapshot of the training preset.
    - ``training_metrics``: counts and in-sample scores by name.
    - ``created``: ISO 8601 in UTC.
    """

    name: str
    task: Task
    classes: Classes
    model_kind: str
    feature_input: FeatureInput
    window: WindowSpec
    sfreq: float
    wavelengths_nm: tuple[float, ...]
    preset: Preset
    baseline_rule: BaselineRule
    protocol_name: str
    training_files: tuple[TrainingFile, ...] = ()
    training_metrics: Mapping[str, float] = field(default_factory=dict)
    seed: int = 0
    git_commit: str | None = None
    created: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "wavelengths_nm", tuple(float(nm) for nm in self.wavelengths_nm))
        object.__setattr__(self, "training_files", tuple(self.training_files))
        object.__setattr__(
            self,
            "training_metrics",
            MappingProxyType({key: float(value) for key, value in self.training_metrics.items()}),
        )
        if self.model_kind not in MODEL_KINDS:
            raise ValueError(
                f"Unknown model kind {self.model_kind!r}; use one of {', '.join(MODEL_KINDS)}"
            )
        if len(self.classes) < 2:
            raise ValueError(f"Bundle '{self.name}' has {len(self.classes)} class(es); needs 2+")
        task_names = tuple(spec.name for spec in self.task.classes)
        if task_names != self.classes.names:
            raise ValueError(
                f"Bundle '{self.name}': the task's classes {list(task_names)} differ from the "
                f"resolved classes {list(self.classes.names)}; resolve the task again"
            )

    def to_dict(self) -> dict[str, object]:
        """Return the info as a JSON-ready dict, header included."""
        return {
            **header(FORMAT, VERSION),
            "name": self.name,
            "task": self.task.to_dict(),
            "classes": self.classes.to_dict(),
            "model_kind": self.model_kind,
            "feature_input": self.feature_input.to_dict(),
            "window": self.window.to_dict(),
            "sfreq": self.sfreq,
            "wavelengths_nm": list(self.wavelengths_nm),
            "preset": self.preset.to_dict(),
            "baseline_rule": self.baseline_rule.to_dict(),
            "protocol_name": self.protocol_name,
            "training_files": [
                {"name": file.name, "sha256": file.sha256} for file in self.training_files
            ],
            "training_metrics": dict(self.training_metrics),
            "seed": self.seed,
            "git_commit": self.git_commit,
            "created": self.created,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> BundleInfo:
        """Return the info stored by ``to_dict()``; unknown and missing keys are errors."""
        check_header(data, FORMAT, VERSION)
        check_keys(data, _KEYS, "A bundle")
        git_commit = data["git_commit"]
        metrics = require_object(data["training_metrics"], "The training metrics")
        return cls(
            name=require_text(data["name"], "The bundle name"),
            task=Task.from_dict(require_object(data["task"], "The task")),
            classes=Classes.from_dict(require_list(data["classes"], "The classes")),
            model_kind=require_text(data["model_kind"], "The model kind"),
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
            protocol_name=require_text(data["protocol_name"], "The protocol name"),
            training_files=tuple(
                _training_file(item)
                for item in require_list(data["training_files"], "The training files")
            ),
            training_metrics={
                key: require_number(value, f"Metric '{key}'") for key, value in metrics.items()
            },
            seed=int(require_number(data["seed"], "The seed")),
            git_commit=None if git_commit is None else require_text(git_commit, "The commit"),
            created=require_text(data["created"], "The creation time"),
        )


@dataclass(frozen=True, slots=True, eq=False)
class Bundle:
    """A trained model with its info.

    joblib files can run code when loaded: load only bundles you made.
    """

    info: BundleInfo
    model: Classifier

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        """Return the probabilities ``(k, n_classes)`` for features ``(k, n_features)``.

        Columns are the classes in ``info.classes`` order; each row depends on its own window only,
        whatever the batch. Raise ``ValueError`` for a wrong feature count.
        """
        features = np.asarray(features, dtype=np.float64)
        n_features = len(self.info.feature_input.names())
        if features.ndim != 2 or features.shape[1] != n_features:
            raise ValueError(
                f"Bundle '{self.info.name}' reads {n_features} features per window; got "
                f"{features.shape}"
            )
        if len(features) == 0:
            return np.empty((0, len(self.info.classes)))
        # One window at a time: BLAS rounds a batch of rows differently from single rows, and a
        # window's probabilities must not depend on how many windows a chunk completed.
        rows = [self.model.predict_proba(features[i : i + 1]) for i in range(len(features))]
        return np.vstack(rows).astype(np.float64, copy=False)


def save_bundle(bundle: Bundle, folder: str | os.PathLike[str], *, overwrite: bool = False) -> None:
    """Write ``bundle.json`` and ``model.joblib`` into ``folder``, creating it.

    Raise ``FileExistsError`` when the folder already holds a bundle, unless ``overwrite``.
    """
    folder = Path(folder)
    if (folder / INFO_FILE).exists() and not overwrite:
        raise FileExistsError(
            f"{folder} already holds a bundle; pass overwrite=True or choose another folder"
        )
    folder.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle.model, folder / MODEL_FILE)
    write_json(folder / INFO_FILE, bundle.info.to_dict())


def load_bundle(folder: str | os.PathLike[str]) -> Bundle:
    """Return the bundle stored in ``folder``; every problem is a ``ValueError`` naming it."""
    folder = Path(folder)
    for name in (INFO_FILE, MODEL_FILE):
        if not (folder / name).is_file():
            raise ValueError(f"{folder}: {name} is missing; is this a bundle folder?")
    try:
        info = BundleInfo.from_dict(read_json(folder / INFO_FILE))
    except ValueError as error:
        raise ValueError(f"{folder}: {error}") from error
    try:
        model = joblib.load(folder / MODEL_FILE)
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
        raise ValueError(f"{folder}: {MODEL_FILE} could not be loaded: {error}") from error
    return Bundle(info, model)


def _training_file(item: object) -> TrainingFile:
    data = require_object(item, "A training file")
    check_keys(data, ("name", "sha256"), "A training file")
    return TrainingFile(
        require_text(data["name"], "A training file name"),
        require_text(data["sha256"], "A training file hash"),
    )
