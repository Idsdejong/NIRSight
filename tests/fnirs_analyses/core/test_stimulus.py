"""Tests for core/stimulus.py: the random and fixed-order draws, the JSON round trip, invalid
designs, due steps and the pair balance."""

from __future__ import annotations

import pytest

from fnirs_analyses.core.stimulus import (
    VERSION,
    Gap,
    Phase,
    RunDesign,
    Step,
    StimulusConfig,
    balanced,
    balanced_seed,
    draw_run,
    due_steps,
    onsets,
    pair_counts,
    run_seconds,
)

RANDOM = RunDesign(
    "random",
    Phase(1, 30.0),
    tuple((value, 4) for value in (3, 4, 5, 6, 7, 9)),
    10.0,
    Gap(2, 12.0, 20.0),
    shuffle=True,
    max_in_a_row=2,
    end=Phase(8, 30.0),
)
FIXED = RunDesign(
    "fixed",
    Phase(1, 20.0),
    tuple((value, 3) for value in (3, 4, 5, 6, 7)),
    10.0,
    Gap(2, 10.0, 10.0),
    shuffle=False,
    gap_around=True,
    end=Phase(8, 20.0),
)


def test_the_random_run_has_its_trials_gaps_and_phases() -> None:
    steps = draw_run(RANDOM, 7, 1)

    cues = [step for step in steps if step.cue]
    gaps = [step for step in steps if not step.cue and step.value == 2]
    assert len(steps) == 49
    assert steps[0] == Step(1, 30.0, False)
    assert steps[-1] == Step(8, 30.0, False)
    assert len(cues) == 24
    assert sorted(step.value for step in cues) == sorted([3, 4, 5, 6, 7, 9] * 4)
    assert all(step.seconds == 10.0 for step in cues)
    assert len(gaps) == 23
    assert all(step.seconds.is_integer() and 12 <= step.seconds <= 20 for step in gaps)


def test_the_random_run_never_has_three_in_a_row() -> None:
    for seed in range(50):
        values = [step.value for step in draw_run(RANDOM, seed, 1) if step.cue]

        assert all(not (a == b == c) for a, b, c in zip(values, values[1:], values[2:]))


def test_the_same_seed_and_run_give_the_same_draw_and_another_run_another() -> None:
    assert draw_run(RANDOM, 3, 2) == draw_run(RANDOM, 3, 2)
    assert draw_run(RANDOM, 3, 2) != draw_run(RANDOM, 3, 1)


def test_the_gaps_cover_their_whole_seconds() -> None:
    lengths = {
        step.seconds
        for seed in range(20)
        for step in draw_run(RANDOM, seed, 1)
        if not step.cue and step.value == 2
    }

    assert lengths == {float(n) for n in range(12, 21)}


def test_the_fixed_order_run_cycles_the_conditions_with_gaps_around() -> None:
    steps = draw_run(FIXED, 0, 1)

    cues = [step.value for step in steps if step.cue]
    assert cues == [3, 4, 5, 6, 7] * 3
    assert sum(1 for step in steps if step.value == 2) == 16
    assert steps[1] == Step(2, 10.0, False)
    assert steps[-2] == Step(2, 10.0, False)
    assert run_seconds(steps) == 350.0


def test_a_design_without_trials_is_its_phases() -> None:
    rest = RunDesign("rest", Phase(1, 300.0), (), 10.0, None, False, end=Phase(8, 2.0))

    assert draw_run(rest, 0, 1) == (Step(1, 300.0, False), Step(8, 2.0, False))


def test_onsets_start_at_zero_and_add_up() -> None:
    steps = (Step(1, 5.0, False), Step(3, 10.0, True), Step(2, 12.0, False))

    assert onsets(steps) == (0.0, 5.0, 15.0)
    assert onsets(()) == ()


def test_the_config_round_trips_through_json() -> None:
    config = StimulusConfig("Trigger", (RANDOM, FIXED))

    assert StimulusConfig.from_dict(config.to_dict()) == config
    assert config.design("fixed") == FIXED
    assert config.design("other") is None


def test_another_version_is_refused() -> None:
    data = StimulusConfig().to_dict() | {"version": VERSION + 1}

    with pytest.raises(ValueError, match="version"):
        StimulusConfig.from_dict(data)


def test_an_unknown_key_is_refused() -> None:
    data = RANDOM.to_dict() | {"repeat": 2}

    with pytest.raises(ValueError, match="unknown keys"):
        RunDesign.from_dict(data)


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: Phase(0, 10.0), "1–255"),
        (lambda: Phase(256, 10.0), "1–255"),
        (lambda: Phase(1, 0.0), "more than 0 s"),
        (lambda: Gap(2, 12.0, 11.0), "at least its minimum"),
        (lambda: Gap(2, 12.0, 20.5), "whole number"),
        (lambda: RunDesign("x", None, ((3, 0),), 10.0, None, True), "repetitions"),
        (lambda: RunDesign("x", None, ((3, 1), (3, 2)), 10.0, None, True), "listed twice"),
        (lambda: RunDesign("x", None, ((3, 1),), -1.0, None, True), "more than 0 s"),
        (lambda: RunDesign("x", None, (), 10.0, None, True), "no start"),
        (lambda: RunDesign(" ", None, ((3, 1),), 10.0, None, True), "name"),
        (lambda: StimulusConfig("Trigger", (FIXED, FIXED)), "Two designs"),
    ],
)
def test_invalid_designs_raise(make: object, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        make()  # type: ignore[operator]


def test_an_impossible_shuffle_raises() -> None:
    lopsided = RunDesign("x", None, ((3, 5), (4, 1)), 10.0, None, True, max_in_a_row=1)

    with pytest.raises(ValueError, match="in a row"):
        draw_run(lopsided, 0, 1)


def test_due_steps_on_time_late_and_skipped() -> None:
    times = (0.0, 5.0, 15.0, 27.0)

    assert due_steps(times, 0, 0.0) == range(0, 1)
    assert due_steps(times, 1, 4.9) == range(1, 1)
    assert due_steps(times, 1, 5.03) == range(1, 2)
    assert list(due_steps(times, 2, 30.0)) == [2, 3]
    assert due_steps(times, 4, 100.0) == range(4, 4)


def test_pair_counts_count_trial_after_trial_within_runs() -> None:
    run = (Step(1, 5, False), Step(3, 10, True), Step(2, 12, False), Step(4, 10, True))
    other = (Step(4, 10, True), Step(4, 10, True), Step(3, 10, True))

    assert pair_counts([run, other]) == {(3, 4): 1, (4, 4): 1, (4, 3): 1}


def test_balanced_seed_finds_a_session_with_every_pair() -> None:
    seed = balanced_seed(RANDOM, 3, 0)

    assert seed is not None
    assert balanced(RANDOM, [draw_run(RANDOM, seed, run) for run in (1, 2, 3)])
    assert balanced_seed(RANDOM, 3, seed) == seed
    assert not any(
        balanced(RANDOM, [draw_run(RANDOM, earlier, run) for run in (1, 2, 3)])
        for earlier in range(seed)
    )


def test_a_fixed_order_design_is_never_balanced() -> None:
    assert balanced_seed(FIXED, 3, 0) is None
