"""Feeds that hand a source's chunks to the session.

``SourceReader`` polls on its own thread into an unbounded queue, so a slow session step never
makes the source drop data; the status shows the queue length and why reading stopped.
``SyncFeed`` polls once per ``drain()`` on the caller's thread, for tests and batch runs.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import replace

from fnirs_analyses.sources.base import Chunk, FeedStatus, Source, SourceInfo

logger = logging.getLogger(__name__)


class SourceReader:
    """Polls a source on its own thread into an unbounded queue; owns and closes the source.

    Each chunk is stamped with ``clock()`` when it arrives. Reading stops when the source is
    exhausted, when ``close()`` is called, or when a poll raises; chunks already received stay
    drainable.
    """

    def __init__(
        self,
        source: Source,
        *,
        poll_interval_seconds: float = 0.01,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._source = source
        self._poll_interval_seconds = poll_interval_seconds
        self._clock = clock
        self._queue: queue.SimpleQueue[Chunk] = queue.SimpleQueue()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._newest_time: float | None = None
        self._error: str | None = None
        self._source_done = False
        self._closed = False
        self._thread = threading.Thread(
            target=self._run, name=f"SourceReader {source.info.name}", daemon=True
        )

    @property
    def info(self) -> SourceInfo:
        """Return what the source provides."""
        return self._source.info

    def start(self) -> None:
        """Start the reading thread."""
        self._thread.start()

    def drain(self) -> list[Chunk]:
        """Return the chunks received since the last call, oldest first."""
        chunks = []
        while True:
            try:
                chunks.append(self._queue.get_nowait())
            except queue.Empty:
                return chunks

    def status(self) -> FeedStatus:
        """Return the queue length, the newest sample time, any error and exhaustion."""
        with self._lock:
            queue_length = self._queue.qsize()
            return FeedStatus(
                queue_length=queue_length,
                newest_time=self._newest_time,
                error=self._error,
                exhausted=self._source_done and queue_length == 0,
            )

    def close(self, timeout_seconds: float = 2.0) -> None:
        """Stop the thread, wait up to ``timeout_seconds`` for it, then close the source."""
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout_seconds)
        self._source.close()

    def __enter__(self) -> SourceReader:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _run(self) -> None:
        # A thread boundary: any error ends reading and goes to the status for the session to show.
        try:
            self._read_until_done()
        except Exception as error:
            logger.exception("Reading %s failed", self._source.info.name)
            with self._lock:
                self._error = f"{type(error).__name__}: {error}"

    def _read_until_done(self) -> None:
        while not self._stop.is_set():
            self._poll()
            if self._source.exhausted:
                with self._lock:
                    self._source_done = True
                return
            self._stop.wait(self._poll_interval_seconds)

    def _poll(self) -> None:
        # Under the lock, so a status read after a poll shows its chunk: what the source says it
        # has released is never ahead of the status. A poll doesn't block, so neither does status.
        with self._lock:
            chunk = self._source.poll()
            if chunk.is_empty:
                return
            if len(chunk.times):
                self._newest_time = float(chunk.times[-1])
            self._queue.put(replace(chunk, arrival_time=self._clock()))


class SyncFeed:
    """A feed without a thread: ``drain()`` polls once. For tests and batch; errors propagate."""

    def __init__(self, source: Source, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._source = source
        self._clock = clock
        self._newest_time: float | None = None

    @property
    def info(self) -> SourceInfo:
        """Return what the source provides."""
        return self._source.info

    def drain(self) -> list[Chunk]:
        """Poll the source once; return ``[]`` or the stamped chunk."""
        chunk = self._source.poll()
        if chunk.is_empty:
            return []
        if len(chunk.times):
            self._newest_time = float(chunk.times[-1])
        return [replace(chunk, arrival_time=self._clock())]

    def status(self) -> FeedStatus:
        """Return the newest sample time and whether the source is exhausted; no queue here."""
        return FeedStatus(newest_time=self._newest_time, exhausted=self._source.exhausted)

    def close(self) -> None:
        """Close the source."""
        self._source.close()
