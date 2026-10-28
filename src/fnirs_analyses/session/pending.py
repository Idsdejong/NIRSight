"""Pending chunks: what the feed has handed over but the session hasn't received yet.

A step receives at most ``max_samples`` (always at least one chunk), so a large backlog, from a
seek or a slow step, is processed over several short steps and snapshots keep coming. Chunk
invariance makes the result equal to receiving everything at once.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import replace

from fnirs_analyses.sources.base import Chunk, FeedStatus


class PendingChunks:
    """A queue of drained chunks, handed out at most ``max_samples`` samples per ``take()``."""

    def __init__(self, max_samples: int) -> None:
        if max_samples < 1:
            raise ValueError(f"PendingChunks: max_samples must be ≥ 1; got {max_samples}")
        self._max_samples = max_samples
        self._chunks: deque[Chunk] = deque()

    def __len__(self) -> int:
        return len(self._chunks)

    def add(self, chunks: Iterable[Chunk]) -> None:
        """Queue ``chunks``, oldest first."""
        self._chunks.extend(chunks)

    def take(self) -> list[Chunk]:
        """Return the oldest chunks until their samples reach ``max_samples``; at least one
        chunk while any is queued."""
        taken: list[Chunk] = []
        n_samples = 0
        while self._chunks and n_samples < self._max_samples:
            chunk = self._chunks.popleft()
            taken.append(chunk)
            n_samples += len(chunk.times)
        return taken

    def status(self, feed_status: FeedStatus) -> FeedStatus:
        """Return ``feed_status`` with the queued chunks counted in the queue, and exhausted only
        when none are queued."""
        return replace(
            feed_status,
            queue_length=feed_status.queue_length + len(self._chunks),
            exhausted=feed_status.exhausted and not self._chunks,
        )
