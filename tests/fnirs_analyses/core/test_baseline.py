"""Tests for core/baseline.py: the rules and when they resolve."""

from __future__ import annotations

import pytest

from fnirs_analyses.core.baseline import (
    BaselineMarkers,
    BaselineWindow,
    FirstSeconds,
    baseline_rule_from_dict,
    resolve,
)
from fnirs_analyses.core.events import Marker, MarkerEntry, MarkerMap, Role

MARKERS = MarkerMap(
    (
        MarkerEntry("1", "start", Role.BASELINE),
        MarkerEntry("2", "rest", Role.REST),
        MarkerEntry("3", "task A", Role.TASK),
        MarkerEntry("4", "settle", Role.BASELINE),
    )
)


def markers(*pairs: tuple[float, str]) -> tuple[Marker, ...]:
    return tuple(Marker(time, value) for time, value in pairs)


@pytest.mark.parametrize(
    ("first_time", "window"),
    [(None, None), (0.0, BaselineWindow(0.0, 20.0)), (5.0, BaselineWindow(5.0, 25.0))],
)
def test_first_seconds(first_time: float | None, window: BaselineWindow | None) -> None:
    assert resolve(FirstSeconds(20.0), first_time, (), MarkerMap()) == window


def test_first_seconds_needs_a_positive_length() -> None:
    with pytest.raises(ValueError, match="length > 0 s"):
        FirstSeconds(0.0)


def test_baseline_markers_resolve_once_the_next_other_marker_exists() -> None:
    assert resolve(BaselineMarkers(), 0.0, (), MARKERS) is None
    assert resolve(BaselineMarkers(), 0.0, markers((2.0, "1")), MARKERS) is None

    window = resolve(BaselineMarkers(), 0.0, markers((2.0, "1"), (22.0, "3")), MARKERS)

    assert window == BaselineWindow(2.0, 22.0)


def test_markers_before_the_baseline_marker_are_skipped() -> None:
    found = markers((0.0, "2"), (5.0, "1"), (25.0, "2"))

    assert resolve(BaselineMarkers(), 0.0, found, MARKERS) == BaselineWindow(5.0, 25.0)


def test_consecutive_baseline_markers_form_one_baseline() -> None:
    found = markers((0.0, "1"), (10.0, "4"), (15.0, "1"), (30.0, "3"))

    assert resolve(BaselineMarkers(), 0.0, found, MARKERS) == BaselineWindow(0.0, 30.0)


def test_a_later_baseline_marker_after_a_task_marker_does_not_extend_it() -> None:
    found = markers((0.0, "1"), (20.0, "3"), (300.0, "1"), (330.0, "2"))

    assert resolve(BaselineMarkers(), 0.0, found, MARKERS) == BaselineWindow(0.0, 20.0)


def test_a_non_baseline_marker_at_the_same_time_does_not_end_it() -> None:
    assert resolve(BaselineMarkers(), 0.0, markers((2.0, "1"), (2.0, "3")), MARKERS) is None
    found = markers((2.0, "1"), (2.0, "3"), (12.0, "2"))

    assert resolve(BaselineMarkers(), 0.0, found, MARKERS) == BaselineWindow(2.0, 12.0)


def test_an_unmapped_marker_ends_it() -> None:
    found = markers((0.0, "1"), (8.0, "99"))

    assert resolve(BaselineMarkers(), 0.0, found, MARKERS) == BaselineWindow(0.0, 8.0)


def test_a_map_without_a_baseline_role_never_resolves() -> None:
    marker_map = MarkerMap((MarkerEntry("2", "rest", Role.REST),))

    assert resolve(BaselineMarkers(), 0.0, markers((0.0, "2"), (9.0, "2")), marker_map) is None
    assert resolve(BaselineMarkers(), 0.0, markers((0.0, "1"), (9.0, "2")), MarkerMap()) is None


@pytest.mark.parametrize("rule", [FirstSeconds(12.5), BaselineMarkers()])
def test_rules_round_trip(rule: FirstSeconds | BaselineMarkers) -> None:
    assert baseline_rule_from_dict(rule.to_dict()) == rule


def test_an_unknown_kind_raises() -> None:
    with pytest.raises(ValueError, match="Unknown baseline rule kind 'protocol'"):
        baseline_rule_from_dict({"kind": "protocol"})


def test_describe() -> None:
    assert FirstSeconds(20.0).describe() == "first 20 s"
    assert FirstSeconds(12.5).describe() == "first 12.5 s"
    assert BaselineMarkers().describe() == "baseline markers"
    assert BaselineMarkers().to_dict() == {"kind": "baseline_markers"}
    assert BaselineWindow(0.0, 20.0).describe() == "0.0–20.0 s"
