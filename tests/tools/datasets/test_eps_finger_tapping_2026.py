"""Tests for tools/datasets/eps_finger_tapping_2026.py: the cycles of the random run, and the
dataset."""

from __future__ import annotations

from collections import Counter
from itertools import pairwise
from pathlib import Path

from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.stimulus import draw_run, run_seconds
from fnirs_analyses.session.dataset import load_config, new_dataset
from fnirs_analyses.session.stimulus import load_designs
from tools.datasets.eps_finger_tapping_2026 import DESIGNS, FIXED_ORDER, PILOT, RANDOM, configure
from tools.datasets.failed_attempt_own import MARKERS, RESTING_STATE

CYCLE_COUNTS = {3: 2, 4: 1, 5: 1, 6: 1, 7: 1, 9: 3}


def test_every_cycle_holds_three_still_two_thumb_and_one_of_each_other_finger() -> None:
    for seed in range(20):
        cues = [step.value for step in draw_run(RANDOM, seed, 1) if step.cue]

        assert len(cues) == 27
        for start in range(0, 27, 9):
            assert Counter(cues[start : start + 9]) == CYCLE_COUNTS
        assert all(a != b for a, b in pairwise(cues))


def test_the_pilot_is_one_cycle_and_the_run_about_twelve_minutes() -> None:
    assert Counter(step.value for step in draw_run(PILOT, 1, 1) if step.cue) == CYCLE_COUNTS
    assert 30 + 270 + 27 * 12 + 30 <= run_seconds(draw_run(RANDOM, 1, 1)) <= 30 + 270 + 27 * 20 + 30


def test_a_rest_follows_the_last_trial_before_the_final_rest() -> None:
    for design in (RANDOM, PILOT):
        steps = draw_run(design, 1, 1)

        assert steps[-3].cue and [step.value for step in steps[-2:]] == [2, 8]


def test_the_initial_and_final_rests_show_text_but_the_resting_state_the_cross() -> None:
    for design in (RANDOM, PILOT, FIXED_ORDER):
        steps = draw_run(design, 1, 1)

        assert (steps[0].text, steps[-1].text) == ("INITIAL REST", "FINAL REST")
    assert draw_run(RESTING_STATE, 1, 1)[0].text is None


def test_configure_fills_a_dataset_made_in_the_app_once(tmp_path: Path) -> None:
    dataset = new_dataset(tmp_path, "sara", "motor")

    configure(tmp_path, "sara")

    config = load_config(dataset)
    assert config.task == "motor"
    assert config.settings.markers == MARKERS
    assert config.settings.baseline_rule == BaselineMarkers()
    assert load_designs(dataset) == DESIGNS
    assert configure(tmp_path, "sara") == [
        "Kept the marker map in its nirsight.json",
        "Kept its stimulus.json",
    ]
