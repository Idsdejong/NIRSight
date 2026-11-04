"""Results: an experiment's numbers as text and as files, so a paper's are never copied by hand.

A record's folder (``reports/experiments/data/<record>/``) holds:

- ``curves.csv``: every subject under every configuration, long format, one row per set of test
  trials and time since onset. It grows with the grid, so git ignores it; ``settings.json`` and its
  commit are enough to regenerate it by rerunning.
- ``selected.csv``: the same for the configuration nested selection chose for each subject, with
  its objective on the other subjects and its label delay. These are the numbers to report.
- ``settings.json``: every constant, the dataset, the commit, whether the tree was dirty and how
  calibration ended. A dirty tree makes the record exploratory, whatever its plan said; the commit
  proves the plan came first.

``paper_numbers.py`` turns numbers from those CSVs into the paper's ``.tex``.

To add an output: a pure function of the results here, and its launcher calls it.
"""

from __future__ import annotations

import csv
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.scoring import TrialScores
from fnirs_analyses.core.json_files import header, write_json
from tools.experiments.selection import OBJECTIVE_SECONDS
from tools.experiments.subject_statistics import summarize
from tools.experiments.sweep import Configuration, SweepResults

SETTINGS_FORMAT = "fnirs-analyses/experiment-settings"
SETTINGS_VERSION = 1
CURVES_FILE = "curves.csv"
SELECTED_FILE = "selected.csv"
SETTINGS_FILE = "settings.json"
CURVE_COLUMNS = (
    "subject",
    "dataset",
    "scheme",
    "model",
    "configuration",
    "round",
    "t_seconds",
    "balanced_accuracy",
    "trials",
)
SELECTED_COLUMNS = (*CURVE_COLUMNS, "objective_on_others", "delay_seconds")


@dataclass(frozen=True, slots=True)
class TreeState:
    """The code an experiment ran from: its commit, and whether the tree differed from it."""

    commit: str
    dirty: bool


def group_lines(groups: Mapping[str, Mapping[str, Sequence[float] | np.ndarray]]) -> list[str]:
    """Return a line per group and score: its ``n``, mean, SD and 95 % CI over subjects.

    ``groups`` holds each group's scores by name, ``(n_subjects,)``; a group with fewer than two
    subjects says so in one line.
    """
    lines = [f"{'Group':<24}{'n':>3}  {'Score':<22}{'Mean':>7}{'SD':>7}  95 % CI"]
    for group, scores in groups.items():
        n = len(next(iter(scores.values()), ()))
        if n < 2:
            lines.append(f"{group:<24}{n:>3}  too few subjects for a summary")
            continue
        for score, values in scores.items():
            found = summarize(values)
            lines.append(
                f"{group:<24}{found.n:>3}  {score:<22}{found.mean:>7.3f}{found.sd:>7.3f}  "
                f"{found.ci_low:.3f} to {found.ci_high:.3f}"
            )
    return lines


def tree_state(repo_root: str | os.PathLike[str]) -> TreeState:
    """Return the commit of the checkout at ``repo_root`` and whether anything differs from it,
    untracked files included. Call it before a run: what the run writes must not count.

    Raise ``RuntimeError`` when git can't tell: a record without a commit proves nothing.
    """
    return TreeState(
        _git(repo_root, "rev-parse", "HEAD"),
        bool(_git(repo_root, "status", "--porcelain")),
    )


def curve_rows(
    dataset: str,
    subject: str,
    scheme: str,
    model: str,
    configuration: str,
    curves: Mapping[str, TrialScores],
) -> list[dict[str, object]]:
    """Return one row per set of test trials and time since onset, by ``CURVE_COLUMNS``."""
    rows = []
    for group, curve in curves.items():
        for t, accuracy, trials in zip(
            curve.times_seconds, curve.balanced_accuracy, curve.n_trials, strict=True
        ):
            rows.append(
                {
                    "subject": subject,
                    "dataset": dataset,
                    "scheme": scheme,
                    "model": model,
                    "configuration": configuration,
                    "round": group,
                    "t_seconds": float(t),
                    "balanced_accuracy": float(accuracy),
                    "trials": int(trials),
                }
            )
    return rows


def settings_record(
    results: SweepResults,
    state: TreeState,
    constants: Mapping[str, object],
) -> dict[str, object]:
    """Return ``settings.json``'s content: the code, the dataset, every constant and the grid.

    ``constants`` are the launcher's own, such as the inclusion rule and who it kept.
    """
    return {
        **header(SETTINGS_FORMAT, SETTINGS_VERSION),
        "commit": state.commit,
        "dirty": state.dirty,
        "exploratory": state.dirty,
        "dataset": results.dataset,
        "regime": results.regime,
        "seed": results.seed,
        "times_seconds": [float(t) for t in results.times_seconds],
        "objective_seconds": list(OBJECTIVE_SECONDS),
        "calibration": {
            "longest_window_seconds": results.longest_window_seconds,
            "end_rule": results.calibration_end_rule,
            "ends_seconds": dict(results.calibration_ends_seconds),
        },
        "subjects": list(dict.fromkeys(score.subject for score in results.scores)),
        "replayed": [list(pair) for pair in results.replayed],
        "constants": _jsonable(constants),
        "configurations": [_configuration_record(item) for item in results.configurations],
    }


def write_record(
    folder: str | os.PathLike[str],
    results: SweepResults,
    state: TreeState,
    constants: Mapping[str, object],
) -> None:
    """Write a record's CSVs and ``settings.json`` to ``folder``; ``state`` is the tree before the
    run (``tree_state``). Raise ``FileExistsError`` before writing if ``folder`` holds any of them:
    a record is never overwritten by a later run.
    """
    folder = Path(folder)
    for name in (CURVES_FILE, SELECTED_FILE, SETTINGS_FILE):
        if (folder / name).exists():
            raise FileExistsError(f"{folder / name} exists; a record is never overwritten")
    folder.mkdir(parents=True, exist_ok=True)
    delays = {
        (item.scheme, item.model, item.id): item.setup.window.delay_seconds
        for item in results.configurations
    }
    write_json(folder / SETTINGS_FILE, settings_record(results, state, constants))
    _write_csv(
        folder / CURVES_FILE,
        CURVE_COLUMNS,
        (
            row
            for score in results.scores
            for row in curve_rows(
                results.dataset,
                score.subject,
                score.scheme,
                score.model,
                score.configuration,
                score.curves,
            )
        ),
    )
    _write_csv(
        folder / SELECTED_FILE,
        SELECTED_COLUMNS,
        (
            {
                **row,
                "objective_on_others": selection.objective_on_others,
                "delay_seconds": delays[selection.scheme, selection.model, selection.configuration],
            }
            for selection in results.selections
            for row in curve_rows(
                results.dataset,
                selection.subject,
                selection.scheme,
                selection.model,
                selection.configuration,
                selection.curves,
            )
        ),
    )


def _git(repo_root: str | os.PathLike[str], *arguments: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", os.fspath(repo_root), *arguments],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(f"git {arguments[0]} failed at {repo_root}: {error}") from error
    return done.stdout.strip()


def _write_csv(path: Path, columns: Sequence[str], rows: object) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _configuration_record(configuration: Configuration) -> dict[str, object]:
    setup = configuration.setup
    return {
        "id": configuration.id,
        "scheme": configuration.scheme,
        "model": configuration.model,
        "factory": getattr(configuration.factory, "__name__", repr(configuration.factory)),
        "parameters": _jsonable(configuration.parameters),
        "inner_grid": _jsonable(configuration.inner_grid),
        "classes": setup.classes.to_dict(),
        "preset": setup.preset.to_dict(),
        "baseline_rule": setup.baseline_rule.to_dict(),
        "processing_sample_rate_hz": setup.processing_sample_rate_hz,
        "window": setup.window.to_dict(),
        "tap": setup.tap,
        "measures": list(setup.measures),
        "features": list(setup.features),
    }


def _jsonable(value: object) -> object:
    """Return ``value`` as JSON can hold it; what it can't becomes its text, so nothing is lost."""
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return repr(value)
