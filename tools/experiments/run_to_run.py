"""Run-to-run experiment: how well a model fitted on a subject's first run classifies their second.

Per subject with two or more runs and per algorithm, a model is fitted on the whole first run and
tested in a headless session on the second, so a score is what the app shows: the trial-locked
balanced accuracy, its mean over t = 1–10 s and its values at set times since onset. The scoring
path gives the same predictions on every run (``check_against_session``). Models go to a temporary
folder, so the dataset and its model list stay as they are.

The subjects are grouped by signal quality: the program's baseline flags, with the worse of the two
runs counting. Subject enumeration, scoring, statistics and text come from the shared modules; this
module holds what is particular to this experiment.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.scoring import TrialScores, selection_objective
from fnirs_analyses.session.dataset import prepare_recording
from fnirs_analyses.session.snapshot import ModelStatus
from tools.experiments.batch_scoring import check_against_session, held_out_predictions, replay
from tools.experiments.results import group_lines
from tools.experiments.subject_statistics import with_differences
from tools.experiments.subjects import bad_pair_count, first_runs
from tools.training.evaluation import report
from tools.training.training import EstimatorFactory, TrainingSetup, fit, prepared_windows


@dataclass(frozen=True, slots=True)
class SubjectResult:
    """A subject's outcome.

    - ``subject``: the BIDS subject label.
    - ``bad_pairs``: the pairs flagged bad in the first and in the second run.
    - ``balanced_accuracy``: per algorithm, the mean over t = 1–10 s on the second run.
    - ``at_seconds``: per time since onset asked for and per algorithm, the value at that time.
    """

    subject: str
    bad_pairs: tuple[int, int]
    balanced_accuracy: Mapping[str, float]
    at_seconds: Mapping[float, Mapping[str, float]] = field(default_factory=dict)


def score_subject(
    subject: str,
    first: Path,
    second: Path,
    setup: TrainingSetup,
    algorithms: Mapping[str, EstimatorFactory],
    folder: str | os.PathLike[str],
    seed: int = 0,
    times_seconds: Sequence[float] = (),
) -> SubjectResult:
    """Return the outcome of models fitted on the run ``first`` and tested on the run ``second``.

    The models are saved in ``folder``, one per algorithm. ``times_seconds`` are the times since
    onset to report the curve at, besides its mean. Raise ``RuntimeError`` when a model
    gets no scores, and ``SessionMismatch`` when the session and the scoring path differ.
    """
    first_run = prepare_recording(first, setup.baseline_rule)
    second_run = prepare_recording(second, setup.baseline_rule)
    train = prepared_windows(first_run, setup).used()
    test = prepared_windows(second_run, setup)
    accuracy = {}
    at_seconds: dict[float, dict[str, float]] = {seconds: {} for seconds in times_seconds}
    for algorithm, factory in algorithms.items():
        model = fit([train], setup, f"sub-{subject}-{algorithm}", algorithm, factory, seed)
        status = replay(model, second, setup, folder)
        check_against_session(
            held_out_predictions(model, test),
            status,
            setup.classes,
            second_run.translated_markers,
        )
        curve = _curve(status)
        accuracy[algorithm] = selection_objective(curve)
        for seconds, values in at_seconds.items():
            values[algorithm] = float(curve.balanced_accuracy[curve.times_seconds == seconds][0])
    bad_pairs = (bad_pair_count(first_run), bad_pair_count(second_run))
    return SubjectResult(subject, bad_pairs, accuracy, at_seconds)


def run_to_run(
    dataset: str | os.PathLike[str],
    setup: TrainingSetup,
    algorithms: Mapping[str, EstimatorFactory],
    seed: int = 0,
    times_seconds: Sequence[float] = (),
) -> list[SubjectResult]:
    """Return the outcome of every subject of ``dataset`` with two or more runs, in subject order;
    raise ``ValueError`` when no subject has."""
    subjects = first_runs(dataset, 2)
    if not subjects:
        raise ValueError(f"No subject in {dataset} has two or more runs")
    with tempfile.TemporaryDirectory() as folder:
        return [
            score_subject(subject, first, second, setup, algorithms, folder, seed, times_seconds)
            for subject, (first, second) in subjects.items()
        ]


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


def scores(
    results: Sequence[SubjectResult], at_seconds: float | None = None
) -> dict[str, np.ndarray]:
    """Return ``(n_subjects,)`` balanced accuracies per algorithm, then the paired differences of
    the other algorithms from the first: the means over t = 1–10 s, or with ``at_seconds`` the
    values at that time."""
    if not results:
        return {}
    names = list(results[0].balanced_accuracy)
    return with_differences(
        {name: [_values(result, at_seconds)[name] for result in results] for name in names}
    )


def results_text(results: Sequence[SubjectResult], max_bad_pairs: int) -> str:
    """Return each subject's scores and each group's summaries as text lines: the mean over
    t = 1–10 s, then each time the results hold."""
    groups = split_by_quality(results, max_bad_pairs)
    measures: list[tuple[str, float | None]] = [
        ("Trial-locked balanced accuracy, mean over t = 1–10 s", None),
        *(
            (f"Trial-locked balanced accuracy at t = {seconds:g} s", seconds)
            for seconds in results[0].at_seconds
        ),
    ]
    lines: list[str] = []
    for label, at_seconds in measures:
        summaries = group_lines(
            {name: scores(members, at_seconds) for name, members in groups.items()}
        )
        lines += [label, *_subject_lines(results, at_seconds), "", *summaries, ""]
    return "\n".join(lines[:-1])


def _curve(status: ModelStatus) -> TrialScores:
    """Return the session's trial curve; raise ``RuntimeError`` when it has no objective."""
    if status.scores is None or np.isnan(selection_objective(status.scores.trials)):
        raise RuntimeError(f"The model got no scores:\n{report(status)}")
    return status.scores.trials


def _values(result: SubjectResult, at_seconds: float | None) -> Mapping[str, float]:
    return result.balanced_accuracy if at_seconds is None else result.at_seconds[at_seconds]


def _subject_lines(results: Sequence[SubjectResult], at_seconds: float | None) -> list[str]:
    names = list(results[0].balanced_accuracy)
    head = f"{'Subject':<9}{'Bad pairs, first and second run':<33}"
    lines = [head + "".join(f"{name:>9}" for name in names)]
    for result in results:
        first, second = result.bad_pairs
        values = _values(result, at_seconds)
        accuracy = "".join(f"{values[name]:>9.3f}" for name in names)
        lines.append(f"{result.subject:<9}{f'{first}, {second}':<33}{accuracy}")
    return lines
