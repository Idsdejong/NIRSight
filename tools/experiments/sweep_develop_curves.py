"""A sweep record's overall choice and the program's default, scored again on every development
split, for their development curves: the record keeps only their objectives.

    uv run --extra riemann python -m tools.experiments.sweep_develop_curves \\
        --record reports/experiments/data/rq4-sweep-finger-tapping --n-jobs 8

Git doesn't keep a development record's ``curves.csv``, so its values at t = 3 and 6 s are gone.
This scores the two configurations with the sweep's own code and the development record's
settings: its dataset and grid, splits cut for the whole grid's longest window (so the same trials
are graded), its seed and its replays. It refuses to write unless both configurations' objectives
equal the record's ``develop/objectives.csv`` exactly, split by split.

Writes ``<record>/develop-curves-two/``: ``settings.json``, ``objectives.csv`` and
``curves-two.csv`` (the curves; a file named ``curves.csv`` isn't kept by git).
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from fnirs_analyses.core.json_files import write_json
from tools.experiments import sweep_dataset
from tools.experiments.results import (
    CURVE_COLUMNS,
    OBJECTIVE_COLUMNS,
    OBJECTIVES_FILE,
    SETTINGS_FILE,
    configuration_record,
    curve_rows,
    objective_rows,
    read_chosen,
    settings_record,
    tree_state,
)
from tools.experiments.sweep import Configuration, longest_window_seconds, sweep

DEVELOP_FOLDER = "develop"
OUT_FOLDER = "develop-curves-two"
CURVES_TWO_FILE = "curves-two.csv"
OVERALL = "overall"
KEY = ("subject", "split", "scheme", "model", "configuration")


def two_configurations(
    settings: Mapping[str, object],
    chosen_overall: tuple[str, str],
    configurations: Sequence[Configuration],
) -> list[Configuration]:
    """Return the overall choice ``(model, id)`` and the program's default (the record's first
    configuration), once each, from the grid's ``configurations``.

    Raise ``ValueError`` when either isn't the one the record holds: the grid changed since.
    """
    recorded = {(item["model"], item["id"]): item for item in settings["configurations"]}
    first = settings["configurations"][0]
    keys = list(dict.fromkeys([chosen_overall, (first["model"], first["id"])]))
    found = {(item.model, item.id): item for item in configurations}
    picked = []
    for key in keys:
        if key not in found:
            raise ValueError(f"{key} isn't in the grid; the grid changed since the record")
        expected = json.loads(json.dumps(configuration_record(found[key], None)))
        if expected != {**recorded[key], "group_delay_seconds": None}:
            raise ValueError(f"{key} isn't the record's configuration; the grid changed")
        picked.append(found[key])
    return picked


def check_reproduces(
    rows: Sequence[Mapping[str, object]], committed: Sequence[Mapping[str, str]]
) -> None:
    """Raise ``ValueError`` unless ``rows`` (``objective_rows``) hold exactly the committed
    objectives of their configurations, split by split, with none missing."""
    configurations = {(row["model"], row["configuration"]) for row in rows}
    wanted = {
        tuple(row[column] for column in KEY): float(row["objective"])
        for row in committed
        if (row["model"], row["configuration"]) in configurations
    }
    found = {tuple(str(row[column]) for column in KEY): float(row["objective"]) for row in rows}
    if set(found) != set(wanted):
        raise ValueError(
            f"The scores cover {len(found)} splits, the record {len(wanted)}; they must match"
        )
    differ = [key for key, value in found.items() if value != wanted[key]]
    if differ:
        raise ValueError(f"{len(differ)} objectives differ from the record, such as {differ[0]}")


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the two configurations on the development splits and write them, if they reproduce."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--n-jobs", type=int, default=sweep_dataset.N_JOBS)
    parsed = parser.parse_args(arguments)
    develop = parsed.record / DEVELOP_FOLDER
    out = parsed.record / OUT_FOLDER
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} isn't empty; a record is never overwritten")
    state = tree_state(sweep_dataset.REPO_ROOT)  # before the run: what it writes must not count
    settings = json.loads((develop / SETTINGS_FILE).read_text(encoding="utf-8"))
    dataset = sweep_dataset.DATASETS[settings["dataset"]]
    grid_name = settings["constants"]["grid"]
    grid = [
        item
        for grid in sweep_dataset.grids(dataset)
        for item in sweep_dataset.GRIDS[grid_name](grid)
    ]
    (overall,) = [item for item in read_chosen(develop) if item.pool == OVERALL]
    configurations = two_configurations(settings, (overall.model, overall.configuration), grid)
    longest = longest_window_seconds(grid)  # the whole grid's, as the record's splits were cut
    splits = sweep_dataset.stage_splits(dataset, sweep_dataset.DEVELOP, longest)
    if [[item.subject, item.name] for item in splits] != [
        [item["subject"], item["name"]] for item in settings["splits"]
    ]:
        raise ValueError("The development splits aren't the record's")
    print(
        f"{dataset.name}: {len(configurations)} configurations on {len(splits)} development splits",
        flush=True,
    )
    results = sweep(
        splits,
        configurations,
        seed=settings["seed"],
        replays=settings["constants"]["replays"],
        n_jobs=parsed.n_jobs,
    )
    objectives = objective_rows(results.dataset, results.scores)
    with open(develop / OBJECTIVES_FILE, newline="", encoding="utf-8") as file:
        check_reproduces(objectives, list(csv.DictReader(file)))
    constants = {
        "stage": sweep_dataset.DEVELOP,
        "grid": grid_name,
        "development": develop.resolve().relative_to(sweep_dataset.REPO_ROOT.resolve()).as_posix(),
        "configurations": "the overall choice and the program's default",
        "longest_window_seconds_of_the_grid": longest,
        "reproduces_objectives": True,
    }
    delays = sweep_dataset.group_delays(configurations, splits[0].train.path)
    out.mkdir(parents=True, exist_ok=True)
    write_json(
        out / SETTINGS_FILE,
        settings_record(results, state, constants, exploratory=True, group_delays=delays),
    )
    _write_csv(out / OBJECTIVES_FILE, OBJECTIVE_COLUMNS, objectives)
    _write_csv(
        out / CURVES_TWO_FILE,
        CURVE_COLUMNS,
        [row for score in results.scores for row in curve_rows(results.dataset, score)],
    )
    print(f"Replayed in a session, identical: {len(results.replayed)}")
    print(f"The {len(objectives)} objectives equal {develop / OBJECTIVES_FILE}; written to {out}")
    return 0


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, object]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
