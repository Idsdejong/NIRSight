"""Tests for core/stimulus.py: the random and fixed-order draws, the JSON round trip, invalid
designs, due steps and the pair balance."""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise

import pytest

from fnirs_analyses.core.stimulus import (
    VERSION,
    Gap,
    Phase,
    RunDesign,
    Step,
    StimulusConfig,
    TrialOrder,
    balanced,
    balanced_seed,
    draw_run,
    due_steps,
    onsets,
    pair_counts,
    required_pairs,
    run_seconds,
)

RANDOM = RunDesign(
    "random",
    Phase(1, 30.0),
    tuple((value, 4) for value in (3, 4, 5, 6, 7, 9)),
    10.0,
    Gap(2, 12.0, 20.0),
    order=TrialOrder.SHUFFLED,
    max_in_a_row=2,
    end=Phase(8, 30.0),
)
FIXED = RunDesign(
    "fixed",
    Phase(1, 20.0),
    tuple((value, 3) for value in (3, 4, 5, 6, 7)),
    10.0,
    Gap(2, 10.0, 10.0),
    order=TrialOrder.LISTED,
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


def test_the_shuffled_draw_is_pinned() -> None:
    steps = draw_run(RANDOM, 7, 1)

    assert [step.value for step in steps if step.cue] == [
        7, 9, 5, 3, 5, 6, 7, 9, 3, 4, 4, 3, 5, 5, 4, 6, 7, 3, 4, 7, 9, 6, 9, 6
    ]  # fmt: skip
    assert [step.seconds for step in steps if not step.cue and step.value == 2] == [
        13, 19, 20, 15, 16, 15, 16, 16, 19, 13, 16, 18, 15, 16, 18, 16, 16, 12, 12, 15, 14, 13, 16
    ]  # fmt: skip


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
    rest = RunDesign("rest", Phase(1, 300.0), (), 10.0, None, TrialOrder.LISTED, end=Phase(8, 2.0))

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
        (lambda: RunDesign("x", None, ((3, 0),), 10.0, None, TrialOrder.SHUFFLED), "repetitions"),
        (
            lambda: RunDesign("x", None, ((3, 1), (3, 2)), 10.0, None, TrialOrder.SHUFFLED),
            "listed twice",
        ),
        (lambda: RunDesign("x", None, ((3, 1),), -1.0, None, TrialOrder.SHUFFLED), "more than 0 s"),
        (lambda: RunDesign("x", None, (), 10.0, None, TrialOrder.SHUFFLED), "no start"),
        (lambda: RunDesign(" ", None, ((3, 1),), 10.0, None, TrialOrder.SHUFFLED), "name"),
        (lambda: StimulusConfig("Trigger", (FIXED, FIXED)), "Two designs"),
    ],
)
def test_invalid_designs_raise(make: object, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        make()  # type: ignore[operator]


def test_an_impossible_shuffle_raises() -> None:
    lopsided = RunDesign(
        "x", None, ((3, 5), (4, 1)), 10.0, None, TrialOrder.SHUFFLED, max_in_a_row=1
    )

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


ROUNDS = replace(RANDOM, name="rounds", order=TrialOrder.ROUNDS, max_in_a_row=1)


def test_rounds_give_every_condition_once_per_round() -> None:
    for seed in range(20):
        cues = [step.value for step in draw_run(ROUNDS, seed, 1) if step.cue]

        assert len(cues) == 24
        for start in range(0, 24, 6):
            assert sorted(cues[start : start + 6]) == [3, 4, 5, 6, 7, 9]
        assert all(a != b for a, b in pairwise(cues))


def test_rounds_draw_the_same_order_for_the_same_seed_and_run() -> None:
    assert draw_run(ROUNDS, 3, 2) == draw_run(ROUNDS, 3, 2)
    assert draw_run(ROUNDS, 3, 2) != draw_run(ROUNDS, 3, 1)


def test_unequal_repetitions_share_out_over_the_rounds() -> None:
    design = replace(ROUNDS, conditions=((3, 4), (4, 2), (9, 6)), gap=None, end=None)

    for seed in range(20):
        cues = [step.value for step in draw_run(design, seed, 1) if step.cue]

        assert len(cues) == 12
        assert sorted(cues[:6]) == sorted(cues[6:]) == [3, 3, 4, 9, 9, 9]
        assert all(a != b for a, b in pairwise(cues))


def test_gap_after_last_puts_one_rest_before_the_end_only() -> None:
    design = replace(RANDOM, gap_after_last=True)

    steps = draw_run(design, 7, 1)

    plain = draw_run(RANDOM, 7, 1)
    assert len(steps) == len(plain) + 1
    assert steps[0] == plain[0] and steps[1].cue  # no rest before the first trial
    assert [step.value for step in steps if step.cue] == [step.value for step in plain if step.cue]
    assert steps[-3].cue and steps[-1] == Step(8, 30.0, False)
    assert steps[-2].value == 2 and not steps[-2].cue and 12.0 <= steps[-2].seconds <= 20.0
    assert RunDesign.from_dict(design.to_dict()) == design
    assert draw_run(replace(FIXED, gap_after_last=True), 0, 1) == draw_run(FIXED, 0, 1)


def test_a_phase_text_shows_on_its_step_and_round_trips() -> None:
    design = replace(FIXED, start=Phase(1, 20.0, "INITIAL REST"), end=Phase(8, 20.0, "FINAL REST"))

    steps = draw_run(design, 0, 1)

    assert steps[0] == Step(1, 20.0, False, "INITIAL REST")
    assert steps[-1] == Step(8, 20.0, False, "FINAL REST")
    assert all(step.text is None for step in steps[1:-1])
    assert RunDesign.from_dict(design.to_dict()) == design
    assert "text" not in FIXED.to_dict()["start"]  # type: ignore[operator]


def test_an_empty_or_odd_phase_text_is_refused() -> None:
    with pytest.raises(ValueError, match="text is empty"):
        Phase(1, 20.0, " ")
    with pytest.raises(ValueError, match="must be text"):
        Phase.from_dict({"value": 1, "seconds": 20, "text": 3}, "The start")


def test_a_cue_text_shows_on_its_cues_only_and_round_trips() -> None:
    design = replace(RANDOM, cue_texts=((9, "+"),))

    steps = draw_run(design, 7, 1)

    cues = [step for step in steps if step.cue]
    assert all(step.text == "+" for step in cues if step.value == 9)
    assert all(step.text is None for step in cues if step.value != 9)
    assert [step.value for step in steps] == [step.value for step in draw_run(RANDOM, 7, 1)]
    assert RunDesign.from_dict(design.to_dict()) == design
    assert design.to_dict()["conditions"][-1] == {"value": 9, "repetitions": 4, "text": "+"}  # type: ignore[index]
    assert "text" not in RANDOM.to_dict()["conditions"][-1]  # type: ignore[index]


@pytest.mark.parametrize(
    ("cue_texts", "match"),
    [
        (((8, "+"),), "not a condition"),
        (((9, " "),), "text is empty"),
        (((9, "+"), (9, "-")), "two"),
    ],
)
def test_a_bad_cue_text_is_refused(cue_texts: tuple[tuple[int, str], ...], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        replace(RANDOM, cue_texts=cue_texts)


def test_repetitions_without_a_common_divisor_make_one_round() -> None:
    design = replace(FIXED, conditions=((3, 2), (4, 3)), gap=None, gap_around=False, end=None)

    assert [step.value for step in draw_run(design, 0, 1) if step.cue] == [3, 3, 4, 4, 4]


def test_an_unknown_order_lists_the_three() -> None:
    with pytest.raises(ValueError, match='"listed", "rounds", "shuffled"'):
        RunDesign("x", None, ((3, 1),), 10.0, None, "random")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="order must be one of"):
        RunDesign.from_dict(RANDOM.to_dict() | {"order": "blocks"})


def test_a_version_1_file_is_refused() -> None:
    data = StimulusConfig("Trigger", (RANDOM,)).to_dict() | {"version": 1}

    with pytest.raises(ValueError, match="version 1 is not supported"):
        StimulusConfig.from_dict(data)


def test_the_old_shuffle_key_is_unknown() -> None:
    data = {key: value for key, value in RANDOM.to_dict().items() if key != "order"}

    with pytest.raises(ValueError, match=r"unknown keys \['shuffle'\]"):
        RunDesign.from_dict(data | {"shuffle": True})


def test_required_pairs_for_the_three_orders() -> None:
    pairs = set(required_pairs(RANDOM))
    no_repeats = replace(RANDOM, max_in_a_row=1)

    assert len(pairs) == 36 and (3, 3) in pairs
    assert len(required_pairs(no_repeats)) == 30
    assert len(required_pairs(ROUNDS)) == 30
    assert len(required_pairs(replace(ROUNDS, max_in_a_row=2))) == 30
    assert set(required_pairs(FIXED)) == {
        (a, b) for a in range(3, 8) for b in range(3, 8) if a != b
    }


def test_balanced_seed_finds_a_rounds_session() -> None:
    seed = balanced_seed(ROUNDS, 3, 0)

    assert seed is not None
    assert balanced(ROUNDS, [draw_run(ROUNDS, seed, run) for run in (1, 2, 3)])
