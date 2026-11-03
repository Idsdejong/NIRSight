"""Tests for classify/model.py: the classes, ModelInfo and its training data, saving and loading,
and predicting."""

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

from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.model import (
    NO_CLASS,
    Classes,
    Model,
    ModelInfo,
    RecordingRef,
    TrainedRecording,
    load_model,
    save_model,
)
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.presets import REFERENCE, Preset, StageSettings
from tests.fnirs_analyses import helpers

REST_VS_ACTIVE = Classes((("rest", ("rest",)), ("active", ("left", "right"))))
FEATURE_INPUT = FeatureInput("filtered", ("S1_D1 hbo", "S1_D1 hbr", "S2_D2 hbo"), ("mean",))
RUN_1 = RecordingRef("tapping", (("sub", "01"), ("task", "x"), ("run", "01")))
RUN_2 = RecordingRef("tapping", (("sub", "01"), ("task", "x"), ("run", "02")))
OTHER_RUN_1 = RecordingRef("other", RUN_1.entities)
TRAINING = (
    TrainedRecording(RUN_1, 25.5, 250.0),
    TrainedRecording(OTHER_RUN_1, 30.5, 120.0),
    TrainedRecording(RUN_2, 30.5, 541.25),
)


def make_info(**changes: object) -> ModelInfo:
    info = ModelInfo(
        name="test model",
        classes=helpers.REST_VS_TASK,
        algorithm="lda",
        feature_input=FEATURE_INPUT,
        window=WindowSpec(),
        sfreq=4.0,
        wavelengths_nm=(760, 850),
        preset=REFERENCE,
        baseline_rule=BaselineMarkers(),
        processing_sample_rate_hz=4.5,
        training=TRAINING,
    )
    return replace(info, **changes)


def make_model(rng: np.random.Generator) -> tuple[Model, np.ndarray]:
    features = np.vstack([rng.normal(0, 1, (30, 3)), rng.normal(2, 1, (30, 3))])
    classes = np.repeat([0, 1], 30)
    estimator = make_pipeline(SimpleImputer(), StandardScaler(), LinearDiscriminantAnalysis())
    estimator.fit(features, classes)
    return Model(make_info(), estimator), features


# classes


def test_classes_find_the_class_of_a_marker_name() -> None:
    assert REST_VS_ACTIVE.names == ("rest", "active")
    assert len(REST_VS_ACTIVE) == 2
    assert REST_VS_ACTIVE.index_of("rest") == 0
    assert REST_VS_ACTIVE.index_of("right") == 1
    assert REST_VS_ACTIVE.index_of("initial rest") == NO_CLASS
    assert REST_VS_ACTIVE.index_of(None) == NO_CLASS


def test_the_classes_dict_round_trips() -> None:
    data = REST_VS_ACTIVE.to_dict()

    assert data == [
        {"name": "rest", "labels": ["rest"]},
        {"name": "active", "labels": ["left", "right"]},
    ]
    assert Classes.from_dict(data) == REST_VS_ACTIVE


@pytest.mark.parametrize(
    ("classes", "message"),
    [
        ((("rest", ("rest",)),), "2 or more classes"),
        ((("a", ("x",)), ("a", ("y",))), r"names \['a'\] are used twice"),
        ((("a", ("x",)), ("b", ())), "Class 'b' has no labels"),
        ((("a", ("x",)), (" ", ("y",))), "empty name"),
        ((("a", ("x",)), ("b", ("x",))), "Label 'x' is in both 'a' and 'b'"),
    ],
)
def test_invalid_classes_are_refused(classes: tuple, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Classes(classes)


# saving and loading


def test_save_and_load_give_identical_probabilities(
    rng: np.random.Generator, tmp_path: Path
) -> None:
    model, features = make_model(rng)

    save_model(tmp_path / "m.json", model)
    loaded = load_model(tmp_path / "m.json")

    assert (tmp_path / "m.joblib").is_file()
    assert loaded.info == model.info
    np.testing.assert_array_equal(loaded.predict_proba(features), model.predict_proba(features))


def test_the_json_has_the_header_and_documented_keys(
    rng: np.random.Generator, tmp_path: Path
) -> None:
    model, _ = make_model(rng)

    save_model(tmp_path / "m.json", model)
    data = json.loads((tmp_path / "m.json").read_text(encoding="utf-8"))

    assert data["format"] == "fnirs-analyses/model"
    assert data["version"] == 2
    assert list(data) == [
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
        "processing_sample_rate_hz",
        "baseline_rule",
        "training",
    ]
    assert data["classes"][1] == {"name": "task", "labels": ["task"]}
    assert data["window"] == {"window_seconds": 10.0, "step_seconds": 1.0, "delay_seconds": 5.0}
    assert data["baseline_rule"] == {"kind": "baseline_markers"}
    assert data["processing_sample_rate_hz"] == 4.5
    assert data["training"] == [
        {
            "dataset": "tapping",
            "recordings": [
                {
                    "entities": {"sub": "01", "task": "x", "run": "01"},
                    "from_seconds": 25.5,
                    "until_seconds": 250.0,
                },
                {
                    "entities": {"sub": "01", "task": "x", "run": "02"},
                    "from_seconds": 30.5,
                    "until_seconds": 541.25,
                },
            ],
        },
        {
            "dataset": "other",
            "recordings": [
                {
                    "entities": {"sub": "01", "task": "x", "run": "01"},
                    "from_seconds": 30.5,
                    "until_seconds": 120.0,
                }
            ],
        },
    ]


def test_the_training_data_is_grouped_by_dataset_and_round_trips() -> None:
    info = make_info()
    bare = make_info(training=(), processing_sample_rate_hz=None)

    assert info.training == (TRAINING[0], TRAINING[2], TRAINING[1])
    assert ModelInfo.from_dict(info.to_dict()) == info
    assert ModelInfo.from_dict(bare.to_dict()) == bare


def test_trained_span_matches_the_dataset_and_the_entities() -> None:
    info = make_info(training=TRAINING[:1])
    renamed = RecordingRef("tapping", (("sub", "01"), ("task", "y"), ("run", "01")))

    assert info.trained_span(RUN_1) == TRAINING[0]
    assert info.trained_span(OTHER_RUN_1) is None
    assert info.trained_span(RUN_2) is None
    assert info.trained_span(renamed) is None
    assert info.trained_span(None) is None
    assert RUN_1.describe() == "tapping sub-01 task-x run-01"
    assert TRAINING[0].describe() == "tapping sub-01 task-x run-01, 25.5–250.0 s"


def test_a_recording_listed_twice_is_refused() -> None:
    with pytest.raises(ValueError, match="training recording twice: tapping sub-01 task-x run-01"):
        make_info(training=(*TRAINING, TrainedRecording(RUN_1, 300.0, 400.0)))


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: TrainedRecording(RUN_1, 250.0, 250.0), "end after it starts"),
        (lambda: TrainedRecording(RUN_1, 0.0, float("inf")), "must be finite"),
        (lambda: RecordingRef("tapping", ()), "needs BIDS entities"),
        (lambda: RecordingRef("tapping", (("sub", "01"), ("sub", "02"))), "entity twice"),
        (lambda: RecordingRef(" ", RUN_1.entities), "dataset name is empty"),
        (lambda: make_info(processing_sample_rate_hz=0.0), "processing sample rate"),
    ],
)
def test_invalid_training_data_is_refused(make, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        make()


def test_a_custom_preset_round_trips() -> None:
    narrow = StageSettings("butterworth", params=BandPassParams(0.02, 0.1, 3))
    preset = Preset("Narrow", (*REFERENCE.stages[:2], narrow))
    info = make_info(preset=preset)

    assert ModelInfo.from_dict(info.to_dict()).preset == preset


def test_any_algorithm_name_is_informational() -> None:
    info = make_info(algorithm="forest of my own")

    assert ModelInfo.from_dict(info.to_dict()).algorithm == "forest of my own"


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda data: data.update(version=1), "version 1 is not supported"),
        (lambda data: data.update(extra=1), "unknown keys"),
        (lambda data: data.pop("training"), "missing training"),
        (lambda data: data["training"].append(data["training"][0]), "dataset tapping twice"),
        (lambda data: data["training"][0]["recordings"][0].pop("until_seconds"), "until_seconds"),
        (lambda data: data.update(format="fnirs-analyses/bundle"), "fnirs-analyses/bundle"),
    ],
)
def test_bad_json_is_refused(change, match: str, rng: np.random.Generator, tmp_path: Path) -> None:
    model, _ = make_model(rng)
    save_model(tmp_path / "m.json", model)
    data = json.loads((tmp_path / "m.json").read_text(encoding="utf-8"))
    change(data)
    (tmp_path / "m.json").write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match=match) as error:
        load_model(tmp_path / "m.json")
    assert "m.json" in str(error.value)


def test_a_missing_estimator_is_named(rng: np.random.Generator, tmp_path: Path) -> None:
    model, _ = make_model(rng)
    save_model(tmp_path / "m.json", model)
    (tmp_path / "m.joblib").unlink()

    with pytest.raises(ValueError, match=r"m\.joblib is missing"):
        load_model(tmp_path / "m.json")


def test_a_broken_estimator_file_is_a_value_error(rng: np.random.Generator, tmp_path: Path) -> None:
    model, _ = make_model(rng)
    save_model(tmp_path / "m.json", model)
    (tmp_path / "m.joblib").write_bytes(b"not a joblib file")

    with pytest.raises(ValueError, match=r"m\.joblib could not be loaded"):
        load_model(tmp_path / "m.json")


@pytest.mark.parametrize("existing", ["m.json", "m.joblib"])
def test_saving_never_overwrites(rng: np.random.Generator, tmp_path: Path, existing: str) -> None:
    model, _ = make_model(rng)
    (tmp_path / existing).write_text("keep", encoding="utf-8")

    with pytest.raises(FileExistsError, match="choose another model name"):
        save_model(tmp_path / "m.json", model)
    assert (tmp_path / existing).read_text(encoding="utf-8") == "keep"


# predicting


def test_predict_proba_checks_the_feature_count(rng: np.random.Generator) -> None:
    model, features = make_model(rng)

    with pytest.raises(ValueError, match="reads 3 features"):
        model.predict_proba(features[:, :2])
    assert model.predict_proba(np.empty((0, 3))).shape == (0, 2)


def test_a_window_gets_the_same_probabilities_in_any_batch(rng: np.random.Generator) -> None:
    model, features = make_model(rng)

    whole = model.predict_proba(features)
    pieces = [model.predict_proba(features[start : start + 7]) for start in range(0, 60, 7)]

    np.testing.assert_array_equal(np.vstack(pieces), whole)
