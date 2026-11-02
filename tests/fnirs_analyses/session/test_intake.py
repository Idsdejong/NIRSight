"""Tests for session/intake.py: the session axis, waiting markers, gaps, the received rate and
arrival times."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.core.events import Marker
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.sources.base import Chunk


def chunk(
    times: np.ndarray | list[float],
    markers: Sequence[tuple[float, str]] = (),
    n_channels: int = 2,
) -> Chunk:
    times = np.asarray(times, dtype=float)
    return Chunk(
        times=times,
        values=np.ones((len(times), n_channels)),
        marker_times=np.array([time for time, _ in markers], dtype=float),
        marker_values=np.array([value for _, value in markers], dtype=np.str_),
    )


def test_times_go_on_the_session_axis() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk(1000.0 + np.arange(8) / 4, markers=[(1000.5, "1")]))
    intake.receive(chunk(1002.0 + np.arange(4) / 4, markers=[(1002.25, "3")]))

    assert intake.origin == 1000.0
    np.testing.assert_array_equal(intake.raw.times, np.arange(12) / 4)
    assert intake.markers.markers == (Marker(0.5, "1"), Marker(2.25, "3"))
    assert intake.session_time(1003.0) == 3.0


def test_markers_before_the_first_sample_wait_for_it() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk([], markers=[(999.0, "1")]))

    assert intake.origin is None
    assert len(intake.markers) == 0
    assert intake.session_time(1000.0) is None

    intake.receive(chunk([1000.0, 1000.25], markers=[(1000.25, "2")]))

    assert intake.markers.markers == (Marker(-1.0, "1"), Marker(0.25, "2"))


def test_a_late_marker_is_inserted_in_time_order() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk(np.arange(8) / 4, markers=[(1.0, "2")]))
    intake.receive(chunk(2 + np.arange(4) / 4, markers=[(0.5, "1")]))

    assert intake.markers.markers == (Marker(0.5, "1"), Marker(1.0, "2"))


def test_a_step_over_one_and_a_half_periods_is_a_gap() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk([0.0, 0.25, 0.75, 1.125]))

    assert intake.gaps == 1


def test_a_gap_across_a_chunk_boundary_counts() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk([0.0, 0.25]))
    intake.receive(chunk([1.0, 1.25]))

    assert intake.gaps == 1


def test_received_rate_needs_two_samples() -> None:
    intake = Intake(2, 4.0)
    assert intake.received_rate_hz() is None

    intake.receive(chunk([0.0]))

    assert intake.received_rate_hz() is None


def test_received_rate_comes_from_the_newest_ten_seconds() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk(np.arange(80) / 4))
    assert intake.received_rate_hz() == pytest.approx(4.0)

    intake.receive(chunk(20 + np.arange(24) / 2))

    assert intake.received_rate_hz() == pytest.approx(2.0)


def test_times_that_do_not_increase_are_rejected() -> None:
    intake = Intake(2, 4.0)
    intake.receive(chunk([0.0, 0.25]))

    with pytest.raises(ValueError, match="History.append: times must increase"):
        intake.receive(chunk([0.25, 0.5]))


def test_an_empty_chunk_changes_nothing() -> None:
    intake = Intake(2, 4.0)
    intake.receive(chunk([0.0, 0.25]))

    intake.receive(Chunk.empty(2))

    assert len(intake.raw) == 2
    assert len(intake.markers) == 0
    assert intake.gaps == 0


def test_each_sample_gets_its_chunks_arrival_time() -> None:
    intake = Intake(2, 4.0)

    intake.receive(replace(chunk([0.0, 0.25, 0.5]), arrival_time=10.0))
    intake.receive(replace(chunk([0.75, 1.0]), arrival_time=11.5))

    np.testing.assert_array_equal(intake.arrival_times, [10.0, 10.0, 10.0, 11.5, 11.5])
    assert not intake.arrival_times.flags.writeable


def test_unstamped_chunks_arrive_at_nan() -> None:
    intake = Intake(2, 4.0)

    intake.receive(chunk([0.0, 0.25]))

    assert np.isnan(intake.arrival_times).all()
    assert len(intake.arrival_times) == 2


def test_a_markers_only_first_chunk_adds_no_arrival_time() -> None:
    intake = Intake(2, 4.0)

    intake.receive(replace(chunk([], markers=[(999.0, "1")]), arrival_time=5.0))
    intake.receive(replace(chunk([1000.0, 1000.25]), arrival_time=6.0))

    np.testing.assert_array_equal(intake.arrival_times, [6.0, 6.0])


def test_old_arrival_views_keep_their_values() -> None:
    intake = Intake(2, 4.0)
    intake.receive(replace(chunk(np.arange(4) / 4), arrival_time=1.0))
    early = intake.arrival_times

    intake.receive(replace(chunk(1 + np.arange(400) / 4), arrival_time=2.0))

    np.testing.assert_array_equal(early, [1.0] * 4)
