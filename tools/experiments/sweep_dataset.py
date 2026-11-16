"""The sweep's launcher: a dataset's development or test splits under a named grid, into a record.

    uv run python -m tools.experiments.sweep_dataset --dataset finger-tapping-2025 \\
        --stage develop --grid screen --out reports/experiments/data/<record>

- ``--stage develop``: every development split under the grid. Development selection chooses per
  model and across models (``selection.py``), with each configuration's total delay for its
  tie-breaker, and the record's ``chosen.csv`` holds the choice.
  Development records are exploratory: look at them, change the grid and rerun as often as needed.
- ``--stage test --development <record>``: the test splits, scored once, after the development
  record is committed. It refuses a dirty tree, an uncommitted development record, one of another
  dataset or grid, and one whose ``objectives.csv`` doesn't give its ``chosen.csv``. Every
  configuration of the grid is scored, for the specification curve; ``selected.csv`` holds the
  chosen ones, the numbers to report.
- ``--dry-run``: times one split under the first configuration and estimates the whole stage;
  it writes nothing.

Before a stage runs, ``check_graded_trials`` scores the first subject's splits under every window
length and label delay of the grid and refuses the run unless they grade the same trials, which
selection would otherwise find only after hours. The sweep prints its progress per subject. When
selection refuses the scores at the end, they are still written, with no choice, and the run fails.

Each dataset is one ``SweepDataset``: its BIDS folder, its label schemes, how a subject's
development and test splits are cut from its runs, and which runs the inclusion rule reads.
Inclusion decides only what is reported, never who informs the choice. Every development split is
checked to share no data with a test split (``check_no_leak``). The policy and its reasons are in
``reports/sweep-plan.md``.
"""

from __future__ import annotations

import argparse
import itertools
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.scoring import selection_objective
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.session.dataset import prepare_recording
from tools.datasets.finger_tapping import L1, TAPS_PER_GROUP, LabelScheme
from tools.experiments.grid import BASE, MODELS, SPACE, Grid, Value, group_delay_seconds
from tools.experiments.results import (
    CHOSEN_FILE,
    OBJECTIVES_FILE,
    SETTINGS_FILE,
    configuration_record,
    read_chosen,
    read_objectives,
    tree_state,
    write_record,
)
from tools.experiments.selection import (
    Choice,
    check_same_trials,
    choose,
    development_selection,
    objectives_of,
    total_delay_seconds,
    with_test_scores,
)
from tools.experiments.splits import ALL_TRIALS, Split, between_runs_split, run_number
from tools.experiments.subject_statistics import summarize
from tools.experiments.subjects import (
    MAX_BAD_PAIRS,
    SubjectInclusion,
    apply_inclusion,
    included_subjects,
    subject_runs,
)
from tools.experiments.sweep import (
    Configuration,
    SweepResults,
    longest_window_seconds,
    sweep,
)
from tools.experiments.sweep_estimate import dry_run
from tools.training.training import TrainingSetup

REPO_ROOT = Path(__file__).resolve().parents[2]
BIDS = REPO_ROOT / "data" / "bids"
DEVELOP = "develop"
TEST = "test"

SplitMaker = Callable[[str, Mapping[str, Path], float], list[Split]]


@dataclass(frozen=True, slots=True)
class SweepDataset:
    """A dataset of the sweep.

    - ``name``, ``path``: its folder name and its BIDS folder.
    - ``schemes``: the label schemes it can test.
    - ``develop``, ``test``: a subject's splits of each stage, from ``(subject, its runs by number
      ("1": path), W_max)``; none when the subject has too few runs.
    - ``inclusion_runs``: the runs the inclusion rule reads, by number: the reported test's.
    - ``included``: the subjects the rule must give, a guard against data or settings changing
      without notice; None to skip it.
    - ``rest``: the class, in every scheme, whose windows spatial PCA is fitted on; None: every
      window.
    """

    name: str
    path: Path
    schemes: tuple[LabelScheme, ...]
    develop: SplitMaker
    test: SplitMaker
    inclusion_runs: tuple[str, ...]
    included: tuple[str, ...] | None = None
    rest: str | None = None


def _finger_tapping_develop(subject: str, runs: Mapping[str, Path], longest: float) -> list[Split]:
    if not {"1", "3"} <= set(runs):
        return []
    return [
        between_runs_split(subject, runs["1"], runs["3"], TAPS_PER_GROUP, longest),
        between_runs_split(subject, runs["3"], runs["1"], TAPS_PER_GROUP, longest),
    ]


def _finger_tapping_test(subject: str, runs: Mapping[str, Path], longest: float) -> list[Split]:
    if not {"1", "2"} <= set(runs):
        return []
    return [between_runs_split(subject, runs["1"], runs["2"], TAPS_PER_GROUP, longest)]


# EDIT THESE CONSTANTS
DATASETS = {
    # Every choice on run 3: train run 1 → score run 3, and back, for the 16 with three runs. The
    # test: train run 1 → score run 2 for all 22 with two, the run-to-run split. Every run has the
    # same finger order, so only rest vs tapping.
    "finger-tapping-2025": SweepDataset(
        "finger-tapping-2025",
        BIDS / "finger-tapping-2025",
        (L1,),
        _finger_tapping_develop,
        _finger_tapping_test,
        ("1", "2"),
        ("01", "05", "06", "09", "11", "20"),
        rest="rest",
    ),
    # Sport2, once its markers are explained (reports/paper-structure.md#decisions): one run of
    # five rounds. Develop on rounds 1–2 → round 3 of all 20 (within_run_split then needs a last
    # test group, so rounds 4–5 aren't scored), test on rounds 1–3 → rounds 4–5, inclusion on run 1.
    # The own recording: develop on session 1 → 2, test on sessions 1–2 → session 3.
}
SCREEN_SAMPLE = 100  # random points per model on top of the one-factor-at-a-time ones
GRID_SEED = 0
# The refine round's factorial around each model's base point: the two axes that moved the screen's
# objective most, each alone (reports/sweep-plan.md#search-procedure).
REFINE: dict[str, tuple[Value, ...]] = {
    "high_pass": (0.01, 0.02),
    "window_seconds": SPACE["window_seconds"],
}


def refined(grid: Grid) -> list[Configuration]:
    """Return the screen grid's configurations, unchanged and in order, then each model's points of
    the ``REFINE`` factorial around its base point that the screen doesn't already hold."""
    screen = grid.configurations(random_per_model=SCREEN_SAMPLE, seed=GRID_SEED)
    seen = {(item.model, item.id) for item in screen}
    added = []
    for model in grid.models:
        for values in itertools.product(*REFINE.values()):
            point = grid.normalise(
                model, {**grid.base_of(model), **dict(zip(REFINE, values, strict=True))}
            )
            if point is None:
                continue
            configuration = grid.configuration(model, point)
            if (model.name, configuration.id) not in seen:
                seen.add((model.name, configuration.id))
                added.append(configuration)
    return [*screen, *added]


GRIDS: dict[str, Callable[[Grid], list[Configuration]]] = {
    # Each model at the program's defaults.
    "default": lambda grid: grid.configurations(one_at_a_time=False),
    "one-at-a-time": lambda grid: grid.configurations(),
    "screen": lambda grid: grid.configurations(random_per_model=SCREEN_SAMPLE, seed=GRID_SEED),
    "refine": refined,
}
SEED = 0
REPLAYS = 5
N_JOBS = 4
TOP = 10  # development configurations printed


def grids(dataset: SweepDataset) -> list[Grid]:
    """Return a grid per label scheme: the sweep plan's space on the dataset's setup."""
    n_pairs = pair_count(next(iter(subject_runs(dataset.path).values()))[0])
    return [
        Grid(
            scheme.name,
            TrainingSetup.from_dataset(dataset.path, scheme.classes),
            SPACE,
            BASE,
            MODELS,
            n_pairs,
            dataset.rest,
        )
        for scheme in dataset.schemes
    ]


def pair_count(path: Path) -> int:
    """Return the source–detector pairs of the recording at ``path``."""
    return len({channel.pair for channel in prepare_recording(path).recording.channels})


def stage_splits(dataset: SweepDataset, stage: str, longest: float) -> list[Split]:
    """Return every subject's splits of ``stage``, in subject order."""
    maker = dataset.develop if stage == DEVELOP else dataset.test
    found = []
    for subject, paths in subject_runs(dataset.path).items():
        found += maker(subject, {run_number(path): path for path in paths}, longest)
    return found


def inclusion(dataset: SweepDataset) -> list[SubjectInclusion]:
    """Return the rule's finding for every subject with the inclusion runs; raise ``ValueError``
    when it doesn't include the dataset's ``included``."""
    runs = {}
    for subject, paths in subject_runs(dataset.path).items():
        by_number = {run_number(path): path for path in paths}
        if set(dataset.inclusion_runs) <= set(by_number):
            runs[subject] = [by_number[number] for number in dataset.inclusion_runs]
    found = apply_inclusion(runs)
    kept = [item.subject for item in included_subjects(found)]
    if dataset.included is not None and kept != list(dataset.included):
        raise ValueError(
            f"{dataset.name}: the inclusion rule keeps {kept}, not {list(dataset.included)}; the "
            "data or the signal settings changed"
        )
    return found


def check_no_leak(develop: Sequence[Split], test: Sequence[Split]) -> None:
    """Raise ``ValueError`` when a development split trains on or scores what a test split of its
    subject scores: all of the test recording between runs, or its part from the first test trial
    on within a run."""
    for chosen in develop:
        for tested in test:
            if chosen.subject != tested.subject:
                continue
            start = tested.test_start_seconds
            name = f"{chosen.subject}: development split {chosen.name} and test split {tested.name}"
            if chosen.train.path == tested.test and (
                start is None
                or chosen.train.until_seconds is None
                or chosen.train.until_seconds > start
            ):
                raise ValueError(f"{name}: development trains on the test data")
            if chosen.test == tested.test and (
                start is None
                or any(marker.time >= start for marker in chosen.test_trials[ALL_TRIALS])
            ):
                raise ValueError(f"{name}: development scores the test data")


def graded_trial_checks(
    dataset: SweepDataset, configurations: Sequence[Configuration]
) -> list[Configuration]:
    """Return, per label scheme, the first model at its base point under each window length and
    label delay of ``configurations``: which trials a configuration grades depends only on its
    windows, so these grade what the whole grid does."""
    found: dict[str, Configuration] = {}
    for grid in grids(dataset):
        model = grid.models[0]
        base = grid.base_of(model)
        windows = sorted(
            {
                (item.values["window_seconds"], item.values["delay_seconds"])
                for item in configurations
                if item.scheme == grid.scheme
            }
        )
        for window, delay in windows:
            point = grid.normalise(model, {**base, "window_seconds": window, "delay_seconds": delay})
            configuration = grid.configuration(model, point)
            found.setdefault(configuration.name, configuration)
    return list(found.values())


def check_graded_trials(
    dataset: SweepDataset,
    configurations: Sequence[Configuration],
    splits: Sequence[Split],
) -> None:
    """Raise ``ValueError`` unless every window length and label delay of the grid grades the
    same trials on the first subject's splits, before hours of sweep: selection checks this only
    once every configuration is scored. Its scores are thrown away; only the trials are compared.
    """
    first = [split for split in splits if split.subject == splits[0].subject]
    checks = graded_trial_checks(dataset, configurations)
    print(
        f"Checking that {len(checks)} window lengths and delays grade the same trials on "
        f"sub-{first[0].subject}",
        flush=True,
    )
    results = sweep(first, checks, seed=SEED, replays=1)  # one subject: one job
    check_same_trials(results.scores)


def group_delays(configurations: Sequence[Configuration], path: Path) -> dict[str, float | None]:
    """Return each configuration's filter delay at 0.1 Hz, for the input of the recording at
    ``path``; None when it isn't known."""
    contexts: dict[tuple[object, ...], PipelineContext] = {}
    delays = {}
    for configuration in configurations:
        setup = configuration.setup
        key = (setup.baseline_rule, setup.processing_sample_rate_hz)
        if key not in contexts:
            prepared = prepare_recording(path, setup.baseline_rule)
            contexts[key] = PipelineContext.of(
                prepared.recording, prepared.baseline, setup.processing_sample_rate_hz
            )
        delays[configuration.name] = group_delay_seconds(setup.preset, contexts[key])
    return delays


def total_delays(
    configurations: Sequence[Configuration], group_delays: Mapping[str, float | None]
) -> dict[tuple[str, str, str], float | None]:
    """Return each configuration's total delay by ``(scheme, model, id)``, the key selection's
    tie-breaker reads: its group delay (``group_delays``, by name) plus half its window."""
    return {
        (item.scheme, item.model, item.id): total_delay_seconds(
            group_delays[item.name], item.setup.window.window_seconds
        )
        for item in configurations
    }


def check_development_record(
    folder: Path, dataset: SweepDataset, grid_name: str, configurations: Sequence[Configuration]
) -> list[Choice]:
    """Return the committed choice of the development record in ``folder``.

    Raise ``ValueError`` when its files aren't committed, when it is of another stage, dataset or
    grid, or when its ``objectives.csv`` doesn't give its ``chosen.csv``.
    """
    for name in (SETTINGS_FILE, OBJECTIVES_FILE, CHOSEN_FILE):
        if not _git("ls-files", str(folder / name)):
            raise ValueError(
                f"{folder / name} isn't committed; commit the development record first"
            )
    settings = json.loads((folder / SETTINGS_FILE).read_text(encoding="utf-8"))
    constants = settings["constants"]
    found = (settings["dataset"], constants.get("stage"), constants.get("grid"))
    if found != (dataset.name, DEVELOP, grid_name):
        raise ValueError(
            f"{folder} is a {found[1]} record of {found[0]} under grid {found[2]}; the test needs "
            f"a {DEVELOP} record of {dataset.name} under grid {grid_name}"
        )
    expected = [configuration_record(item, None) for item in configurations]
    recorded = [{**item, "group_delay_seconds": None} for item in settings["configurations"]]
    if recorded != json.loads(json.dumps(expected)):
        raise ValueError(f"{folder}'s configurations aren't this grid's; the grid changed")
    chosen = read_chosen(folder)
    delays = {
        (item["scheme"], item["model"], item["id"]): total_delay_seconds(
            item["group_delay_seconds"], item["window"]["window_seconds"]
        )
        for item in settings["configurations"]
    }
    again = choose(objectives_of(read_objectives(folder)), delays)
    if [_choice_key(item) for item in again] != [_choice_key(item) for item in chosen]:
        raise ValueError(f"{folder}'s {OBJECTIVES_FILE} doesn't give its {CHOSEN_FILE}")
    return chosen


def development_lines(choices: Sequence[Choice], results: SweepResults) -> list[str]:
    """Return the choices, then the best configurations, by mean development objective."""
    objectives = {}
    for score in results.scores:
        key = (score.scheme, score.model, score.configuration)
        objectives.setdefault(key, {}).setdefault(score.subject, []).append(
            selection_objective(score.curves[ALL_TRIALS])
        )
    means = {
        key: float(np.mean([np.mean(values) for values in subjects.values()]))
        for key, subjects in objectives.items()
    }
    lines = ["Chosen on development (mean objective over subjects, each over its splits):"]
    lines += [
        f"  {item.scheme} {item.pool:<10} {item.model:<10} {item.configuration}  "
        f"{item.objective_on_dev:.3f}"
        for item in choices
    ]
    lines.append(f"Best {TOP} on development:")
    for (scheme, model, configuration), mean in sorted(means.items(), key=lambda item: -item[1])[
        :TOP
    ]:
        lines.append(f"  {scheme} {model:<10} {configuration}  {mean:.3f}")
    return lines


def test_lines(choices: Sequence[Choice], included: Sequence[str]) -> list[str]:
    """Return each choice's test objective over the included subjects and over all of them."""
    lines = ["Test (mean objective, t-based 95 % CI):"]
    for choice in choices:
        values = {
            score.subject: selection_objective(score.curves[ALL_TRIALS]) for score in choice.test
        }
        parts = []
        for label, subjects in (("included", included), ("all", list(values))):
            found = [values[subject] for subject in subjects if subject in values]
            if len(found) >= 2:
                summary = summarize(found)
                parts.append(
                    f"{label} ({summary.n}) {summary.mean:.3f} "
                    f"({summary.ci_low:.3f}–{summary.ci_high:.3f})"
                )
        lines.append(f"  {choice.scheme} {choice.pool:<10} {choice.model:<10} " + "; ".join(parts))
    return lines


def main(arguments: Sequence[str] | None = None) -> int:
    """Run one stage of the sweep on one dataset and write its record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", required=True, choices=sorted(DATASETS))
    parser.add_argument("--stage", required=True, choices=(DEVELOP, TEST))
    parser.add_argument("--grid", required=True, choices=sorted(GRIDS))
    parser.add_argument("--out", type=Path, help="the record's folder; required unless --dry-run")
    parser.add_argument("--development", type=Path, help="the committed development record")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--n-jobs", type=int, default=N_JOBS)
    parsed = parser.parse_args(arguments)
    if parsed.out is None and not parsed.dry_run:
        parser.error("--out is required unless --dry-run")
    if parsed.stage == TEST and parsed.development is None:
        parser.error("the test stage needs --development, the committed development record")
    dataset = DATASETS[parsed.dataset]
    state = tree_state(REPO_ROOT)  # before the run: what it writes must not count
    configurations = [item for grid in grids(dataset) for item in GRIDS[parsed.grid](grid)]
    longest = longest_window_seconds(configurations)
    develop = stage_splits(dataset, DEVELOP, longest)
    test = stage_splits(dataset, TEST, longest)
    check_no_leak(develop, test)
    splits = develop if parsed.stage == DEVELOP else test
    print(
        f"{dataset.name}, {parsed.stage}: {len({item.subject for item in splits})} subjects, "
        f"{len(splits)} splits, {len(configurations)} configurations"
    )
    if parsed.dry_run:
        found = dry_run(splits, configurations, seed=SEED, replays=REPLAYS, n_jobs=parsed.n_jobs)
        print(found.text())
        return 0
    chosen: list[Choice] = []
    if parsed.stage == TEST:
        if state.dirty:
            raise SystemExit("The test runs once, from a clean tree; commit or stash first")
        chosen = check_development_record(parsed.development, dataset, parsed.grid, configurations)
    inclusions = inclusion(dataset)
    included = [item.subject for item in included_subjects(inclusions)]
    check_graded_trials(dataset, configurations, splits)
    results = sweep(
        splits, configurations, seed=SEED, replays=REPLAYS, n_jobs=parsed.n_jobs, progress=True
    )
    constants: dict[str, object] = {
        "stage": parsed.stage,
        "grid": parsed.grid,
        "grids": [grid.record() for grid in grids(dataset)],
        "inclusion": {
            "max_bad_pairs": MAX_BAD_PAIRS,
            "runs": list(dataset.inclusion_runs),
            "bad_pairs": {item.subject: list(item.bad_pairs) for item in inclusions},
            "included": included,
        },
        "replays": REPLAYS,
    }
    if parsed.stage == TEST:
        constants["development"] = {
            "record": parsed.development.resolve().relative_to(REPO_ROOT.resolve()).as_posix(),
            "chosen_commit": _git("log", "-1", "--format=%H", "--", str(parsed.development)),
        }
    delays = group_delays(configurations, splits[0].train.path)
    try:
        if parsed.stage == DEVELOP:
            choices = development_selection(
                results.scores, delays=total_delays(configurations, delays)
            )
        else:
            check_same_trials(results.scores)
            choices = with_test_scores(chosen, results.scores)
    except ValueError:
        # Keep hours of scores: the record without a choice, marked exploratory.
        write_record(parsed.out, results, state, constants, exploratory=True, group_delays=delays)
        print(f"Selection refused; the scores are in {parsed.out}, with no choice", flush=True)
        raise
    write_record(
        parsed.out,
        results,
        state,
        constants,
        choices,
        exploratory=parsed.stage == DEVELOP,
        group_delays=delays,
    )
    print(f"Replayed in a session, identical: {len(results.replayed)}")
    if parsed.stage == DEVELOP:
        print("\n".join(development_lines(choices, results)))
    else:
        print("\n".join(test_lines(choices, included)))
    print(f"Written to {parsed.out}")
    return 0


def _choice_key(choice: Choice) -> tuple[object, ...]:
    return (choice.scheme, choice.pool, choice.model, choice.configuration, choice.objective_on_dev)


def _git(*arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(REPO_ROOT), *arguments], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


if __name__ == "__main__":
    raise SystemExit(main())
