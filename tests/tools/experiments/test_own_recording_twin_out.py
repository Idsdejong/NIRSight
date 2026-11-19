"""The twin-out check: twins are runs with the same trial order in the events and the same steps
in the stimulus logs; a held-out run's twin is left out of its training; the record's trials are
read back as the record pooled them."""

from __future__ import annotations

import numpy as np
import pytest

from tools.experiments.own_recording_schemes import CHOSEN, TIMES, Pooled
from tools.experiments.own_recording_twin_out import (
    check_same_trials,
    record_pooled,
    training_runs,
    twins,
)

ORDER = [("initial rest", 0.0), ("thumb", 30.0), ("rest", 40.0), ("still", 56.0)]
OTHER = [("initial rest", 0.0), ("still", 30.0), ("rest", 40.0), ("ring", 52.0)]
STEPS = [(1, 30.0), (7, 10.0), (2, 16.0), (9, 10.0)]
OTHER_STEPS = [(1, 30.0), (9, 10.0), (2, 12.0), (5, 10.0)]


def _shifted(events: list[tuple[str, float]], by: float) -> list[tuple[str, float]]:
    return [(name, onset + by) for name, onset in events]


def test_twins_share_order_and_steps_and_others_have_none() -> None:
    events = {1: ORDER, 2: _shifted(ORDER, 0.002), 3: OTHER}
    steps = {1: STEPS, 2: STEPS, 3: OTHER_STEPS}

    found, differences = twins(events, steps)

    assert found == {1: 2, 2: 1}
    assert differences == {"1-2": pytest.approx(0.002)}


def test_onsets_more_than_a_second_apart_are_no_twins() -> None:
    events = {1: ORDER, 2: [ORDER[0], *_shifted(ORDER[1:], 1.5)]}
    with pytest.raises(ValueError, match="disagree"):
        twins(events, {1: STEPS, 2: STEPS})  # the logs say twins, the events don't


def test_the_twin_is_left_out_of_training_and_the_other_runs_keep_four() -> None:
    assert training_runs({1: 2, 2: 1}) == {
        1: [3, 4, 5],
        2: [3, 4, 5],
        3: [1, 2, 4, 5],
        4: [1, 2, 3, 5],
        5: [1, 2, 3, 4],
    }


def _rows(scheme: str, trials: list[tuple[int, float, str, str, list[str]]]) -> list[dict]:
    rows = []
    for run, onset, true, group, predicted in trials:
        for t, guess in zip(TIMES, predicted, strict=True):
            rows.append(
                {
                    "configuration": CHOSEN,
                    "scheme": scheme,
                    "run": str(run),
                    "onset_seconds": str(onset),
                    "marker": "still" if true == "rest" else "thumb",
                    "class": true,
                    "group": group,
                    "t_seconds": str(float(t)),
                    "predicted": guess,
                }
            )
    return rows


def test_the_record_trials_read_back_and_a_changed_prediction_is_caught() -> None:
    m = len(TIMES)
    rows = _rows(
        "L1",
        [
            (1, 85.0, "rest", "still", ["rest"] * m),
            (3, 90.0, "tapping", "tap after tap", [""] + ["tapping"] * (m - 1)),
        ],
    )

    pooled = record_pooled(rows, "L1")

    assert pooled.runs.tolist() == [1, 3]
    assert pooled.groups == ("still", "tap after tap")
    assert pooled.predicted[1, 0] < 0  # unscored
    changed = Pooled(
        pooled.classes,
        np.where(np.arange(2)[:, None] == 0, 1 - pooled.predicted, pooled.predicted),
        pooled.expected,
        pooled.runs,
        pooled.onsets,
        pooled.names,
        pooled.groups,
    )
    assert check_same_trials(changed, pooled, [3], "L1") == m  # run 1 may differ
    with pytest.raises(ValueError, match="reproduce"):
        check_same_trials(changed, pooled, [1, 3], "L1")
