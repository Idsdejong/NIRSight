"""Tests for tools/datasets/failed_attempt_own.py: the marker map, the designs, and the dataset."""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import Role
from fnirs_analyses.core.stimulus import TrialOrder, draw_run, run_seconds
from fnirs_analyses.session.dataset import list_datasets, load_config
from fnirs_analyses.session.stimulus import load_designs, save_designs
from tools.datasets.failed_attempt_own import (
    ANY_REST_VS_TAPPING,
    DESIGNS,
    FIXED_ORDER,
    MARKERS,
    PILOT,
    RANDOM,
    REST_VS_TAPPING,
    RESTING_STATE,
    create,
    pair_table,
)


def test_the_marker_map_names_every_value_and_rests_on_the_cued_trials() -> None:
    assert [entry.value for entry in MARKERS.entries] == [str(v) for v in range(1, 10)]
    assert MARKERS.values_with_role(Role.BASELINE) == ("1",)
    assert MARKERS.values_with_role(Role.REST) == ("9",)
    assert MARKERS.values_with_role(Role.TASK) == ("3", "4", "5", "6", "7")
    assert MARKERS.name("9") == "still"
    assert MARKERS.name("2") == "rest"


def test_every_design_draws_and_names_only_mapped_values() -> None:
    mapped = {int(entry.value) for entry in MARKERS.entries}
    for design in DESIGNS.designs:
        steps = draw_run(design, 1, 1)

        assert {step.value for step in steps} <= mapped


def test_the_run_lengths_follow_the_protocol() -> None:
    assert len(draw_run(RANDOM, 1, 1)) == 49
    assert 30 + 240 + 23 * 12 + 30 <= run_seconds(draw_run(RANDOM, 1, 1)) <= 30 + 240 + 23 * 20 + 30
    assert sum(step.cue for step in draw_run(PILOT, 1, 1)) == 12
    assert run_seconds(draw_run(FIXED_ORDER, 1, 1)) == 350.0
    assert run_seconds(draw_run(RESTING_STATE, 1, 1)) == 302.0


def test_create_makes_the_dataset_once_and_keeps_a_hand_edit(tmp_path: Path) -> None:
    lines = create(tmp_path, "own")

    dataset = tmp_path / "own"
    assert list_datasets(tmp_path) == [dataset]
    config = load_config(dataset)
    assert config.settings.markers == MARKERS
    assert config.settings.baseline_rule == BaselineMarkers()
    assert load_designs(dataset) == DESIGNS
    assert lines[0].startswith("Created")
    edited = type(DESIGNS)("Other", DESIGNS.designs[:1])
    save_designs(dataset, edited)

    assert create(tmp_path, "own") == [f"{dataset} exists", "Kept its stimulus.json"]
    assert load_designs(dataset) == edited


def test_the_pair_table_has_a_row_and_column_per_condition() -> None:
    lines = pair_table(RANDOM, 1, 3)

    assert len(lines) == 7
    assert lines[0].split() == ["thumb", "index", "middle", "ring", "little", "still"]
    total = sum(int(cell) for line in lines[1:] for cell in line.split()[1:])
    assert total == 3 * 23


def test_the_random_runs_use_rounds_that_never_repeat_a_cue() -> None:
    assert RANDOM.order is TrialOrder.ROUNDS and RANDOM.max_in_a_row == 1
    assert PILOT.order is TrialOrder.ROUNDS and PILOT.max_in_a_row == 1
    assert FIXED_ORDER.order is RESTING_STATE.order is TrialOrder.LISTED
    lines = pair_table(RANDOM, 1, 3)
    diagonal = [int(line.split()[index]) for index, line in enumerate(lines[1:], start=1)]

    assert diagonal == [0] * 6


def test_rest_vs_tapping_rests_on_the_cued_trials_only() -> None:
    assert REST_VS_TAPPING.index_of("still") == 0
    for finger in ("thumb", "index", "middle", "ring", "little"):
        assert REST_VS_TAPPING.index_of(finger) == 1
    for name in ("rest", "initial rest", "final rest"):
        assert REST_VS_TAPPING.index_of(name) == NO_CLASS


def test_any_rest_vs_tapping_rests_on_the_cued_trials_and_the_rests_between() -> None:
    for name in ("still", "rest"):
        assert ANY_REST_VS_TAPPING.index_of(name) == 0
    for finger in ("thumb", "index", "middle", "ring", "little"):
        assert ANY_REST_VS_TAPPING.index_of(finger) == 1
    for name in ("initial rest", "final rest"):
        assert ANY_REST_VS_TAPPING.index_of(name) == NO_CLASS
    assert ANY_REST_VS_TAPPING.names == REST_VS_TAPPING.names
