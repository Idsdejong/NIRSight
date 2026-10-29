"""The batch runner: every candidate × task × fold × seed trained, saved, replayed and scored.

Each input run is read and prepared once, and its features are computed once per model input.
A fold's model is fitted on its training runs' windows (``fit_bundle``), saved as a bundle, and
replayed on the test run through the live model (``replay``). An error in one fold (a blocked
model, a class missing from training) becomes a results row with its text; the batch goes on.
At the end, summary.md is written from results.csv.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from fnirs_analyses.batch.inputs import BatchInput, batch_record, new_folder, read_inputs
from fnirs_analyses.batch.settings import BatchRun, BatchSettings, Candidate
from fnirs_analyses.batch.summary import summarize
from fnirs_analyses.batch.tables import (
    FOLD_COLUMNS,
    CsvTable,
    Result,
    feature_columns,
    feature_rows,
    fold_rows,
    label_values,
    prediction_table_columns,
    prediction_table_rows,
    result_columns,
    result_row,
)
from fnirs_analyses.classify.bundle import TrainingFile, save_bundle
from fnirs_analyses.classify.evaluation import EVALUATIONS, Fold, replay, run_scores
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.runs import PreparedRun
from fnirs_analyses.classify.tasks import NO_CLASS, Classes, Task
from fnirs_analyses.classify.training import (
    RunFeatures,
    TrainingSettings,
    fit_bundle,
    model_input,
    run_features,
    with_classes,
)
from fnirs_analyses.classify.windows import expected_classes, grid_ends
from fnirs_analyses.core.json_files import write_json
from fnirs_analyses.core.provenance import git_commit

logger = logging.getLogger(__name__)


def run_batch(
    settings: BatchSettings,
    runs: Sequence[BatchRun],
    output_root: str | Path,
    *,
    repo_root: str | Path | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    on_result: Callable[[Result], None] | None = None,
) -> Path:
    """Run the batch on ``runs`` and return its folder, ``<output_root>/<time>_<name>/``.

    A run whose baseline can't be resolved, or whose channels, wavelengths or rate differ from
    the first usable run's, is left out and listed in settings.json. ``on_result`` is called
    after each result, for progress.
    """
    started = now()
    folder = new_folder(Path(output_root), started, settings.name)
    inputs = read_inputs(settings, runs)
    groups: dict[str, list[str]] = {}
    for item in inputs.values():
        if item.prepared is not None:
            groups.setdefault(item.run.group, []).append(item.run.name)
    folds = EVALUATIONS[settings.evaluation](groups)
    commit = None if repo_root is None else git_commit(repo_root)
    record = batch_record(settings, inputs, folds, repo_root, commit, started)
    write_json(folder / "settings.json", record)
    batch = _Batch(settings, inputs, folder, commit, started)
    batch.run(folds, on_result)
    if settings.write_features:
        record["candidates"] = batch.write_features(folds)
    record["finished"] = now().isoformat(timespec="seconds")
    write_json(folder / "settings.json", record)
    summarize(folder)
    return folder


class _Batch:
    """The loop's state: the prepared runs, the feature cache and the open tables."""

    def __init__(
        self,
        settings: BatchSettings,
        inputs: dict[str, BatchInput],
        folder: Path,
        commit: str | None,
        started: datetime,
    ) -> None:
        self._settings = settings
        self._inputs = inputs
        self._folder = folder
        self._commit = commit
        self._created = started.isoformat(timespec="seconds")
        self._classes = {task.name: task.resolve(settings.protocol) for task in settings.tasks}
        self._features: dict[tuple[str, tuple[object, ...]], RunFeatures] = {}
        self._inputs_by_key: dict[tuple[object, ...], FeatureInput] = {}
        all_classes = list(self._classes.values())
        self._results = CsvTable(folder / "results.csv", result_columns(all_classes))
        self._predictions = CsvTable(
            folder / "predictions.csv", prediction_table_columns(all_classes)
        )
        self._folds = CsvTable(folder / "folds.csv", FOLD_COLUMNS)

    def run(self, folds: Sequence[Fold], on_result: Callable[[Result], None] | None) -> None:
        """Evaluate every task × fold × candidate × seed, writing each result as it comes."""
        for task in self._settings.tasks:
            classes = self._classes[task.name]
            for fold in folds:
                self._write_fold(task, classes, fold)
                for candidate in self._settings.candidates:
                    for seed in self._settings.seeds:
                        result = self._evaluate(task, classes, fold, candidate, seed)
                        self._results.append([result_row(result, classes)])
                        if on_result is not None:
                            on_result(result)

    def write_features(self, folds: Sequence[Fold]) -> list[dict[str, object]]:
        """Write ``features/<candidate>.csv`` once per distinct model input, for every run in a
        fold; return the candidates' records with the file each one's features are in."""
        names = list(dict.fromkeys(name for fold in folds for name in (*fold.train, fold.test)))
        (self._folder / "features").mkdir(exist_ok=True)
        files: dict[tuple[object, ...], str] = {}
        records = []
        for candidate in self._settings.candidates:
            key = candidate.input_key
            if key not in files:
                files[key] = f"features/{candidate.name}.csv"
                self._write_feature_table(self._folder / files[key], candidate, names)
            records.append({**candidate.to_dict(), "features_file": files[key]})
        return records

    def _evaluate(
        self, task: Task, classes: Classes, fold: Fold, candidate: Candidate, seed: int
    ) -> Result:
        window = self._settings.window
        n_train = 0
        try:
            train = [self._prepared(name) for name in fold.train]
            feature_input = self._feature_input(candidate)
            windows = [
                with_classes(self._run_features(run, candidate), run, classes, window.delay_seconds)
                for run in train
            ]
            n_train = sum(int(np.sum(run.classes != NO_CLASS)) for run in windows)
            bundle = fit_bundle(
                windows,
                classes,
                feature_input,
                self._training_settings(task, fold, candidate, seed),
                sfreq=train[0].recording.sfreq,
                wavelengths_nm=train[0].recording.wavelengths,
                protocol_name=self._settings.protocol.name,
                training_files=[self._training_file(name) for name in fold.train],
                git_commit=self._commit,
                created=self._created,
            )
            save_bundle(bundle, self._model_folder(task, fold, candidate, seed))
            test = self._prepared(fold.test)
            predictions = replay(bundle, test)
        except ValueError as error:
            logger.warning("%s %s %s: %s", candidate.name, task.name, fold.name, error)
            return Result(
                candidate.name, task.name, self._evaluation, seed, fold, n_train, None, str(error)
            )
        triggers = test.recording.triggers
        scores = run_scores(predictions, classes, triggers, window.delay_seconds)
        result = Result(candidate.name, task.name, self._evaluation, seed, fold, n_train, scores)
        expected = expected_classes(classes, triggers, predictions.ends, window.delay_seconds)
        self._predictions.append(prediction_table_rows(result, predictions, classes, expected))
        return result

    @property
    def _evaluation(self) -> str:
        return self._settings.evaluation

    def _write_fold(self, task: Task, classes: Classes, fold: Fold) -> None:
        """Write the fold's training windows (those with a class) and its test windows."""
        delay = self._settings.window.delay_seconds
        used = {}
        for name in fold.train:
            run = self._prepared(name)
            labels = expected_classes(classes, run.recording.triggers, self._ends(run), delay)
            used[name] = np.flatnonzero(labels != NO_CLASS)
        test_count = len(self._ends(self._prepared(fold.test)))
        self._folds.append(fold_rows(task.name, fold, used, test_count))

    def _ends(self, run: PreparedRun) -> np.ndarray:
        """Return the run's window ends: the grid up to its last sample, as the stream cuts it."""
        window = self._settings.window
        first_end = window.first_end(run.window.end)
        return grid_ends(first_end, window.step_seconds, 0, float(run.recording.times[-1]))

    def _write_feature_table(self, path: Path, candidate: Candidate, names: Sequence[str]) -> None:
        delay = self._settings.window.delay_seconds
        feature_names = self._feature_input(candidate).names()
        table = CsvTable(path, feature_columns(list(self._classes), feature_names))
        for name in names:
            run = self._prepared(name)
            features = self._run_features(run, candidate)
            triggers = run.recording.triggers
            classes = {
                task: expected_classes(task_classes, triggers, features.ends, delay)
                for task, task_classes in self._classes.items()
            }
            labels = label_values(triggers, features.ends, delay)
            table.append(
                feature_rows(
                    self._inputs[name].run.group,
                    features,
                    labels,
                    classes,
                    self._classes,
                    feature_names,
                )
            )

    def _prepared(self, name: str) -> PreparedRun:
        prepared = self._inputs[name].prepared
        if prepared is None:
            raise ValueError(f"{name} was left out: {self._inputs[name].excluded}")
        return prepared

    def _feature_input(self, candidate: Candidate) -> FeatureInput:
        key = candidate.input_key
        if key not in self._inputs_by_key:
            first = next(item.prepared for item in self._inputs.values() if item.prepared)
            self._inputs_by_key[key] = model_input(
                first.recording,
                candidate.preset,
                candidate.tap,
                candidate.measures,
                candidate.features,
            )
        return self._inputs_by_key[key]

    def _run_features(self, run: PreparedRun, candidate: Candidate) -> RunFeatures:
        key = (run.name, candidate.input_key)
        if key not in self._features:
            self._features[key] = run_features(
                run, candidate.preset, self._settings.window, self._feature_input(candidate)
            )
        return self._features[key]

    def _training_settings(
        self, task: Task, fold: Fold, candidate: Candidate, seed: int
    ) -> TrainingSettings:
        settings = self._settings
        return TrainingSettings(
            name=f"{candidate.name} {task.name} {fold.name} seed {seed}",
            task=task,
            model_kind=candidate.model_kind,
            preset=candidate.preset,
            baseline_rule=settings.baseline_rule,
            window=settings.window,
            tap=candidate.tap,
            measures=candidate.measures,
            features=candidate.features,
            thresholds=settings.thresholds,
            seed=seed,
        )

    def _training_file(self, name: str) -> TrainingFile:
        item = self._inputs[name]
        return TrainingFile(item.run.path.name, item.sha256)

    def _model_folder(self, task: Task, fold: Fold, candidate: Candidate, seed: int) -> Path:
        task_name = "_".join(task.name.split())
        suffix = f"_seed{seed}" if len(self._settings.seeds) > 1 else ""
        return self._folder / "models" / f"{candidate.name}_{task_name}" / f"{fold.name}{suffix}"
