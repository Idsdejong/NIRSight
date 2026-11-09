"""Tests for sources/reader.py: the reading thread and the synchronous feed."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.sources.base import Chunk, SourceInfo
from fnirs_analyses.sources.file import MAX_SPEED, FileSource
from fnirs_analyses.sources.reader import SourceReader, SyncFeed
from tests.fnirs_analyses import helpers

INFO = SourceInfo(
    name="scripted",
    kind="lsl",
    channels=describe_channels(["S1_D1 760", "S1_D1 850"]),
    sfreq=4.0,
    montage=None,
    marker_source=None,
    length_seconds=None,
)


class ScriptedSource:
    """Returns the given chunks one per poll, then raises ``error`` or, without one, ends.

    With ``endless``, it returns empty chunks forever instead of ending.
    """

    def __init__(
        self, chunks: Sequence[Chunk], error: Exception | None = None, endless: bool = False
    ) -> None:
        self.info = INFO
        self.polls = 0
        self.closed = False
        self._chunks = list(chunks)
        self._error = error
        self._endless = endless

    @property
    def exhausted(self) -> bool:
        return not self._chunks and self._error is None and not self._endless

    def poll(self) -> Chunk:
        self.polls += 1
        if self._chunks:
            return self._chunks.pop(0)
        if self._error is not None:
            raise self._error
        return Chunk.empty(2)

    def close(self) -> None:
        self.closed = True


def samples(*times: float) -> Chunk:
    return Chunk(np.array(times), np.ones((len(times), 2)), np.empty(0), np.empty(0, np.str_))


def test_all_chunks_arrive_in_order_stamped_by_the_clock() -> None:
    chunks = [samples(0.0, 0.25), Chunk.empty(2), samples(0.5)]
    reader = SourceReader(ScriptedSource(chunks), clock=helpers.FakeClock(42.0))

    with reader:
        helpers.wait_for(lambda: reader.status().queue_length == 2)
        status = reader.status()
        received = reader.drain()

    assert [chunk.times.tolist() for chunk in received] == [[0.0, 0.25], [0.5]]
    assert [chunk.arrival_time for chunk in received] == [42.0, 42.0]
    assert status.newest_time == 0.5
    assert status.error is None
    assert not status.exhausted


def test_exhaustion_stops_the_thread_and_shows_after_the_drain() -> None:
    source = ScriptedSource([samples(0.0)])
    reader = SourceReader(source)

    with reader:
        helpers.wait_for(lambda: reader.status().queue_length == 1)
        polls = source.polls
        time.sleep(0.05)
        assert source.polls == polls
        assert not reader.status().exhausted
        reader.drain()
        assert reader.status().exhausted


def test_an_error_goes_to_the_status_and_earlier_chunks_still_drain() -> None:
    source = ScriptedSource([samples(0.0), samples(0.25)], error=RuntimeError("device lost"))
    reader = SourceReader(source)

    with reader:
        helpers.wait_for(lambda: reader.status().error is not None)
        status = reader.status()
        received = reader.drain()

    assert status.error == "RuntimeError: device lost"
    assert status.queue_length == 2
    assert not status.exhausted
    assert len(received) == 2


class GatedSource(ScriptedSource):
    """A source whose ``poll()`` waits for ``release``; ``polling`` is set once one has begun."""

    def __init__(self, chunks: Sequence[Chunk]) -> None:
        super().__init__(chunks)
        self.polling = threading.Event()
        self.release = threading.Event()

    def poll(self) -> Chunk:
        self.polling.set()
        self.release.wait(5.0)
        return super().poll()


def test_the_status_waits_for_the_chunk_of_a_poll_under_way() -> None:
    source = GatedSource([samples(0.0, 0.25)])
    reader = SourceReader(source)

    with reader, ThreadPoolExecutor(1) as pool:
        assert source.polling.wait(5.0)
        status = pool.submit(reader.status)
        with pytest.raises(TimeoutError):
            status.result(timeout=0.05)
        source.release.set()

        assert status.result(timeout=5.0).newest_time == 0.25


def test_close_stops_polling_and_closes_the_source() -> None:
    source = ScriptedSource([], endless=True)
    reader = SourceReader(source, poll_interval_seconds=0.001)
    reader.start()
    helpers.wait_for(lambda: source.polls > 3)

    reader.close()
    polls = source.polls
    time.sleep(0.05)

    assert source.polls == polls
    assert source.closed
    reader.close()


def test_close_without_start_closes_the_source() -> None:
    source = ScriptedSource([])

    SourceReader(source).close()

    assert source.closed


def test_a_file_source_at_max_speed_delivers_the_whole_recording() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=2))
    reader = SourceReader(FileSource(recording, speed=MAX_SPEED))
    received: list[Chunk] = []

    def drained_everything() -> bool:
        received.extend(reader.drain())
        return reader.status().exhausted

    with reader:
        helpers.wait_for(drained_everything)

    assert reader.info.name == recording.name
    np.testing.assert_array_equal(np.concatenate([c.times for c in received]), recording.times)
    assert sum(len(c.marker_times) for c in received) == len(recording.markers)


def test_sync_feed_polls_once_per_drain() -> None:
    source = ScriptedSource([Chunk.empty(2), samples(0.0, 0.25)])
    feed = SyncFeed(source, clock=helpers.FakeClock(7.0))

    first = feed.drain()
    second = feed.drain()

    assert first == []
    assert len(second) == 1
    assert second[0].arrival_time == 7.0
    assert feed.status().newest_time == 0.25
    assert feed.status().exhausted
    assert feed.info is INFO
    feed.close()
    assert source.closed


def test_sync_feed_lets_errors_propagate() -> None:
    feed = SyncFeed(ScriptedSource([], error=RuntimeError("device lost")))

    with pytest.raises(RuntimeError, match="device lost"):
        feed.drain()


@pytest.mark.data
def test_s01r1_replays_completely(s01_nirs: Callable[[int], Path]) -> None:
    feed = SyncFeed(FileSource(read_nirs(s01_nirs(1)), speed=MAX_SPEED))

    chunks = feed.drain()

    assert sum(len(chunk.times) for chunk in chunks) == 1367
    assert sum(len(chunk.marker_times) for chunk in chunks) == 33
    assert feed.status().exhausted
    assert feed.drain() == []
