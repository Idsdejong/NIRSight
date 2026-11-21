"""Tests for tools/datasets/balanced_order_search.py: the scored events, the metrics, the
candidate designs, the run table and the recorded orders."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.core.stimulus import Gap, Phase, RunDesign, Step, TrialOrder
from tools.datasets.balanced_order_search import (
    Event,
    candidate,
    draw_runs,
    metrics,
    recorded_runs,
    run_events,
    run_table,
    scored_events,
)

# Baseline 30 s, then STILL (the run's first trial), THUMB, STILL with a short 8 s rest, INDEX,
# a rest after the last trial and the final rest. Onsets: 0, 30, 40, 55, 65, 77, 87, 95, 105, 125.
STEPS = (
    Step(1, 30.0, False),
    Step(9, 10.0, True),
    Step(2, 15.0, False),
    Step(3, 10.0, True),
    Step(2, 12.0, False),
    Step(9, 10.0, True),
    Step(2, 8.0, False),
    Step(4, 10.0, True),
    Step(2, 20.0, False),
    Step(8, 30.0, False),
)


def test_the_events_are_the_scored_trials_and_the_late_rests_after_stills() -> None:
    events = run_events(STEPS)
    assert [(event.value, event.onset, event.previous) for event in events] == [
        (None, 45.0, 9),  # the first still is left out, its late rest is 10 s before the tap
        (3, 55.0, 9),
        (9, 77.0, 3),
        (None, 87.0, 9),  # the rest is shorter than 10 s: the late rest starts with it
        (4, 95.0, 9),
    ]
    assert events[0].position == pytest.approx(15 / 95)
    assert events[-1].position == pytest.approx(65 / 95)


def test_a_late_rest_before_the_first_gradable_time_or_with_no_step_after_it_is_left_out() -> None:
    # A 5 s still at 30 s with a 2 s rest: its late rest at 35 s and the tap at 37 s are before
    # 30 + 9.5 s; the tap at 50 s is scored.
    early = scored_events(
        [1, 9, 2, 3, 2, 4],
        [0.0, 30.0, 35.0, 37.0, 47.0, 50.0],
        [False, True, False, True, False, True],
        30,
        60,
    )
    assert [(event.value, event.previous) for event in early] == [(4, 3)]
    # A still's rest that ends the run has no next onset, so it keeps no late rest.
    last = scored_events(
        [1, 3, 2, 9, 2], [0, 30, 40, 55, 65], [False, True, False, True, False], 30, 80
    )
    assert [(event.value, event.previous) for event in last] == [(9, 3)]


def test_a_rest_after_a_tap_or_after_a_phase_keeps_no_late_rest() -> None:
    events = scored_events(
        [1, 2, 3, 2, 4, 8],
        [0, 30, 45, 55, 70, 80],
        [False, False, True, False, True, False],
        30,
        80,
    )
    assert [event.value for event in events] == [4]


def test_the_metrics_pool_the_shares_after_a_still_and_after_a_thumb() -> None:
    found = metrics([run_events(STEPS)], [run_seconds_minutes(STEPS)])
    assert found.rest_after_still == pytest.approx(2 / 3)  # two late rests yes, the still no
    assert found.taps_after_still == 1.0
    assert found.delta_rest == pytest.approx(-1 / 3)
    assert found.thumb_after_thumb == 0.0
    assert found.other_after_thumb == 0.0
    assert (found.stills, found.late_rests) == (1, 2)
    assert found.taps == {"thumb": 1, "index–middle": 1, "ring–little": 0}
    assert found.rest_position == pytest.approx((15 + 47 + 57) / 3 / 95)
    assert found.tap_position == pytest.approx((25 + 65) / 2 / 95)


def test_the_thumb_delta_compares_thumbs_and_other_taps_after_a_thumb() -> None:
    events = [
        Event(3, 0.0, 3, 0.5),
        Event(3, 0.0, 9, 0.5),
        Event(4, 0.0, 3, 0.5),
        Event(6, 0.0, 4, 0.5),
        Event(7, 0.0, 9, 0.5),
        Event(5, 0.0, 6, 0.5),
        Event(None, 0.0, 9, 0.5),
    ]
    found = metrics([events], [1.0])
    assert found.thumb_after_thumb == 0.5
    assert found.other_after_thumb == 0.25
    assert found.delta_thumb == pytest.approx(0.25)
    assert found.rest_after_still == 1.0
    assert found.taps_after_still == pytest.approx(2 / 6)


def run_seconds_minutes(steps: tuple[Step, ...]) -> float:
    return sum(step.seconds for step in steps) / 60


DESIGN = RunDesign(
    name="balanced",
    start=Phase(1, 30.0, "INITIAL REST"),
    conditions=((3, 6), (4, 3), (5, 3), (6, 3), (7, 3), (9, 9)),
    trial_seconds=10.0,
    gap=Gap(2, 12.0, 20.0, 1.0),
    order=TrialOrder.SHUFFLED,
    max_in_a_row=2,
    end=Phase(8, 30.0, "FINAL REST"),
    gap_after_last=True,
)


def test_a_candidate_changes_only_the_stills_and_draws_with_the_app() -> None:
    design = candidate(DESIGN, 12)
    assert dict(design.conditions) == {3: 6, 4: 3, 5: 3, 6: 3, 7: 3, 9: 12}
    assert design.to_dict() | {"conditions": None} == DESIGN.to_dict() | {"conditions": None}
    runs = draw_runs(design, 7)
    assert len(runs) == 5
    assert all(sum(step.cue and step.value == 9 for step in steps) == 12 for steps in runs)
    # Every still has a rest after it with a step after that, so each one keeps a late rest,
    # and every cued trial but the first is scored.
    events = run_events(runs[0])
    assert sum(event.value is None for event in events) == 12
    assert sum(event.value is not None for event in events) == 29


def test_the_run_table_lists_each_cue_with_the_rest_after_it() -> None:
    table = run_table([STEPS, STEPS[:6] + STEPS[-2:]])
    lines = table.splitlines()
    assert lines[0] == "| Trial | Run 1 | Run 2 |"
    assert lines[2] == "| 1 | STILL 15 | STILL 15 |"
    assert lines[4] == "| 3 | STILL 8 | STILL 20 |"
    assert lines[5] == "| 4 | INDEX 20 |  |"
    assert lines[-1].startswith("| Length | 2.6 min |")


def test_the_recorded_orders_come_from_events_tsv(tmp_path: Path) -> None:
    rows = [
        ("29.0", "30.0", "initial rest", "1"),
        ("59.0", "10.0", "still", "9"),
        ("69.0", "12.0", "rest", "2"),
        ("81.0", "10.0", "thumb", "3"),
        ("91.0", "15.0", "rest", "2"),
        ("106.0", "30.0", "final rest", "8"),
    ]
    text = "onset\tduration\ttrial_type\tvalue\n" + "".join("\t".join(r) + "\n" for r in rows)
    (tmp_path / "sub-01_task-motor_run-01_events.tsv").write_text(text, encoding="utf-8")
    [(values, starts, cues, baseline_end, end)] = recorded_runs(tmp_path, "01")
    assert values == [1, 9, 2, 3, 2, 8]
    assert cues == [False, True, False, True, False, False]
    assert (baseline_end, end) == (59.0, 106.0)
    events = scored_events(values, starts, cues, baseline_end, end)
    assert [(event.value, event.onset) for event in events] == [(None, 71.0), (3, 81.0)]
