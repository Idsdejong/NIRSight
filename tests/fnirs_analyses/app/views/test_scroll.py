"""The signal window's smooth scroll: steady steps between snapshots, a short lag, no overshoot."""

from __future__ import annotations

import numpy as np

from fnirs_analyses.app.views.signals.scroll import MAX_LAG_SECONDS, Scroll

RATE_HZ = 3.91  # the finger-tapping recordings' sample rate
POLL_SECONDS = 0.1  # the window's snapshot timer
FRAME_SECONDS = 1 / 60


def _glide(seconds: float, *, stop_at: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return frame times and shown ends for live data at ``RATE_HZ``, polled every 100 ms;
    the data stop at ``stop_at``."""
    scroll = Scroll()
    frames, shown = [], []
    polled = -1.0
    for wall in np.arange(0.0, seconds, FRAME_SECONDS):
        if wall - polled >= POLL_SECONDS:
            polled = wall
            arrived = min(wall, stop_at) if stop_at is not None else wall
            newest = np.floor(arrived * RATE_HZ) / RATE_HZ
            scroll.update(newest, wall, running=stop_at is None or wall < stop_at)
        frames.append(wall)
        shown.append(scroll.at(wall))
    return np.array(frames), np.array(shown)


def test_scroll_moves_steadily_a_short_lag_behind() -> None:
    frames, shown = _glide(20.0)
    steady = frames > 5
    steps = np.diff(shown[steady])
    # A sample is 0.256 s apart; without the glide each frame jumps 0 or 0.256 s.
    assert steps.min() >= 0
    assert steps.max() < 0.04
    lag = frames[steady] - shown[steady]
    assert lag.max() <= MAX_LAG_SECONDS + POLL_SECONDS
    assert lag.mean() < 0.6


def test_scroll_never_passes_the_newest_sample_and_settles_on_it() -> None:
    frames, shown = _glide(12.0, stop_at=8.0)
    newest_at_stop = np.floor(8.0 * RATE_HZ) / RATE_HZ
    assert shown.max() <= newest_at_stop
    assert shown[-1] == newest_at_stop


def test_scroll_jumps_on_a_seek_and_starts_at_the_newest() -> None:
    scroll = Scroll()
    scroll.update(5.0, 0.0, running=True)
    assert scroll.at(0.0) == 5.0
    scroll.update(5.25, 0.25, running=True)
    scroll.at(0.26)
    scroll.update(60.0, 0.3, running=True)  # a seek forward
    assert scroll.at(0.31) == 60.0
    scroll.update(10.0, 0.4, running=True)  # a restart
    assert scroll.at(0.41) == 10.0
    scroll.update(10.0, 0.5, running=False)
    assert scroll.at(0.51) == 10.0 and not scroll.running
