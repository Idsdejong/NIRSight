"""Run-to-run experiment: how well a model fitted on a subject's first run classifies their second.

Per subject with two or more runs and per algorithm, a model is fitted on the whole first run
(``tools.training``) and tested in a headless session on the second (``evaluate``), so a score is
the per-second balanced accuracy the app shows. Models go to a temporary folder, so the dataset and
its model list stay as they are.

The subjects are grouped by signal quality. Their bad pairs are those the program flags in a run's
baseline, and the worse of the two runs counts. Each group gets the mean, the SD and the t-based
95 % confidence interval of the mean, per algorithm and per paired difference from the first
algorithm: subjects differ more than models, so models are compared within a subject.
"""

from __future__ import annotations

import math
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import stats

from fnirs_analyses.classify.model import save_model
from fnirs_analyses.formats.bids.paths import list_recordings, parse_name
from fnirs_analyses.session.snapshot import ModelStatus
from tools.training.evaluation import evaluate, report
from tools.training.training import EstimatorFactory, TrainingSetup, fit, recording_windows

CONFIDENCE = 0.95


@dataclass(frozen=True, slots=True)
class SubjectResult:
    """A subject's outcome.

    - ``subject``: the BIDS subject label.
    - ``bad_pairs``: the pairs flagged bad in the first and in the second run.
    - ``balanced_accuracy``: per algorithm, per second on the second run.
    """

    subject: str
    bad_pairs: tuple[int, int]
    balanced_accuracy: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class Summary:
    """``n`` values' mean, sample SD and t-based 95 % confidence interval of the mean."""

    n: int
    mean: float
    sd: float
    ci_low: float
    ci_high: float


def first_two_runs(dataset: str | os.PathLike[str]) -> dict[str, tuple[Path, Path]]:
    """Return each subject's two lowest-numbered runs by subject label; a subject with one run is
    left out."""
    runs: dict[str, list[tuple[int, Path]]] = {}
    for path in list_recordings(dataset):
        entities, _ = parse_name(path.name)
        runs.setdefault(entities["sub"], []).append((int(entities["run"]), path))
    first_two = {subject: sorted(found)[:2] for subject, found in runs.items() if len(found) >= 2}
    return {subject: (found[0][1], found[1][1]) for subject, found in first_two.items()}


def score_subject(
    subject: str,
    first: Path,
    second: Path,
    setup: TrainingSetup,
    algorithms: Mapping[str, EstimatorFactory],
    folder: str | os.PathLike[str],
    seed: int = 0,
) -> SubjectResult:
    """Return the outcome of models fitted on the run ``first`` and tested on the run ``second``.

    The models are saved in ``folder``, one per algorithm. Raise ``RuntimeError`` when a model
    gets no scores.
    """
    windows = recording_windows(first, setup)
    bad_in_second = len(recording_windows(second, setup).imputed)
    accuracy = {}
    for algorithm, factory in algorithms.items():
        name = f"sub-{subject}-{algorithm}"
        path = Path(folder) / f"{name}.json"
        save_model(path, fit([windows.used()], setup, name, algorithm, factory, seed))
        accuracy[algorithm] = _balanced_accuracy(evaluate(second, path))
    return SubjectResult(subject, (len(windows.imputed), bad_in_second), accuracy)


def run_to_run(
    dataset: str | os.PathLike[str],
    setup: TrainingSetup,
    algorithms: Mapping[str, EstimatorFactory],
    seed: int = 0,
) -> list[SubjectResult]:
    """Return the outcome of every subject of ``dataset`` with two or more runs, in subject order;
    raise ``ValueError`` when no subject has."""
    subjects = first_two_runs(dataset)
    if not subjects:
        raise ValueError(f"No subject in {dataset} has two or more runs")
    with tempfile.TemporaryDirectory() as folder:
        return [
            score_subject(subject, first, second, setup, algorithms, folder, seed)
            for subject, (first, second) in subjects.items()
        ]


def summarize(values: Sequence[float] | np.ndarray) -> Summary:
    """Return the summary of ``values``; raise ``ValueError`` with fewer than two."""
    array = np.asarray(values, dtype=np.float64)
    n = len(array)
    if n < 2:
        raise ValueError(f"A standard deviation needs two or more values; got {n}")
    mean = float(array.mean())
    sd = float(array.std(ddof=1))
    margin = float(stats.t.ppf(0.5 + CONFIDENCE / 2, n - 1)) * sd / math.sqrt(n)
    return Summary(n, mean, sd, mean - margin, mean + margin)


def split_by_quality(
    results: Sequence[SubjectResult], max_bad_pairs: int
) -> dict[str, list[SubjectResult]]:
    """Return the subjects with at most ``max_bad_pairs`` bad pairs in both runs, the others, and
    all of them, by a group name."""
    within = [result for result in results if max(result.bad_pairs) <= max_bad_pairs]
    others = [result for result in results if max(result.bad_pairs) > max_bad_pairs]
    return {
        f"At most {max_bad_pairs} bad pairs": within,
        f"More than {max_bad_pairs} bad pairs": others,
        "All subjects": list(results),
    }


def scores(results: Sequence[SubjectResult]) -> dict[str, np.ndarray]:
    """Return ``(n_subjects,)`` balanced accuracies per algorithm, then the paired differences of
    the other algorithms from the first."""
    names = list(results[0].balanced_accuracy)
    accuracy = {
        name: np.array([result.balanced_accuracy[name] for result in results]) for name in names
    }
    reference = names[0]
    differences = {
        f"{name} minus {reference}": accuracy[name] - accuracy[reference] for name in names[1:]
    }
    return {**accuracy, **differences}


def results_text(results: Sequence[SubjectResult], max_bad_pairs: int) -> str:
    """Return each subject's scores and each group's summaries as text lines."""
    groups = split_by_quality(results, max_bad_pairs)
    return "\n".join([*_subject_lines(results), "", *_group_lines(groups)])


def _balanced_accuracy(status: ModelStatus) -> float:
    if status.scores is None or status.scores.seconds.n_scored == 0:
        raise RuntimeError(f"The model got no scores:\n{report(status)}")
    return float(status.scores.seconds.balanced_accuracy)


def _subject_lines(results: Sequence[SubjectResult]) -> list[str]:
    names = list(results[0].balanced_accuracy)
    head = f"{'Subject':<9}{'Bad pairs, first and second run':<33}"
    lines = [head + "".join(f"{name:>9}" for name in names)]
    for result in results:
        first, second = result.bad_pairs
        accuracy = "".join(f"{result.balanced_accuracy[name]:>9.3f}" for name in names)
        lines.append(f"{result.subject:<9}{f'{first}, {second}':<33}{accuracy}")
    return lines


def _group_lines(groups: Mapping[str, Sequence[SubjectResult]]) -> list[str]:
    lines = [f"{'Group':<24}{'n':>3}  {'Score':<22}{'Mean':>7}{'SD':>7}  95 % CI"]
    for group, members in groups.items():
        if len(members) < 2:
            lines.append(f"{group:<24}{len(members):>3}  too few subjects for a summary")
            continue
        for score, values in scores(members).items():
            found = summarize(values)
            lines.append(
                f"{group:<24}{found.n:>3}  {score:<22}{found.mean:>7.3f}{found.sd:>7.3f}  "
                f"{found.ci_low:.3f} to {found.ci_high:.3f}"
            )
    return lines
