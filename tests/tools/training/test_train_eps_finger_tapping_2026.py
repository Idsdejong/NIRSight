"""Tests for tools/training/train_eps_finger_tapping_2026.py: the late rests after a still."""

from __future__ import annotations

from fnirs_analyses.core.events import Marker
from tools.datasets.failed_attempt_own import MARKERS
from tools.training.train_eps_finger_tapping_2026 import LATE_REST, with_late_rests


def test_a_late_rest_starts_ten_seconds_before_the_end_of_a_rest_after_a_still() -> None:
    markers = (
        Marker(0.0, "1"),
        Marker(30.0, "9"),
        Marker(40.0, "2"),
        Marker(56.0, "3"),
        Marker(66.0, "2"),
        Marker(80.0, "8"),
    )

    result = with_late_rests(markers, MARKERS, 10.0)

    assert result == (*markers[:3], Marker(46.0, LATE_REST), *markers[3:])


def test_a_short_rest_after_a_still_is_late_rest_from_its_start() -> None:
    markers = (Marker(0.0, "9"), Marker(10.0, "2"), Marker(16.0, "4"))

    assert with_late_rests(markers, MARKERS, 10.0)[2] == Marker(10.0, LATE_REST)


def test_a_rest_after_a_still_with_nothing_after_it_gets_none() -> None:
    markers = (Marker(0.0, "9"), Marker(10.0, "2"))

    assert with_late_rests(markers, MARKERS, 10.0) == markers
