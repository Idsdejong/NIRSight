"""A sweep's dry run: time one subject × configuration and estimate the total, for planning.

It reads one subject and fits one model. It writes nothing outside a temporary folder and scores
nothing, so a sweep can be sized without running it.
"""

from __future__ import annotations

import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from tools.experiments.signal_cache import SignalCache, cut_key, prepared_key, signal_key
from tools.experiments.splits import Split
from tools.experiments.sweep import (
    CAUSAL,
    DEFAULT_REPLAYS,
    Configuration,
    Regime,
    check_budget,
    check_calibration,
    check_window_grids,
    replay_pair,
)


@dataclass(frozen=True, slots=True)
class DryRun:
    """What one subject × configuration took, and the sweep's size.

    - ``subject``, ``configuration``: what was timed.
    - ``prepare_seconds``, ``process_seconds``, ``cut_seconds``: for the split's recordings.
    - ``predict_seconds``: fitting and predicting; ``replay_seconds``: one session replay.
    - ``n_subjects``, ``n_splits``: a subject's splits share its recordings, so they are prepared,
      processed and cut once per subject and fitted once per split.
    - ``n_prepared``, ``n_signals``, ``n_cuts``: the grid's distinct ones of each, what the cache
      computes per subject.
    """

    subject: str
    configuration: str
    prepare_seconds: float
    process_seconds: float
    cut_seconds: float
    predict_seconds: float
    replay_seconds: float
    n_subjects: int
    n_splits: int
    n_configurations: int
    n_prepared: int
    n_signals: int
    n_cuts: int
    n_replays: int
    n_jobs: int

    @property
    def total_seconds(self) -> float:
        """Return the estimated time of the sweep on ``n_jobs`` processes, in s."""
        per_subject = (
            self.n_prepared * self.prepare_seconds
            + self.n_signals * self.process_seconds
            + self.n_cuts * self.cut_seconds
        )
        per_split = self.n_configurations * self.predict_seconds
        return (
            self.n_subjects * per_subject
            + self.n_splits * per_split
            + self.n_replays * self.replay_seconds
        ) / self.n_jobs

    def text(self) -> str:
        """Return the timings and the estimate as text lines."""
        return "\n".join(
            [
                f"Timed sub-{self.subject} × {self.configuration}: prepare "
                f"{self.prepare_seconds:.2f} s, process {self.process_seconds:.2f} s, cut "
                f"{self.cut_seconds:.2f} s, fit and predict {self.predict_seconds:.2f} s, replay "
                f"{self.replay_seconds:.2f} s",
                f"{self.n_subjects} subjects, {self.n_splits} splits × "
                f"{self.n_configurations} configurations "
                f"({self.n_signals} signals, {self.n_cuts} cuts per subject), "
                f"{self.n_replays} replays, {self.n_jobs} jobs: about "
                f"{self.total_seconds / 60:.1f} min",
            ]
        )


def dry_run(
    splits: Sequence[Split],
    configurations: Sequence[Configuration],
    *,
    seed: int = 0,
    replays: int = DEFAULT_REPLAYS,
    regime: Regime = CAUSAL,
    n_jobs: int = 1,
    clock: Callable[[], float] = time.perf_counter,
) -> DryRun:
    """Return the timing of the first split under the first configuration, with the sweep's size.

    Raise ``ValueError`` for a grid that breaks the budget, splits not cut for this grid, or
    without a subject.
    """
    check_budget(configurations)
    check_window_grids(configurations)
    check_calibration(splits, configurations)
    if not splits:
        raise ValueError("A dry run needs one or more subjects")
    split, configuration = splits[0], configurations[0]
    setup = configuration.setup
    signals = SignalCache()
    paths = list(dict.fromkeys((split.train.path, split.test)))

    def timed(step: Callable[[], object]) -> float:
        start = clock()
        step()
        return clock() - start

    prepare = timed(lambda: [signals.prepared(path, setup) for path in paths])
    process = timed(lambda: [signals.signal(path, setup) for path in paths])
    cut = timed(lambda: [signals.cut(path, setup) for path in paths])
    start = clock()
    output = regime.predict(split, configuration, signals, seed)
    predict = clock() - start
    replay_seconds = 0.0
    if regime.replayable:
        with tempfile.TemporaryDirectory() as folder:
            replay_seconds = timed(
                lambda: replay_pair(split, configuration, output, signals, folder)
            )
    setups = [item.setup for item in configurations]
    total_pairs = len(splits) * len(configurations)
    return DryRun(
        split.subject,
        configuration.name,
        prepare,
        process,
        cut,
        predict,
        replay_seconds,
        len({item.subject for item in splits}),
        len(splits),
        len(configurations),
        len({prepared_key(item) for item in setups}),
        len({signal_key(item) for item in setups}),
        len({cut_key(item) for item in setups}),
        min(replays, total_pairs) if regime.replayable else 0,
        n_jobs,
    )
