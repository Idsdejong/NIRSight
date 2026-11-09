"""Splits: what each subject's model trains on and what it is tested on.

Two kinds, both from the recordings' own markers, never from hard-coded times:

- **Between runs** (``between_runs_split``): train on one whole run, test on another.
- **Within a run** (``within_run_split``): the run's task markers fall into groups of a set size;
  the first groups calibrate and the rest are the test. A run with no other run has held-out time
  instead of a held-out run. Training stops the grid's longest window W_max before the onset of the
  first test group's first task (``TrainingItem.until_seconds``). A session predicts only from the
  end of what a model trained on + its W, so a window never overlaps trained samples, and with this
  margin and a step of at most 1 s every window length has a prediction by 1 s after the first test
  trial's onset. So every configuration of a sweep trains up to one calibration end and is graded on
  the same trials from then on.

A task marker's group holds it and every marker up to the next group's first task marker, so the
rest after a task belongs to that task's group. Windows before the first group's first task join
that group (``window_groups``).

A split has a name (``"run-1-to-3"``), so a subject can have several in one sweep: the development
splits of a dataset are often two per subject.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fnirs_analyses.core.events import Marker, Role
from fnirs_analyses.formats.bids.paths import parse_name
from fnirs_analyses.session.dataset import prepare_recording
from fnirs_analyses.session.preparation import PreparedRun
from tools.training.training import TrainingItem

ALL_TRIALS = "all"  # the key of every test trial together in ``Split.test_trials``
WITHIN_RUN_END_RULE = (
    "the onset of the first test group's first task minus the grid's longest window"
)
BETWEEN_RUNS_END_RULE = "the whole training run"
_NAME = re.compile(r"[A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True)
class Split:
    """One subject's training and test data.

    - ``subject``: the BIDS subject label.
    - ``name``: which split of the subject it is, unique per subject (``"run-1-to-3"``); letters,
      digits, ``_``, ``.`` and ``-``, since it names table rows.
    - ``dataset``: the dataset's folder name.
    - ``train``: the recording to train on, and where its windows stop.
    - ``test``: the recording to test on, replayed from its start.
    - ``test_trials``: translated markers on the session axis to score together, by name:
      ``ALL_TRIALS`` for every test trial, and each test group's number for a split within a run.
    - ``train_group_starts``: s on the train recording's session axis, where each of its groups of
      trials starts: what a model tuning itself leaves out in turn.
    - ``test_start_seconds``: on a split within a run, the first test trial's onset; None between
      runs, where training and test share no samples.
    """

    subject: str
    name: str
    dataset: str
    train: TrainingItem
    test: Path
    test_trials: Mapping[str, tuple[Marker, ...]]
    train_group_starts: tuple[float, ...]
    test_start_seconds: float | None = None

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name):
            raise ValueError(
                f"A split's name {self.name!r} needs letters, digits, _, . or -: it names rows"
            )

    @property
    def calibration_end_rule(self) -> str:
        """Return how the calibration end was set, in words for a record."""
        return BETWEEN_RUNS_END_RULE if self.test_start_seconds is None else WITHIN_RUN_END_RULE


def group_onsets(prepared: PreparedRun, group_size: int) -> np.ndarray:
    """Return the onset of each group of ``group_size`` task markers, ``(n_groups,)`` s.

    Raise ``ValueError`` unless the task markers fill whole groups, each with no name twice: the
    marker file isn't what the protocol says, so a split from it can't be trusted.
    """
    task_values = set(prepared.settings.markers.values_with_role(Role.TASK))
    tasks = [marker for marker in prepared.markers if marker.value in task_values]
    name = "The run" if prepared.ref is None else prepared.ref.describe()
    if not tasks or len(tasks) % group_size:
        raise ValueError(f"{name} has {len(tasks)} task markers; expected groups of {group_size}")
    groups = [tasks[start : start + group_size] for start in range(0, len(tasks), group_size)]
    for number, group in enumerate(groups, start=1):
        values = [marker.value for marker in group]
        if len(set(values)) != len(values):
            raise ValueError(f"{name}: group {number} repeats a task marker: {values}")
    return np.array([group[0].time for group in groups], dtype=np.float64)


def run_number(path: str | Path) -> str:
    """Return the BIDS run of the recording at ``path`` without leading zeros (``"3"``); ``"1"``
    for a recording without a run entity."""
    entities, _ = parse_name(Path(path).name)
    run = entities.get("run", "1")
    return str(int(run)) if run.isdigit() else run


def between_runs_split(subject: str, train: Path, test: Path, group_size: int) -> Split:
    """Return a split that trains on the whole run ``train`` and tests all of the run ``test``,
    named ``"run-<train>-to-<test>"``."""
    train_run = prepare_recording(train)
    test_run = prepare_recording(test)
    return Split(
        subject,
        f"run-{run_number(train)}-to-{run_number(test)}",
        train_run.ref.dataset,
        TrainingItem(train),
        Path(test),
        {ALL_TRIALS: test_run.translated_markers},
        tuple(float(onset) for onset in group_onsets(train_run, group_size)),
    )


def within_run_split(
    subject: str,
    path: Path,
    group_size: int,
    calibration_groups: int,
    longest_window_seconds: float,
) -> Split:
    """Return a split of the run at ``path``: its first ``calibration_groups`` groups calibrate,
    and the later ones are the test. It is named ``"run-<run>-from-group-<first test group>"``.

    Calibration ends ``longest_window_seconds``, W_max of the grid
    (``sweep.longest_window_seconds``), before the first test group's onset. The test trials are
    every marker from that onset on, together and per group, by the group's number from 1. Raise
    ``ValueError`` when no group is left to test or W_max isn't > 0.
    """
    if not longest_window_seconds > 0:
        raise ValueError(f"The grid's longest window must be > 0 s; got {longest_window_seconds}")
    prepared = prepare_recording(path)
    onsets = group_onsets(prepared, group_size)
    if calibration_groups < 1 or calibration_groups >= len(onsets):
        raise ValueError(
            f"{path.name} has {len(onsets)} groups; {calibration_groups} can't calibrate and "
            "leave some to test"
        )
    test_start = float(onsets[calibration_groups])
    markers = prepared.translated_markers
    test_trials = {
        ALL_TRIALS: tuple(marker for marker in markers if marker.time >= test_start),
    }
    for number in range(calibration_groups, len(onsets)):
        stop = float(onsets[number + 1]) if number + 1 < len(onsets) else np.inf
        test_trials[str(number + 1)] = tuple(
            marker for marker in markers if onsets[number] <= marker.time < stop
        )
    return Split(
        subject,
        f"run-{run_number(path)}-from-group-{calibration_groups + 1}",
        prepared.ref.dataset,
        TrainingItem(path, test_start - longest_window_seconds),
        Path(path),
        test_trials,
        tuple(float(onset) for onset in onsets[:calibration_groups]),
        test_start,
    )


def window_groups(
    ends: np.ndarray, delay_seconds: float, group_starts: tuple[float, ...]
) -> np.ndarray:
    """Return the group each window's label falls in, ``(m,)`` int from 0, read at ``e − D`` as its
    class is; a label before the first start joins the first group."""
    starts = np.asarray(group_starts, dtype=np.float64)
    index = np.searchsorted(starts, np.asarray(ends) - delay_seconds, side="right") - 1
    return np.maximum(index, 0)


def leave_one_group_out(
    ends: np.ndarray, groups: np.ndarray, window_seconds: float
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return ``(train, test)`` window indices per group, for a model tuning itself.

    ``ends (m,)`` and ``groups (m,)`` are one recording's training windows, in time order. A
    training window overlapping the left-out group's span is dropped from that fold's training, on
    purpose: neighbouring windows share most of their samples, so without the drop the folds leak
    and tuning favours overfitted hyperparameters.
    """
    folds = []
    for group in np.unique(groups):
        test = np.flatnonzero(groups == group)
        span_start = ends[test[0]] - window_seconds
        span_end = ends[test[-1]]
        overlaps = (ends > span_start) & (ends - window_seconds < span_end)
        folds.append((np.flatnonzero(~overlaps), test))
    return folds
