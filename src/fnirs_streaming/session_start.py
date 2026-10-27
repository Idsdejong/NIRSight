"""Hold a simulated session until its readers are connected.

LSL keeps no history: a reader receives only what is sent after it connects. In
the lab the order is natural (Aurora streams, the readers connect, then the
stimulus script sends trigger 1). The replay and mock streams copy that order
by waiting here before sending their first sample.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from typing import Protocol

START_MODES = ("enter", "consumers", "now")
"""``enter``: wait for Enter; ``consumers``: wait until every stream has a reader;
``now``: start at once."""


class _Outlet(Protocol):
    @property
    def has_consumers(self) -> bool: ...


def consumer_summary(outlets: Mapping[str, _Outlet]) -> str:
    """Return e.g. ``"data: connected · triggers: waiting"``."""
    return " · ".join(
        f"{name}: {'connected' if outlet.has_consumers else 'waiting'}"
        for name, outlet in outlets.items()
    )


def wait_for_start(
    outlets: Mapping[str, _Outlet],
    mode: str,
    poll_seconds: float = 0.5,
    read_line: Callable[[], str] = input,
) -> None:
    """Block until the session should start, printing which streams have readers.

    Ctrl+C raises KeyboardInterrupt as usual.
    """
    if mode not in START_MODES:
        raise SystemExit(f"START must be one of {START_MODES}, not {mode!r}")
    if mode == "now":
        return
    pressed = threading.Event()
    if mode == "enter":
        print("Connect Turbo-Satori, the monitor and the recorder, then press Enter.", flush=True)
        threading.Thread(target=lambda: (read_line(), pressed.set()), daemon=True).start()
    else:
        print("Starting once every stream has a reader.", flush=True)

    shown = None
    while True:
        summary = consumer_summary(outlets)
        if summary != shown:
            print(f"  {summary}", flush=True)
            shown = summary
        if mode == "enter" and pressed.is_set():
            break
        if mode == "consumers" and all(outlet.has_consumers for outlet in outlets.values()):
            break
        time.sleep(poll_seconds)
    print("Session started.", flush=True)
