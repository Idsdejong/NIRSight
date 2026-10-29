"""What a batch runs: candidates, input runs and the batch settings."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.classify.evaluation import EVALUATIONS
from fnirs_analyses.classify.features import FEATURES
from fnirs_analyses.classify.models import MODEL_KINDS
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineRule, ProtocolBaseline
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.processing.base import check_participant_age, check_processing_sample_rate
from fnirs_analyses.processing.pipeline import TAPS, Tap
from fnirs_analyses.processing.presets import REFERENCE, Preset

FORMAT = "fnirs-analyses/batch"
VERSION = 2

_NAME = re.compile(r"[\w.-]+")


@dataclass(frozen=True, slots=True)
class Candidate:
    """A model to compare: its name (used in file and folder names), a model kind from
    ``MODEL_KINDS`` and its input: the preset, the tap, the measures read from it and the
    features per channel."""

    name: str
    model_kind: str
    preset: Preset = REFERENCE
    tap: Tap = "filtered"
    measures: tuple[str, ...] = ("hbo", "hbr")
    features: tuple[str, ...] = ("mean", "slope")

    def __post_init__(self) -> None:
        object.__setattr__(self, "measures", tuple(self.measures))
        object.__setattr__(self, "features", tuple(self.features))
        if not _NAME.fullmatch(self.name):
            raise ValueError(
                f"Candidate name {self.name!r}: use letters, digits, '_', '-' and '.' only"
            )
        if self.model_kind not in MODEL_KINDS:
            raise ValueError(
                f"Candidate {self.name}: unknown model kind {self.model_kind!r}; use one of "
                f"{', '.join(MODEL_KINDS)}"
            )
        if self.tap not in TAPS:
            raise ValueError(f"Candidate {self.name}: unknown tap {self.tap!r}")
        unknown = [feature for feature in self.features if feature not in FEATURES]
        if unknown or not self.features:
            raise ValueError(
                f"Candidate {self.name}: features must be one or more of {', '.join(FEATURES)}"
            )

    @property
    def input_key(self) -> tuple[object, ...]:
        """Return what decides the features: candidates with equal keys share them."""
        return (self.preset, self.tap, self.measures, self.features)

    def to_dict(self) -> dict[str, object]:
        """Return the candidate as JSON-ready data, the full preset included."""
        return {
            "name": self.name,
            "model_kind": self.model_kind,
            "preset": self.preset.to_dict(),
            "tap": self.tap,
            "measures": list(self.measures),
            "features": list(self.features),
        }


@dataclass(frozen=True, slots=True)
class BatchRun:
    """An input run: its group (a subject), its name (``"S01R2"``), its file and notes on it.

    ``participant_age_years`` goes to the DPF, as the session setting does; None when unknown. A
    group's runs are in recording order wherever a batch lists them.
    """

    group: str
    name: str
    path: Path
    notes: tuple[str, ...] = ()
    participant_age_years: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", Path(os.fspath(self.path)))
        object.__setattr__(self, "notes", tuple(self.notes))
        check_participant_age(self.participant_age_years)


@dataclass(frozen=True, slots=True)
class BatchSettings:
    """How to run a batch.

    - ``tasks``: each resolved through ``protocol``; ``candidates`` with unique names.
    - ``evaluation``: a key of ``EVALUATIONS``.
    - ``reference``: the candidate the summary compares the others with; None for none.
    - ``seeds``: every candidate is trained once per seed.
    - ``write_features``: write the features of every window (large files).
    - ``processing_sample_rate_hz``: the rate the per-sample methods count with, as the session
      setting; None means each run's own rate.
    """

    name: str
    protocol: Protocol
    tasks: tuple[Task, ...]
    candidates: tuple[Candidate, ...]
    evaluation: str = "last_run_held_out"
    reference: str | None = "svm"
    baseline_rule: BaselineRule = ProtocolBaseline()
    window: WindowSpec = WindowSpec()
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS
    seeds: tuple[int, ...] = field(default=(0,))
    write_features: bool = True
    processing_sample_rate_hz: float | None = None

    def __post_init__(self) -> None:
        check_processing_sample_rate(self.processing_sample_rate_hz)
        for name in ("tasks", "candidates", "seeds"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        if not _NAME.fullmatch(self.name):
            raise ValueError(f"Batch name {self.name!r}: use letters, digits, '_', '-' and '.'")
        if not self.tasks or not self.candidates or not self.seeds:
            raise ValueError("A batch needs one or more tasks, candidates and seeds")
        names = [candidate.name for candidate in self.candidates]
        if len(set(names)) != len(names):
            raise ValueError(f"Candidate names must be unique; got {', '.join(names)}")
        tasks = [task.name for task in self.tasks]
        if len(set(tasks)) != len(tasks):
            raise ValueError(f"Task names must be unique; got {', '.join(tasks)}")
        if self.evaluation not in EVALUATIONS:
            raise ValueError(
                f"Unknown evaluation {self.evaluation!r}; use one of {', '.join(EVALUATIONS)}"
            )
        if self.reference is not None and self.reference not in names:
            raise ValueError(
                f"The reference candidate {self.reference!r} is not among the candidates "
                f"({', '.join(names)}); add it or set reference=None"
            )

    def to_dict(self) -> dict[str, object]:
        """Return the settings as JSON-ready data."""
        return {
            "name": self.name,
            "protocol": self.protocol.to_dict(),
            "tasks": [task.to_dict() for task in self.tasks],
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "evaluation": self.evaluation,
            "reference": self.reference,
            "baseline_rule": self.baseline_rule.to_dict(),
            "window": self.window.to_dict(),
            "thresholds": self.thresholds.to_dict(),
            "seeds": list(self.seeds),
            "write_features": self.write_features,
            "processing_sample_rate_hz": self.processing_sample_rate_hz,
        }
