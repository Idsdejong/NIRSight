"""Datasets for the app: the BIDS datasets under one root, their recordings and models, and each
dataset's program settings in ``nirsight.json``.

``app/`` imports only ``core`` and ``session``, so this is its door to ``formats.bids``. The
session itself stays dataset-free: the app loads a dataset's config to open a recording and saves
it when the settings or the model change.

``nirsight.json`` holds what BIDS has no place for, and nothing else::

    {"schema_version": 1, "task": "motor", "markers": {…}, "baseline": {…},
     "processing": {"pipeline": {…}, "sample_rate_hz": null}, "quality": {…},
     "response": {…}, "model": null}

``"response"`` came with M12.3; a file without it reads with the default GLM settings.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from fnirs_analyses.analysis.quality import QualityThresholds
from fnirs_analyses.analysis.response.settings import DEFAULT_RESPONSE, ResponseSettings
from fnirs_analyses.classify.model import RecordingRef
from fnirs_analyses.core.baseline import BaselineRule, baseline_rule_from_dict
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.json_files import (
    check_keys,
    read_json,
    require_object,
    require_text,
    write_json,
)
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.formats import read_recording
from fnirs_analyses.formats.bids.paths import (
    capture_path,
    dataset_root,
    find_sidecar,
    list_recordings,
    parse_name,
    recording_path,
    taken_runs,
)
from fnirs_analyses.formats.bids.read import (
    check_optodes,
    read_age,
    read_bids_recording,
    read_montage,
    read_participant,
)
from fnirs_analyses.formats.bids.write import (
    create_dataset,
    finalize_capture,
    import_recording,
    write_positions,
)
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.session.preparation import PreparedRun, prepare_run
from fnirs_analyses.session.settings import SessionSettings

__all__ = [
    "CONFIG_NAME",
    "DatasetConfig",
    "PositionsFacts",
    "SubjectFacts",
    "check_positions",
    "dataset_of",
    "discard_capture",
    "finish_capture",
    "has_positions",
    "import_file",
    "list_datasets",
    "list_recordings",
    "load_config",
    "model_path",
    "models",
    "new_dataset",
    "positions_facts",
    "prepare_recording",
    "recording_path",
    "recording_ref",
    "save_config",
    "save_positions",
    "subject_facts",
]

CONFIG_NAME = "nirsight.json"
SCHEMA_VERSION = 1
MODELS = Path("derivatives") / "nirsight" / "models"
_KEYS = ("schema_version", "task", "markers", "baseline", "processing", "quality", "model")
_OPTIONAL_KEYS = ("response",)
_LABEL = re.compile(r"^[A-Za-z0-9]+$")


@dataclass(frozen=True, slots=True)
class DatasetConfig:
    """A dataset's program settings: the task label for new recordings, the session settings and
    the selected model's name (None: no model)."""

    task: str
    settings: SessionSettings = field(default_factory=SessionSettings)
    model: str | None = None

    def model_file(self, dataset: str | os.PathLike[str]) -> Path | None:
        """Return the selected model's JSON file in ``dataset``, or None without a model."""
        return None if self.model is None else model_path(dataset, self.model)

    def to_dict(self) -> dict[str, object]:
        """Return the ``nirsight.json`` content."""
        settings = self.settings
        return {
            "schema_version": SCHEMA_VERSION,
            "task": self.task,
            "markers": settings.markers.to_dict(),
            "baseline": settings.baseline_rule.to_dict(),
            "processing": {
                "pipeline": settings.view_preset.to_dict(),
                "sample_rate_hz": settings.processing_sample_rate_hz,
            },
            "quality": settings.thresholds.to_dict(),
            "response": settings.response.to_dict(),
            "model": self.model,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> DatasetConfig:
        """Return the config in ``data``; raise ``ValueError`` for an unknown schema version."""
        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise ValueError(
                f"schema_version {version!r} is not supported; this program reads version "
                f"{SCHEMA_VERSION}"
            )
        check_keys(data, _KEYS, "nirsight.json", _OPTIONAL_KEYS)
        processing = require_object(data["processing"], "processing")
        check_keys(processing, ("pipeline", "sample_rate_hz"), "processing")
        model = data["model"]
        return cls(
            task=require_text(data["task"], "task"),
            settings=SessionSettings(
                markers=MarkerMap.from_dict(require_object(data["markers"], "markers")),
                baseline_rule=baseline_rule_from_dict(require_object(data["baseline"], "baseline")),
                view_preset=Preset.from_dict(require_object(processing["pipeline"], "pipeline")),
                thresholds=QualityThresholds.from_dict(require_object(data["quality"], "quality")),
                processing_sample_rate_hz=processing.get("sample_rate_hz"),
                response=(
                    ResponseSettings.from_dict(require_object(data["response"], "response"))
                    if "response" in data
                    else DEFAULT_RESPONSE
                ),
            ),
            model=None if model is None else require_text(model, "model"),
        )


@dataclass(frozen=True, slots=True)
class SubjectFacts:
    """What a dataset holds for a subject's next recording: the task label, the runs taken
    (captures not yet finalized included), whether the subject has optode files, and whether it
    has a ``participants.tsv`` row and with which age (None: unknown)."""

    task: str
    runs: frozenset[int] = frozenset()
    positions: bool = False
    participant: bool = False
    age: int | None = None

    @property
    def next_run(self) -> int:
        """Return the run after the highest taken."""
        return max(self.runs, default=0) + 1


def load_config(dataset: str | os.PathLike[str]) -> DatasetConfig:
    """Return a dataset's config. A missing ``nirsight.json`` is written with the default
    settings and the task of the first recording."""
    path = Path(dataset) / CONFIG_NAME
    if not path.is_file():
        recordings = list_recordings(dataset)
        if not recordings:
            raise ValueError(
                f"{dataset} has no {CONFIG_NAME} and no recording to take the task from"
            )
        config = DatasetConfig(parse_name(recordings[0].name)[0].get("task", "task"))
        save_config(dataset, config)
        return config
    try:
        return DatasetConfig.from_dict(read_json(path))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def save_config(dataset: str | os.PathLike[str], config: DatasetConfig) -> None:
    """Write ``nirsight.json`` through a temporary file, so a failed write leaves the old one."""
    path = Path(dataset) / CONFIG_NAME
    temporary = path.with_name(CONFIG_NAME + ".tmp")
    write_json(temporary, config.to_dict())
    os.replace(temporary, path)


def new_dataset(root: str | os.PathLike[str], name: str, task: str) -> Path:
    """Create the dataset ``<root>/<name>`` with its config; return it."""
    if not name.strip() or Path(name).name != name or name in (".", ".."):
        raise ValueError(f"A dataset name is one folder name; got {name!r}")
    _check_label(task, "task")
    dataset = create_dataset(Path(root) / name, name)
    save_config(dataset, DatasetConfig(task))
    return dataset


def subject_facts(dataset: str | os.PathLike[str], subject: str) -> SubjectFacts:
    """Return what ``dataset`` holds for a new recording of ``subject``."""
    _check_label(subject, "subject")
    task = load_config(dataset).task
    probe = recording_path(dataset, subject, task, 1)
    return SubjectFacts(
        task,
        taken_runs(dataset, subject, task),
        find_sidecar(probe, "optodes.tsv") is not None,
        read_participant(probe) is not None,
        read_age(probe),
    )


def has_positions(path: str | os.PathLike[str]) -> bool:
    """Return whether the ``.nirs`` or ``.snirf`` file at ``path`` has optode positions."""
    return read_recording(path).montage is not None


def import_file(
    source: str | os.PathLike[str],
    dataset: str | os.PathLike[str],
    subject: str,
    run: int,
    *,
    age: int | None = None,
) -> Path:
    """Import the file ``source`` as run ``run`` of ``subject`` with the dataset's task, its
    ``trial_type`` from the dataset's marker map; return the new recording. An existing recording
    raises ``FileExistsError``; a failure partway leaves what was written."""
    _check_label(subject, "subject")
    config = load_config(dataset)
    target = recording_path(dataset, subject, config.task, run)
    import_recording(source, target, age=age, names=config.settings.markers.names())
    return target


def finish_capture(
    recording: str | os.PathLike[str],
    *,
    age: int | None = None,
    markers: MarkerMap | None = None,
) -> Path:
    """Finalize the capture of ``recording`` into it, with ``trial_type`` from ``markers``; return
    the recording. On failure the capture stays in ``sourcedata/nirsight/`` and this can be
    called again."""
    return finalize_capture(
        capture_path(recording),
        age=age,
        names=None if markers is None else markers.names(),
    )


@dataclass(frozen=True, slots=True)
class PositionsFacts:
    """What a dataset holds for a recording's positions: its subject, the ``optodes.tsv`` that
    applies (None for none) and how many of the subject's recordings the dataset holds."""

    subject: str
    file: Path | None
    runs: int


def positions_facts(recording: str | os.PathLike[str]) -> PositionsFacts | None:
    """Return the positions facts of ``recording`` (which may not exist yet, as during a
    capture); None when it is in no dataset."""
    if dataset_of(recording) is None:
        return None
    subject = parse_name(Path(recording).name)[0]["sub"]
    runs = sum(
        parse_name(path.name)[0].get("sub") == subject
        for path in list_recordings(dataset_root(recording))
    )
    return PositionsFacts(subject, find_sidecar(recording, "optodes.tsv"), runs)


def check_positions(optodes: str | os.PathLike[str], channels: tuple[ChannelInfo, ...]) -> Montage:
    """Return the positions in the ``optodes.tsv`` at ``optodes`` (with its ``coordsystem.json``
    next to it) when they cover every pair of ``channels``; raise ``ValueError`` saying why
    they don't, or ``OSError`` when they can't be read."""
    return check_optodes(Path(optodes), channels)


def save_positions(
    recording: str | os.PathLike[str],
    channels: tuple[ChannelInfo, ...],
    *,
    optodes: str | os.PathLike[str] | None = None,
    montage: Montage | None = None,
) -> Montage:
    """Make ``optodes`` (copied with its ``coordsystem.json``) or ``montage`` (written in mm) the
    positions of ``recording``'s subject, and return them as read back for ``channels``.

    A file is checked first (``check_positions``): one that doesn't cover ``channels`` raises
    ``ValueError`` and nothing is written.
    """
    if optodes is not None:
        check_positions(optodes, channels)
    elif montage is not None and montage.missing(_pairs(channels)):
        raise ValueError(f"The positions miss {', '.join(montage.missing(_pairs(channels)))}")
    write_positions(recording, optodes=optodes, montage=montage)
    saved = read_montage(Path(recording).absolute(), channels)
    if saved is None:
        raise ValueError(f"The positions saved for {Path(recording).name} can't be read back")
    return saved


def _pairs(channels: tuple[ChannelInfo, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(channel.pair for channel in channels))


def prepare_recording(
    path: str | os.PathLike[str],
    baseline_rule: BaselineRule | None = None,
    thresholds: QualityThresholds | None = None,
) -> PreparedRun:
    """Return the dataset recording at ``path`` as a session holds it once every sample has
    arrived, with its dataset's marker map, thresholds and baseline rule (``baseline_rule`` and
    ``thresholds`` replace the dataset's when given).

    Reading can write the BIDS files the recording lacks (``read_bids_recording``). Raise
    ``ValueError`` for a file in no dataset or with no BIDS name, or when the baseline can't be
    resolved.
    """
    ref = recording_ref(path)
    dataset = dataset_of(path)
    if ref is None or dataset is None:
        raise ValueError(f"{path} is not a BIDS recording in a dataset")
    settings = load_config(dataset).settings
    if baseline_rule is not None:
        settings = replace(settings, baseline_rule=baseline_rule)
    if thresholds is not None:
        settings = replace(settings, thresholds=thresholds)
    return prepare_run(read_bids_recording(path), settings, ref)


def discard_capture(recording: str | os.PathLike[str]) -> None:
    """Delete the capture of ``recording``, so its run stays free."""
    capture_path(recording).unlink(missing_ok=True)


def list_datasets(root: str | os.PathLike[str]) -> list[Path]:
    """Return the datasets directly under ``root``, sorted by name."""
    root = Path(root)
    if not root.is_dir():
        return []
    return sorted(path for path in root.iterdir() if (path / "dataset_description.json").is_file())


def dataset_of(path: str | os.PathLike[str]) -> Path | None:
    """Return the dataset holding ``path``, or None when it is in none."""
    try:
        return dataset_root(path)
    except ValueError:
        return None


def recording_ref(path: str | os.PathLike[str]) -> RecordingRef | None:
    """Return the dataset recording at ``path``, by the dataset's folder name and the file's BIDS
    entities; None when it is in no dataset or its name isn't BIDS."""
    dataset = dataset_of(path)
    if dataset is None:
        return None
    try:
        entities, _ = parse_name(Path(path).name)
    except ValueError:
        return None
    return RecordingRef(dataset.name, tuple(entities.items())) if entities else None


def models(dataset: str | os.PathLike[str]) -> list[str]:
    """Return the names of the dataset's models, sorted."""
    return sorted(path.stem for path in (Path(dataset) / MODELS).glob("*.json"))


def model_path(dataset: str | os.PathLike[str], name: str) -> Path:
    """Return the JSON file of the dataset's model ``name``."""
    return Path(dataset) / MODELS / f"{name}.json"


def _check_label(label: str, what: str) -> None:
    if not _LABEL.match(label):
        raise ValueError(f"A {what} label has only letters and digits (BIDS); got {label!r}")
