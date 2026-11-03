"""Tests for session/dataset.py: nirsight.json, new datasets, listing datasets and models, a
subject's facts and importing a file."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from fnirs_analyses.analysis.quality import QualityThresholds
from fnirs_analyses.analysis.response.settings import (
    DEFAULT_RESPONSE,
    ContrastPage,
    ResponseSettings,
)
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import create_dataset, import_recording
from fnirs_analyses.processing.presets import TS_INSPIRED
from fnirs_analyses.session.dataset import (
    DatasetConfig,
    SubjectFacts,
    dataset_of,
    has_positions,
    import_file,
    list_datasets,
    load_config,
    model_path,
    models,
    new_dataset,
    save_config,
    subject_facts,
)
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers


def test_the_config_round_trips(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    settings = SessionSettings(
        markers=helpers.SYNTHETIC_MARKERS,
        baseline_rule=BaselineMarkers(),
        view_preset=TS_INSPIRED,
        thresholds=QualityThresholds(sci_good=0.9),
        processing_sample_rate_hz=10.0,
        response=ResponseSettings(pages=(ContrastPage((("3", 1),)),), linear=False),
    )
    config = DatasetConfig("motor", settings, "rest-vs-task")

    save_config(dataset, config)

    assert load_config(dataset) == config
    data = json.loads((dataset / "nirsight.json").read_text(encoding="utf-8"))
    assert list(data) == [
        "schema_version",
        "task",
        "markers",
        "baseline",
        "processing",
        "quality",
        "response",
        "model",
    ]
    assert data["markers"]["1"] == {"name": "baseline", "role": "baseline"}
    assert data["processing"]["sample_rate_hz"] == 10.0
    assert data["response"]["pages"] == [{"3": 1}]
    assert not (dataset / "nirsight.json.tmp").exists()


def test_a_config_from_before_m12_reads_with_the_default_response(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    path = dataset / "nirsight.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["response"]
    path.write_text(json.dumps(data), encoding="utf-8")

    assert load_config(dataset).settings.response == DEFAULT_RESPONSE


def test_a_new_dataset_has_default_settings_and_its_task(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")

    assert dataset == tmp_path / "study"
    assert load_config(dataset) == DatasetConfig("motor")
    with pytest.raises(ValueError, match="only letters and digits"):
        new_dataset(tmp_path, "other", "finger-tap")
    with pytest.raises(ValueError, match="one folder name"):
        new_dataset(tmp_path, "a/b", "motor")


def test_a_missing_config_is_written_with_the_first_recordings_task(tmp_path: Path) -> None:
    dataset = create_dataset(tmp_path / "study", "study")
    with pytest.raises(ValueError, match="no recording to take the task from"):
        load_config(dataset)
    recording = helpers.as_recording(helpers.synthetic_recording())
    snirf = helpers.write_snirf(recording, tmp_path / "r.snirf")
    import_recording(snirf, recording_path(dataset, "01", "motor", 1))

    assert load_config(dataset) == DatasetConfig("motor")
    assert (dataset / "nirsight.json").is_file()


def test_an_unknown_version_or_key_is_refused(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    path = dataset / "nirsight.json"
    data = json.loads(path.read_text(encoding="utf-8"))

    path.write_text(json.dumps({**data, "schema_version": 2}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version 2 is not supported"):
        load_config(dataset)
    path.write_text(json.dumps({**data, "extra": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown keys"):
        load_config(dataset)


def test_datasets_and_models_are_listed(tmp_path: Path) -> None:
    root = tmp_path / "bids"
    second = new_dataset(root, "b", "motor")
    first = new_dataset(root, "a", "motor")
    (root / "not-a-dataset").mkdir()
    folder = model_path(first, "lda").parent
    folder.mkdir(parents=True)
    for name in ("svm.json", "svm.joblib", "lda.json"):
        (folder / name).write_text("", encoding="utf-8")

    assert list_datasets(root) == [first, second]
    assert list_datasets(tmp_path / "missing") == []
    assert models(first) == ["lda", "svm"]
    assert models(second) == []
    assert model_path(first, "lda") == first / "derivatives" / "nirsight" / "models" / "lda.json"
    assert dataset_of(first / "sub-01" / "nirs" / "x.snirf") == first.absolute()
    assert dataset_of(tmp_path / "x.snirf") is None


def test_subject_facts_give_the_task_runs_positions_and_age(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    assert subject_facts(dataset, "01") == SubjectFacts("motor")
    recording = helpers.as_recording(helpers.synthetic_recording())
    snirf = helpers.write_snirf(recording, tmp_path / "r.snirf")
    import_recording(snirf, recording_path(dataset, "01", "motor", 2), age=30)

    facts = subject_facts(dataset, "01")

    assert facts == SubjectFacts("motor", frozenset({2}), True, True, 30)
    assert facts.next_run == 3
    assert subject_facts(dataset, "02") == SubjectFacts("motor")
    with pytest.raises(ValueError, match="subject label has only letters and digits"):
        subject_facts(dataset, "0-1")


def test_import_file_adds_the_run_with_the_marker_maps_names(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    save_config(dataset, DatasetConfig("motor", SessionSettings(helpers.SYNTHETIC_MARKERS)))
    nirs = tmp_path / "outside.nirs"
    helpers.write_nirs(nirs, helpers.synthetic_recording())

    target = import_file(nirs, dataset, "07", 3, age=41)

    assert target == recording_path(dataset, "07", "motor", 3)
    assert target.is_file()
    events = target.with_name("sub-07_task-motor_run-03_events.tsv").read_text(encoding="utf-8")
    assert "\tbaseline\t1\n" in events
    assert subject_facts(dataset, "07").age == 41
    with pytest.raises(FileExistsError, match="choose another run"):
        import_file(nirs, dataset, "07", 3)


def test_has_positions_reads_the_file(tmp_path: Path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    with_positions = helpers.write_snirf(recording, tmp_path / "with.snirf")
    without = helpers.write_snirf(replace(recording, montage=None), tmp_path / "without.snirf")

    assert has_positions(with_positions)
    assert not has_positions(without)
