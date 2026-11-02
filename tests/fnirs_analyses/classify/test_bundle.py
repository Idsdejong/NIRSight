"""Tests for classify/bundle.py: BundleInfo, saving and loading, and the checks on load."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from fnirs_analyses.classify.bundle import (
    INFO_FILE,
    MODEL_FILE,
    Bundle,
    BundleInfo,
    TrainingFile,
    load_bundle,
    save_bundle,
)
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.presets import REFERENCE, Preset, StageSettings
from tests.fnirs_analyses import helpers

TASK = Task.from_scheme("rest vs task", {"rest": ["rest"], "task": ["task"]})
FEATURE_INPUT = FeatureInput("filtered", ("S1_D1 hbo", "S1_D1 hbr", "S2_D2 hbo"), ("mean",))


def make_info(**changes: object) -> BundleInfo:
    info = BundleInfo(
        name="test bundle",
        task=TASK,
        classes=TASK.resolve(helpers.SYNTHETIC_PROTOCOL),
        model_kind="lda",
        feature_input=FEATURE_INPUT,
        window=WindowSpec(),
        sfreq=4.0,
        wavelengths_nm=(760, 850),
        preset=REFERENCE,
        baseline_rule=ProtocolBaseline(),
        protocol_name="synthetic",
        training_files=(TrainingFile("a.nirs", "ab" * 32),),
        training_metrics={"windows": 80, "training balanced accuracy": 0.9},
        seed=0,
        git_commit=None,
        created="2026-10-28T12:00:00+00:00",
    )
    return replace(info, **changes)


def make_bundle(rng: np.random.Generator) -> tuple[Bundle, np.ndarray]:
    features = np.vstack([rng.normal(0, 1, (30, 3)), rng.normal(2, 1, (30, 3))])
    classes = np.repeat([0, 1], 30)
    model = make_pipeline(SimpleImputer(), StandardScaler(), LinearDiscriminantAnalysis())
    model.fit(features, classes)
    return Bundle(make_info(), model), features


def test_save_and_load_give_identical_probabilities(
    rng: np.random.Generator, tmp_path: Path
) -> None:
    bundle, features = make_bundle(rng)

    save_bundle(bundle, tmp_path / "b")
    loaded = load_bundle(tmp_path / "b")

    assert loaded.info == bundle.info
    np.testing.assert_array_equal(loaded.predict_proba(features), bundle.predict_proba(features))


def test_bundle_json_has_the_header_and_documented_keys(
    rng: np.random.Generator, tmp_path: Path
) -> None:
    bundle, _ = make_bundle(rng)

    save_bundle(bundle, tmp_path)
    data = json.loads((tmp_path / INFO_FILE).read_text(encoding="utf-8"))

    assert data["format"] == "fnirs-analyses/bundle"
    assert data["version"] == 1
    assert list(data) == [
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
    ]
    assert data["classes"][1] == {"name": "task", "labels": ["task"], "values": [3]}
    assert data["window"] == {"window_seconds": 10.0, "step_seconds": 1.0, "delay_seconds": 5.0}


def test_a_custom_preset_round_trips() -> None:
    narrow = StageSettings("butterworth", params=BandPassParams(0.02, 0.1, 3))
    preset = Preset("Narrow", (*REFERENCE.stages[:2], narrow))
    info = make_info(preset=preset)

    assert BundleInfo.from_dict(info.to_dict()).preset == preset


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda data: data.update(version=2), "version 2 is not supported"),
        (lambda data: data.update(extra=1), "unknown keys"),
        (lambda data: data.pop("seed"), "missing seed"),
    ],
)
def test_bad_bundle_json_is_refused(
    change, match: str, rng: np.random.Generator, tmp_path: Path
) -> None:
    bundle, _ = make_bundle(rng)
    save_bundle(bundle, tmp_path)
    data = json.loads((tmp_path / INFO_FILE).read_text(encoding="utf-8"))
    change(data)
    (tmp_path / INFO_FILE).write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match=match) as error:
        load_bundle(tmp_path)
    assert str(tmp_path) in str(error.value)


def test_a_missing_model_is_named(rng: np.random.Generator, tmp_path: Path) -> None:
    bundle, _ = make_bundle(rng)
    save_bundle(bundle, tmp_path)
    (tmp_path / MODEL_FILE).unlink()

    with pytest.raises(ValueError, match="model.joblib is missing"):
        load_bundle(tmp_path)


def test_a_broken_model_file_is_a_value_error(rng: np.random.Generator, tmp_path: Path) -> None:
    bundle, _ = make_bundle(rng)
    save_bundle(bundle, tmp_path)
    (tmp_path / MODEL_FILE).write_bytes(b"not a joblib file")

    with pytest.raises(ValueError, match="model.joblib could not be loaded"):
        load_bundle(tmp_path)


def test_saving_over_a_bundle_needs_overwrite(rng: np.random.Generator, tmp_path: Path) -> None:
    bundle, _ = make_bundle(rng)
    save_bundle(bundle, tmp_path)

    with pytest.raises(FileExistsError, match="overwrite=True"):
        save_bundle(bundle, tmp_path)
    save_bundle(bundle, tmp_path, overwrite=True)


def test_predict_proba_checks_the_feature_count(rng: np.random.Generator) -> None:
    bundle, features = make_bundle(rng)

    with pytest.raises(ValueError, match="reads 3 features"):
        bundle.predict_proba(features[:, :2])
    assert bundle.predict_proba(np.empty((0, 3))).shape == (0, 2)


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"model_kind": "forest"}, "Unknown model kind"),
        (
            {"task": Task.from_scheme("t", {"task": ["task"], "rest": ["rest"]})},
            "differ from the resolved classes",
        ),
    ],
)
def test_invalid_info_is_refused(changes: dict[str, object], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        make_info(**changes)


def test_a_window_gets_the_same_probabilities_in_any_batch(rng: np.random.Generator) -> None:
    bundle, features = make_bundle(rng)

    whole = bundle.predict_proba(features)
    pieces = [bundle.predict_proba(features[start : start + 7]) for start in range(0, 60, 7)]

    np.testing.assert_array_equal(np.vstack(pieces), whole)
