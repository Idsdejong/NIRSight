"""Tests for session/pending.py: bounded takes and the feed status with the queued chunks."""

from __future__ import annotations

import pytest

from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.pending import PendingChunks
from fnirs_analyses.sources.base import FeedStatus
from tests.fnirs_analyses import helpers


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


def test_a_take_stops_once_the_samples_reach_the_limit(recording: Recording) -> None:
    pending = PendingChunks(20)
    pending.add(helpers.recording_chunks(recording, [8] * 60))

    taken = pending.take()

    assert [len(chunk.times) for chunk in taken] == [8, 8, 8]
    assert len(pending) == 57


def test_a_take_gives_at_least_one_chunk(recording: Recording) -> None:
    pending = PendingChunks(1)
    pending.add(helpers.recording_chunks(recording, [480]))

    assert len(pending.take()) == 1
    assert pending.take() == []


def test_queued_chunks_count_in_the_status(recording: Recording) -> None:
    pending = PendingChunks(8)
    pending.add(helpers.recording_chunks(recording, [8] * 60))
    pending.take()

    status = pending.status(FeedStatus(queue_length=2, exhausted=True))

    assert status == FeedStatus(queue_length=61, exhausted=False)
    pending.add([])
    while pending.take():
        pass
    assert pending.status(FeedStatus(exhausted=True)).exhausted


def test_the_limit_must_be_positive() -> None:
    with pytest.raises(ValueError, match="max_samples must be ≥ 1"):
        PendingChunks(0)
