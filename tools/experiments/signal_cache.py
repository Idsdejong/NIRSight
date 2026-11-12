"""A subject's prepared runs, processed signals and cut windows, each computed once.

Processing is the expensive step of a sweep, and every feature set, model and fold can reuse it.
A cache lasts for one subject's job, so nothing is kept once that subject is scored.
"""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.session.dataset import prepare_recording
from fnirs_analyses.session.preparation import PreparedRun, process_run
from fnirs_analyses.session.view_pipeline import ViewPipeline
from tools.training.training import (
    CutWindows,
    RecordingWindows,
    TrainingSetup,
    cut_windows,
    label_windows,
)


def prepared_key(setup: TrainingSetup) -> tuple[object, ...]:
    """Return what a prepared run depends on, beyond the run: the baseline rule, and the
    thresholds its quality flags are frozen with."""
    return (setup.baseline_rule, setup.thresholds)


def signal_key(setup: TrainingSetup) -> tuple[object, ...]:
    """Return what a run's processed signal depends on, beyond the run. The thresholds aren't
    in it: the flags only decide which pairs the cut windows leave missing."""
    return (setup.baseline_rule, setup.preset, setup.processing_sample_rate_hz)


def cut_key(setup: TrainingSetup) -> tuple[object, ...]:
    """Return what a run's cut windows depend on, beyond the run. The label delay only counts as
    far as it moves the grid (``WindowSpec.first_end``): on one grid, every delay reads the same
    windows and only labels them differently."""
    window = setup.window
    return (
        *signal_key(setup),
        setup.thresholds,
        setup.tap,
        setup.measures,
        setup.features,
        window.window_seconds,
        window.step_seconds,
        window.first_end(0.0),
    )


class SignalCache:
    """A subject's prepared runs, processed signals and cut windows, each computed once.

    Processing depends only on the run, the baseline rule, the preset and the processing rate;
    cutting adds the quality thresholds, the tap, measures, features and windows. So every feature
    set, label delay, model and fold reuses them. Labelling is cheap and isn't kept.
    """

    def __init__(self) -> None:
        self._prepared: dict[tuple[object, ...], PreparedRun] = {}
        self._signals: dict[tuple[object, ...], ViewPipeline] = {}
        self._cuts: dict[tuple[object, ...], CutWindows] = {}

    def prepared(self, path: Path, setup: TrainingSetup) -> PreparedRun:
        """Return the run at ``path``, prepared with the setup's baseline rule and thresholds."""
        key = (path, *prepared_key(setup))
        if key not in self._prepared:
            self._prepared[key] = prepare_recording(path, setup.baseline_rule, setup.thresholds)
        return self._prepared[key]

    def signal(self, path: Path, setup: TrainingSetup) -> ViewPipeline:
        """Return the run at ``path`` through the setup's preset."""
        key = (path, *signal_key(setup))
        if key not in self._signals:
            self._signals[key] = process_run(
                self.prepared(path, setup), setup.preset, setup.processing_sample_rate_hz
            )
        return self._signals[key]

    def cut(self, path: Path, setup: TrainingSetup) -> CutWindows:
        """Return the windows of the run at ``path``, unlabelled, as the setup cuts them."""
        key = (path, *cut_key(setup))
        if key not in self._cuts:
            self._cuts[key] = cut_windows(
                self.prepared(path, setup), self.signal(path, setup), setup
            )
        return self._cuts[key]

    def windows(self, path: Path, setup: TrainingSetup) -> RecordingWindows:
        """Return every window of the run at ``path``, labelled with the setup's classes."""
        return label_windows(
            self.prepared(path, setup),
            self.cut(path, setup),
            setup.classes,
            setup.window.delay_seconds,
        )
