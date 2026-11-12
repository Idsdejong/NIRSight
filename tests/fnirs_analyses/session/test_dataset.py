"""Tests for session/dataset.py: nirsight.json, new datasets, listing datasets and models, a
subject's facts and importing a file."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import QualityThresholds
from fnirs_analyses.analysis.response.settings import (
    DEFAULT_RESPONSE,
    ContrastPage,
    ResponseSettings,
)
from fnirs_analyses.classify.model import RecordingRef
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineWindow, FirstSeconds
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import capture_path, recording_path
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.formats.bids.write import create_dataset, import_recording
from fnirs_analyses.processing.presets import TS_INSPIRED
from fnirs_analyses.session.capture import Capture
from fnirs_analyses.session.dataset import (
    DatasetConfig,
    PositionsFacts,
    SubjectFacts,
    dataset_of,
    finish_capture,
    has_positions,
    import_file,
    list_datasets,
    load_config,
    model_path,
    models,
    new_dataset,
    positions_facts,
    prepare_recording,
    recording_ref,
    save_config,
    save_positions,
    subject_facts,
)
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.file import FileSource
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


def test_a_recording_ref_names_the_dataset_folder_and_the_entities(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    folder = dataset / "sub-01" / "nirs"

    found = recording_ref(folder / "sub-01_task-motor_run-02_nirs.snirf")

    assert found == RecordingRef("study", (("sub", "01"), ("task", "motor"), ("run", "02")))
    assert recording_ref(folder / "run 2.snirf") is None
    assert recording_ref(tmp_path / "sub-01_task-motor_run-02_nirs.snirf") is None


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


def test_a_recording_is_prepared_with_its_datasets_settings(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    thresholds = QualityThresholds(sci_bad=0.5)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, BaselineMarkers(), thresholds=thresholds)
    save_config(dataset, DatasetConfig("motor", settings))
    nirs = tmp_path / "outside.nirs"
    helpers.write_nirs(nirs, helpers.synthetic_recording())
    target = import_file(nirs, dataset, "07", 3)

    prepared = prepare_recording(target)
    other_rule = prepare_recording(target, FirstSeconds(5.0))
    other_thresholds = prepare_recording(target, thresholds=QualityThresholds(sci_bad=0.7))

    assert prepared.ref == recording_ref(target)
    assert prepared.settings.thresholds == thresholds
    assert prepared.baseline == BaselineWindow(0.0, 20.0)
    assert prepared.settings.markers == helpers.SYNTHETIC_MARKERS
    assert other_rule.baseline == BaselineWindow(0.0, 5.0)
    assert other_rule.settings.markers == helpers.SYNTHETIC_MARKERS
    assert other_thresholds.settings.thresholds == QualityThresholds(sci_bad=0.7)
    assert other_thresholds.flags.thresholds == QualityThresholds(sci_bad=0.7)
    assert other_thresholds.baseline == prepared.baseline


def test_a_recording_outside_a_dataset_cant_be_prepared(tmp_path: Path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    path = helpers.write_snirf(recording, tmp_path / "run.snirf")

    with pytest.raises(ValueError, match="not a BIDS recording in a dataset"):
        prepare_recording(path)


def test_has_positions_reads_the_file(tmp_path: Path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    with_positions = helpers.write_snirf(recording, tmp_path / "with.snirf")
    without = helpers.write_snirf(replace(recording, montage=None), tmp_path / "without.snirf")

    assert has_positions(with_positions)
    assert not has_positions(without)


def _imported(tmp_path: Path) -> tuple[Path, Recording]:
    dataset = new_dataset(tmp_path, "study", "motor")
    recording = helpers.as_recording(helpers.synthetic_recording())
    snirf = helpers.write_snirf(recording, tmp_path / "r.snirf")
    target = recording_path(dataset, "01", "motor", 1)
    import_recording(snirf, target)
    return target, recording


def test_positions_that_do_not_cover_the_source_are_refused_and_nothing_is_written(
    tmp_path: Path,
) -> None:
    target, recording = _imported(tmp_path)
    optodes = target.with_name("sub-01_optodes.tsv")
    before = optodes.read_bytes()
    preset = tmp_path / "montages" / "small_optodes.tsv"
    preset.parent.mkdir()
    preset.write_text("name\ttype\tx\ty\tz\nS1\tsource\t0\t0\t0\nD1\tdetector\t25\t0\t0\n", "utf-8")
    preset.with_name("small_coordsystem.json").write_text('{"NIRSCoordinateUnits": "mm"}', "utf-8")

    with pytest.raises(ValueError, match="no positions for S2_D2, S3_D3, S4_D4"):
        save_positions(target, recording.channels, optodes=preset)
    assert optodes.read_bytes() == before
    with pytest.raises(ValueError, match="miss S2_D2"):
        save_positions(
            target, recording.channels, montage=Montage(((0, 0, 0),), ((1, 0, 0),), ("S1_D1",))
        )


def test_saved_positions_are_the_subjects_for_every_run(tmp_path: Path) -> None:
    target, recording = _imported(tmp_path)
    farther = replace(
        recording.montage,
        detectors=tuple((x + 10.0, y, z) for x, y, z in recording.montage.detectors),
    )

    saved = save_positions(target, recording.channels, montage=farther)

    assert saved == farther
    assert saved.distances_mm(saved.pairs).tolist() == [40.0] * 4
    second = recording_path(target.parents[2], "01", "motor", 2)
    assert read_bids_recording(target).montage == farther
    facts = positions_facts(second)  # a run not recorded yet, as during a capture
    assert facts == PositionsFacts("01", target.with_name("sub-01_optodes.tsv"), 1)
    assert positions_facts(tmp_path / "outside.snirf") is None


def test_finalizing_a_capture_keeps_the_positions_saved_meanwhile(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "study", "motor")
    recording = helpers.as_recording(helpers.synthetic_recording())
    target = recording_path(dataset, "01", "motor", 1)
    info = replace(FileSource(recording).info, kind="lsl")
    capture = Capture(capture_path(target), info, "01")
    capture.write(
        recording.times - recording.times[0], recording.intensities, np.empty(0), np.empty(0)
    )
    capture.close()
    farther = replace(
        recording.montage,
        detectors=tuple((x + 10.0, y, z) for x, y, z in recording.montage.detectors),
    )
    save_positions(target, recording.channels, montage=farther)

    finish_capture(target)

    assert read_bids_recording(target).montage == farther
