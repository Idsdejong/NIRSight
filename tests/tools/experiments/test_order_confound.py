"""The order-confound tool: trials grouped by the previous trial, and the shares pooled."""

from __future__ import annotations

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.scoring import TrialScores
from fnirs_analyses.core.events import Marker
from tools.experiments.order_confound import (
    TIMES_SECONDS,
    balanced,
    group_of,
    grouped,
    pooled,
    table,
)


def markers(*names: str) -> list[Marker]:
    """Return translated markers 10 s apart."""
    return [Marker(10.0 * i, name) for i, name in enumerate(names)]


def test_group_of_names_the_trial_by_its_previous_trial() -> None:
    assert group_of("thumb", "still") == "still"
    assert group_of("thumb", "index") == "tap after tap"
    assert group_of("still", "little") == "tap after still"


def test_grouped_keeps_each_groups_trials_and_the_markers_in_no_class() -> None:
    run = markers("initial rest", "thumb", "rest", "still", "rest", "index", "rest", "ring", "rest")
    groups = grouped(run)
    names = {group: [m.value for m in found] for group, found in groups.items()}
    # The first trial (thumb) has no previous trial, so it is in no group.
    assert names["still"] == ["initial rest", "rest", "still", "rest", "rest", "rest"]
    assert names["tap after still"] == ["initial rest", "rest", "rest", "index", "rest", "rest"]
    assert names["tap after tap"] == ["initial rest", "rest", "rest", "rest", "ring", "rest"]


def scores(expected: list[int], predicted: list[list[int]]) -> TrialScores:
    """Return trial scores with only the fields the pooling reads filled in."""
    m = len(TIMES_SECONDS)
    n = len(expected)
    rows = np.array([row * m for row in predicted], dtype=np.int64)[:, :m]
    return TrialScores(
        TIMES_SECONDS,
        np.arange(n, dtype=np.float64),
        np.array(expected, dtype=np.int64),
        rows,
        np.full(m, np.nan),
        np.full((m, 2), np.nan),
        np.full(m, n),
        0.5,
    )


def test_pooled_is_the_share_right_over_the_trials_that_count() -> None:
    first = scores([1, 1], [[1], [0]])
    second = scores([1], [[NO_CLASS]])
    share, n = pooled([first, second])
    assert np.allclose(share, 0.5)
    assert np.all(n == 2)


def test_balanced_is_the_mean_of_the_class_shares() -> None:
    # Rest: 1 of 1 right; tap: 1 of 3 right.
    curve = scores([0, 1, 1, 1], [[0], [1], [0], [0]])
    share, n = balanced([curve])
    assert np.allclose(share, (1.0 + 1 / 3) / 2)
    assert np.all(n == 4)


def test_table_has_a_row_per_group_and_a_column_per_time() -> None:
    rows = [
        {"group": g, "t_seconds": int(t), "right": 0.5, "trials": 3}
        for g in ("still", "all")
        for t in TIMES_SECONDS
    ]
    lines = table(rows).splitlines()
    assert len(lines) == 4
    assert lines[2].startswith("| still | 3 | .50 |")
