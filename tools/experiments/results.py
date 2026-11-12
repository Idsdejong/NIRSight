"""Results: an experiment's numbers as text and as files, so a paper's are never copied by hand.

A record's folder (``reports/experiments/data/<record>/``) holds:

- ``curves.csv``: every split under every configuration, long format, one row per set of test
  trials and time since onset. It grows with the grid, so git ignores it; ``settings.json`` and its
  commit are enough to regenerate it by rerunning.
- ``objectives.csv``: every split's objective under every configuration, one row each. It is small,
  so it is committed: it holds the development scores a choice was made on, and the test scores of
  the specification curve, without a rerun.
- ``chosen.csv``, when the launcher gives choices: per label scheme and pool (each model, and all of
  them), the configuration development selection chose, with its development objective, label
  delay and group delay. A development record's is the pre-registration of its test.
- ``selected.csv``, when the choices hold test scores: the chosen configurations' test curves, the
  numbers to report, with their pool, development objective and label delay.
- ``settings.json``: every constant, the dataset, the splits, the commit, whether the tree was dirty
  and how calibration ended. A dirty tree makes the record exploratory, whatever its plan said; the
  commit proves the plan came first.

``paper_numbers.py`` turns numbers from those CSVs into the paper's ``.tex``.

To add an output: a pure function of the results here, and its launcher calls it.
"""

from __future__ import annotations

import csv
import os
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.scoring import OBJECTIVE_SECONDS, selection_objective
from fnirs_analyses.core.json_files import header, write_json
from tools.experiments.selection import Choice, ConfigurationScore, ScoredObjective
from tools.experiments.splits import ALL_TRIALS
from tools.experiments.subject_statistics import summarize
from tools.experiments.sweep import Configuration, SweepResults

SETTINGS_FORMAT = "fnirs-analyses/experiment-settings"
SETTINGS_VERSION = 2
CURVES_FILE = "curves.csv"
OBJECTIVES_FILE = "objectives.csv"
CHOSEN_FILE = "chosen.csv"
SELECTED_FILE = "selected.csv"
SETTINGS_FILE = "settings.json"
RECORD_FILES = (CURVES_FILE, OBJECTIVES_FILE, CHOSEN_FILE, SELECTED_FILE, SETTINGS_FILE)
SCORE_COLUMNS = ("subject", "split", "dataset", "scheme", "model", "configuration")
CURVE_COLUMNS = (*SCORE_COLUMNS, "round", "t_seconds", "balanced_accuracy", "trials")
OBJECTIVE_COLUMNS = (*SCORE_COLUMNS, "objective")
CHOSEN_COLUMNS = (
    "scheme",
    "pool",
    "model",
    "configuration",
    "objective_on_dev",
    "delay_seconds",
    "group_delay_seconds",
)
SELECTED_COLUMNS = (*CURVE_COLUMNS, "pool", "objective_on_dev", "delay_seconds")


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


def curve_rows(dataset: str, score: ConfigurationScore) -> list[dict[str, object]]:
    """Return one row per set of test trials and time since onset, by ``CURVE_COLUMNS``."""
    rows = []
    for group, curve in score.curves.items():
        for t, accuracy, trials in zip(
            curve.times_seconds, curve.balanced_accuracy, curve.n_trials, strict=True
        ):
            rows.append(
                {
                    **_score_row(dataset, score),
                    "round": group,
                    "t_seconds": float(t),
                    "balanced_accuracy": float(accuracy),
                    "trials": int(trials),
                }
            )
    return rows


def objective_rows(
    dataset: str,
    scores: Sequence[ConfigurationScore],
    seconds: tuple[float, float] = OBJECTIVE_SECONDS,
) -> list[dict[str, object]]:
    """Return one row per score, by ``OBJECTIVE_COLUMNS``: its objective over all its test
    trials, NaN when a time within ``seconds`` has none."""
    return [
        {
            **_score_row(dataset, score),
            "objective": selection_objective(score.curves[ALL_TRIALS], seconds),
        }
        for score in scores
    ]


def chosen_rows(
    choices: Sequence[Choice],
    configurations: Sequence[Configuration],
    group_delays: Mapping[str, float | None] | None = None,
) -> list[dict[str, object]]:
    """Return one row per choice, by ``CHOSEN_COLUMNS``. ``group_delays`` holds each
    configuration's filter delay by name; one that isn't known is empty."""
    found = _configurations(configurations)
    rows = []
    for choice in choices:
        configuration = found[choice.scheme, choice.model, choice.configuration]
        delay = (group_delays or {}).get(configuration.name)
        rows.append(
            {
                "scheme": choice.scheme,
                "pool": choice.pool,
                "model": choice.model,
                "configuration": choice.configuration,
                "objective_on_dev": choice.objective_on_dev,
                "delay_seconds": configuration.setup.window.delay_seconds,
                "group_delay_seconds": "" if delay is None else delay,
            }
        )
    return rows


def settings_record(
    results: SweepResults,
    state: TreeState,
    constants: Mapping[str, object],
    *,
    exploratory: bool = False,
    group_delays: Mapping[str, float | None] | None = None,
) -> dict[str, object]:
    """Return ``settings.json``'s content: the code, the dataset, the splits, every constant and
    the grid.

    ``constants`` are the launcher's own, such as the inclusion rule and who it kept.
    ``exploratory`` marks a record that is exploratory by plan; a dirty tree makes it so anyway.
    ``group_delays`` holds each configuration's filter delay by name, None when unknown.
    """
    return {
        **header(SETTINGS_FORMAT, SETTINGS_VERSION),
        "commit": state.commit,
        "dirty": state.dirty,
        "exploratory": state.dirty or exploratory,
        "dataset": results.dataset,
        "regime": results.regime,
        "seed": results.seed,
        "times_seconds": [float(t) for t in results.times_seconds],
        "objective_seconds": list(OBJECTIVE_SECONDS),
        "calibration": {
            "longest_window_seconds": results.longest_window_seconds,
            "end_rule": results.calibration_end_rule,
        },
        "subjects": list(dict.fromkeys(split.subject for split in results.splits)),
        "splits": [
            {
                "subject": split.subject,
                "name": split.name,
                "train": split.train.path.name,
                "train_until_seconds": split.train.until_seconds,
                "test": split.test.name,
            }
            for split in results.splits
        ],
        "replayed": [list(triple) for triple in results.replayed],
        "constants": _jsonable(constants),
        "configurations": [
            configuration_record(item, (group_delays or {}).get(item.name))
            for item in results.configurations
        ],
    }


def write_record(
    folder: str | os.PathLike[str],
    results: SweepResults,
    state: TreeState,
    constants: Mapping[str, object],
    choices: Sequence[Choice] = (),
    *,
    exploratory: bool = False,
    group_delays: Mapping[str, float | None] | None = None,
) -> None:
    """Write a record's files to ``folder``: ``state`` is the tree before the run
    (``tree_state``), ``choices`` development selection's (``chosen.csv``, and ``selected.csv``
    when they hold test scores). Raise ``FileExistsError`` before writing if ``folder`` holds any
    record file: a record is never overwritten by a later run.
    """
    folder = Path(folder)
    for name in RECORD_FILES:
        if (folder / name).exists():
            raise FileExistsError(f"{folder / name} exists; a record is never overwritten")
    folder.mkdir(parents=True, exist_ok=True)
    write_json(
        folder / SETTINGS_FILE,
        settings_record(
            results, state, constants, exploratory=exploratory, group_delays=group_delays
        ),
    )
    _write_csv(
        folder / CURVES_FILE,
        CURVE_COLUMNS,
        (row for score in results.scores for row in curve_rows(results.dataset, score)),
    )
    _write_csv(
        folder / OBJECTIVES_FILE,
        OBJECTIVE_COLUMNS,
        objective_rows(results.dataset, results.scores),
    )
    if not choices:
        return
    _write_csv(
        folder / CHOSEN_FILE,
        CHOSEN_COLUMNS,
        chosen_rows(choices, results.configurations, group_delays),
    )
    if not any(choice.test for choice in choices):
        return
    found = _configurations(results.configurations)
    _write_csv(
        folder / SELECTED_FILE,
        SELECTED_COLUMNS,
        (
            {
                **row,
                "pool": choice.pool,
                "objective_on_dev": choice.objective_on_dev,
                "delay_seconds": found[
                    choice.scheme, choice.model, choice.configuration
                ].setup.window.delay_seconds,
            }
            for choice in choices
            for score in choice.test
            for row in curve_rows(results.dataset, score)
        ),
    )


def read_objectives(folder: str | os.PathLike[str]) -> list[ScoredObjective]:
    """Return a record's ``objectives.csv``, a row each, in its order."""
    return [
        ScoredObjective(
            row["subject"],
            row["split"],
            row["scheme"],
            row["model"],
            row["configuration"],
            float(row["objective"]),
        )
        for row in _read_csv(Path(folder) / OBJECTIVES_FILE)
    ]


def read_chosen(folder: str | os.PathLike[str]) -> list[Choice]:
    """Return a record's ``chosen.csv`` as choices without test scores, in its order."""
    return [
        Choice(
            row["scheme"],
            row["pool"],
            row["model"],
            row["configuration"],
            float(row["objective_on_dev"]),
        )
        for row in _read_csv(Path(folder) / CHOSEN_FILE)
    ]


def factory_name(factory: object) -> str:
    """Return a factory's name for a record: its ``describe()``, else its ``__name__``."""
    describe = getattr(factory, "describe", None)
    if callable(describe):
        return str(describe())
    return getattr(factory, "__name__", repr(factory))


def _score_row(dataset: str, score: ConfigurationScore) -> dict[str, object]:
    return {
        "subject": score.subject,
        "split": score.split,
        "dataset": dataset,
        "scheme": score.scheme,
        "model": score.model,
        "configuration": score.configuration,
    }


def _configurations(
    configurations: Iterable[Configuration],
) -> dict[tuple[str, str, str], Configuration]:
    return {(item.scheme, item.model, item.id): item for item in configurations}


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


def _read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def _write_csv(path: Path, columns: Sequence[str], rows: Iterable[Mapping[str, object]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def configuration_record(
    configuration: Configuration, group_delay_seconds: float | None
) -> dict[str, object]:
    setup = configuration.setup
    return {
        "id": configuration.id,
        "scheme": configuration.scheme,
        "model": configuration.model,
        "values": _jsonable(configuration.values),
        "factory": factory_name(configuration.factory),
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
        "thresholds": None if setup.thresholds is None else setup.thresholds.to_dict(),
        "group_delay_seconds": group_delay_seconds,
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
