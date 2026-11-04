"""Last run held out: each subject's models trained on the runs before the last, tested on the last.

Per subject with two or more runs, label scheme, preset and algorithm, a model is fitted on the
training windows of the earlier runs and predicts over the last run, and the program's trial-locked
scoring grades it. A seeded sample is replayed in a headless session, as in a sweep, and any
prediction that differs fails the run. The statistics compare algorithms and presets within subject.

Models stay in a temporary folder, so the dataset and its model list stay as they are.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.classify.scoring import score, selection_objective
from fnirs_analyses.processing.presets import Preset
from tools.experiments.batch_scoring import check_against_session, held_out_predictions, replay
from tools.experiments.signal_cache import SignalCache
from tools.experiments.subject_statistics import paired_comparison, summarize
from tools.experiments.subjects import subject_runs
from tools.training.training import EstimatorFactory, TrainingSetup, fit

Key = tuple[str, str, str, str]  # subject, scheme, preset, algorithm


@dataclass(frozen=True, slots=True)
class HeldOutScore:
    """A subject's model on its last run, under one label scheme, preset and algorithm.

    - ``objective``: the trial-locked balanced accuracy, its mean over t = 1–10 s.
    - ``at_seconds``: its value at each time since onset asked for.
    - ``blocks_right``, ``blocks_completed``: the completed blocks, and those whose predicted class
      is the expected one.
    - ``median_switch_seconds``: from the onset, over the blocks that switched; None without one.
    """

    subject: str
    scheme: str
    preset: str
    algorithm: str
    objective: float
    at_seconds: Mapping[float, float]
    blocks_right: int
    blocks_completed: int
    median_switch_seconds: float | None

    @property
    def key(self) -> Key:
        """Return what this score is of: subject, scheme, preset and algorithm."""
        return (self.subject, self.scheme, self.preset, self.algorithm)

    @property
    def blocks_share(self) -> float:
        """Return the share of completed blocks that are right."""
        return self.blocks_right / self.blocks_completed


def held_out_subjects(dataset: str | os.PathLike[str]) -> dict[str, tuple[Path, ...]]:
    """Return each subject's runs in run order, for the subjects with two or more; the last is the
    test run, and a subject with one run has nothing to hold out."""
    return {subject: runs for subject, runs in subject_runs(dataset).items() if len(runs) >= 2}


def score_subject(
    subject: str,
    runs: Sequence[Path],
    setups: Mapping[tuple[str, str], TrainingSetup],
    algorithms: Mapping[str, EstimatorFactory],
    seed: int,
    times_seconds: Sequence[float],
    replayed: Collection[Key] = frozenset(),
) -> list[HeldOutScore]:
    """Return the subject's score per ``setups`` entry, by (scheme, preset), and algorithm.

    Raise ``RuntimeError`` when a model has no objective, and ``SessionMismatch`` when a session
    replaying one of ``replayed`` differs from the scoring path.
    """
    signals = SignalCache()
    *earlier, test = runs
    scores = []
    with tempfile.TemporaryDirectory() as folder:
        for (scheme, preset), setup in setups.items():
            windows = [signals.windows(path, setup).used() for path in earlier]
            test_windows = signals.windows(test, setup)
            markers = signals.prepared(test, setup).translated_markers
            for algorithm, factory in algorithms.items():
                key = (subject, scheme, preset, algorithm)
                model = fit(windows, setup, "-".join(key), algorithm, factory, seed)
                predictions = held_out_predictions(model, test_windows)
                if key in replayed:
                    status = replay(model, test, setup, folder)
                    check_against_session(predictions, status, setup.classes, markers)
                found = score(predictions, setup.classes, markers)
                objective = selection_objective(found.trials)
                if np.isnan(objective):
                    raise RuntimeError(f"{key}: a time within t = 1–10 s has no trial")
                curve = found.trials
                at_seconds = {
                    seconds: float(curve.balanced_accuracy[curve.times_seconds == seconds][0])
                    for seconds in times_seconds
                }
                scores.append(
                    HeldOutScore(
                        subject,
                        scheme,
                        preset,
                        algorithm,
                        objective,
                        at_seconds,
                        found.blocks.n_right,
                        len(found.blocks.completed),
                        found.blocks.median_switch_seconds,
                    )
                )
    return scores


def last_run_held_out(
    dataset: str | os.PathLike[str],
    schemes: Mapping[str, Classes],
    presets: Sequence[Preset],
    algorithms: Mapping[str, EstimatorFactory],
    *,
    seed: int = 0,
    times_seconds: Sequence[float] = (),
    replays: int = 5,
    always_replayed: Collection[Key] = frozenset(),
    n_jobs: int = 1,
) -> list[HeldOutScore]:
    """Return every subject's scores, on the dataset's signal settings with each of ``presets``.

    ``replays`` combinations, chosen from ``seed``, and ``always_replayed`` are replayed in a
    session. Raise ``ValueError`` when no subject has two or more runs.
    """
    subjects = held_out_subjects(dataset)
    if not subjects:
        raise ValueError(f"No subject in {dataset} has two or more runs")
    setups = {
        (scheme, preset.name): replace(TrainingSetup.from_dataset(dataset, classes), preset=preset)
        for scheme, classes in schemes.items()
        for preset in presets
    }
    keys = [
        (subject, scheme, preset, algorithm)
        for subject in subjects
        for scheme, preset in setups
        for algorithm in algorithms
    ]
    picks = np.random.default_rng(seed).choice(len(keys), min(replays, len(keys)), replace=False)
    replayed = {keys[int(pick)] for pick in picks} | set(always_replayed)
    jobs = (
        delayed(score_subject)(
            subject,
            runs,
            setups,
            algorithms,
            seed,
            times_seconds,
            frozenset(key for key in replayed if key[0] == subject),
        )
        for subject, runs in subjects.items()
    )
    return [found for scores in Parallel(n_jobs=n_jobs)(jobs) for found in scores]


def results_text(
    scores: Sequence[HeldOutScore], reference_algorithm: str, reference_preset: str, seed: int = 0
) -> str:
    """Return the scores as text lines: each subject's; per scheme, preset and algorithm the mean ±
    SD and range of the objective, its value at each time and the share of blocks right; the
    algorithms against ``reference_algorithm`` on ``reference_preset``; and the other presets
    against it per algorithm."""
    lines = _subject_lines(scores)
    schemes = list(dict.fromkeys(item.scheme for item in scores))
    presets = list(dict.fromkeys(item.preset for item in scores))
    algorithms = list(dict.fromkeys(item.algorithm for item in scores))
    lines += ["", "Over subjects (mean ± SD of the trial-locked balanced accuracy)"]
    for scheme in schemes:
        for preset in presets:
            for algorithm in algorithms:
                lines += _summary_lines(_of(scores, scheme, preset, algorithm), scheme, preset)
    lines += ["", f"Algorithms minus {reference_algorithm} on {reference_preset}, paired"]
    for scheme in schemes:
        reference = _of(scores, scheme, reference_preset, reference_algorithm)
        for algorithm in algorithms:
            if algorithm != reference_algorithm:
                other = _of(scores, scheme, reference_preset, algorithm)
                lines.append(_paired_line(scheme, algorithm, other, reference, seed))
    lines += ["", f"Presets minus {reference_preset}, paired"]
    for scheme in schemes:
        for preset in presets:
            if preset == reference_preset:
                continue
            for algorithm in algorithms:
                other = _of(scores, scheme, preset, algorithm)
                reference = _of(scores, scheme, reference_preset, algorithm)
                lines.append(_paired_line(scheme, f"{preset} {algorithm}", other, reference, seed))
    return "\n".join(lines)


def _of(
    scores: Sequence[HeldOutScore], scheme: str, preset: str, algorithm: str
) -> list[HeldOutScore]:
    return [
        item
        for item in scores
        if (item.scheme, item.preset, item.algorithm) == (scheme, preset, algorithm)
    ]


def _subject_lines(scores: Sequence[HeldOutScore]) -> list[str]:
    times = list(scores[0].at_seconds)
    head = (
        f"{'Subject':<9}{'Scheme':<18}{'Preset':<13}{'Model':<9}{'Mean':>7}"
        + "".join(f"{f't={seconds:g}':>7}" for seconds in times)
        + f"{'Blocks':>9}{'Switch':>8}"
    )
    lines = [head]
    for item in scores:
        at_times = "".join(f"{item.at_seconds[seconds]:>7.3f}" for seconds in times)
        blocks = f"{item.blocks_right}/{item.blocks_completed}"
        switch = "–" if item.median_switch_seconds is None else f"{item.median_switch_seconds:.1f}"
        lines.append(
            f"{item.subject:<9}{item.scheme:<18}{item.preset:<13}{item.algorithm:<9}"
            f"{item.objective:>7.3f}{at_times}{blocks:>9}{switch:>8}"
        )
    return lines


def _summary_lines(items: Sequence[HeldOutScore], scheme: str, preset: str) -> list[str]:
    objective = [item.objective for item in items]
    found = summarize(objective)
    at_times = " · ".join(
        f"t={seconds:g} {summarize([item.at_seconds[seconds] for item in items]).mean:.3f}"
        for seconds in items[0].at_seconds
    )
    blocks = float(np.mean([item.blocks_share for item in items]))
    return [
        f"{scheme:<18}{preset:<13}{items[0].algorithm:<9}n {found.n} · mean {found.mean:.3f} ± "
        f"{found.sd:.3f} · range {min(objective):.3f}–{max(objective):.3f} · {at_times} · blocks "
        f"right {blocks:.3f}"
    ]


def _paired_line(
    scheme: str,
    name: str,
    first: Sequence[HeldOutScore],
    second: Sequence[HeldOutScore],
    seed: int,
) -> str:
    found = paired_comparison(
        {item.subject: item.objective for item in first},
        {item.subject: item.objective for item in second},
        seed,
    )
    better = int(np.sum(found.differences > 0))
    worse = int(np.sum(found.differences < 0))
    return (
        f"{scheme:<18}{name:<24}{found.summary.mean:+.3f} ± {found.summary.sd:.3f} · {better} "
        f"better, {worse} worse · Wilcoxon p {found.wilcoxon.p_value:.3f}"
    )
