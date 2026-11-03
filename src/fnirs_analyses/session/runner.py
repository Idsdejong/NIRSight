"""SessionRunner: runs a session on its own thread and publishes a snapshot after each step.

The GUI only calls ``submit()`` and reads ``latest``; the session's state changes on the runner
thread alone. The runner keeps stepping after the source finishes, so a view-preset or baseline
change can still recompute a finished replay. While the session is behind (chunks wait for a later
step, after a seek) it steps without waiting.
"""

from __future__ import annotations

import logging
import queue
import threading

from fnirs_analyses.session.commands import Command
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.snapshot import Snapshot

logger = logging.getLogger(__name__)


class SessionRunner:
    """Runs a session on its own thread: applies submitted commands, steps, publishes snapshots.

    An exception in a step ends the thread, closes the session (the reader and any capture) and
    goes to ``error`` (a thread boundary); ``latest`` keeps the last good snapshot. Owns the
    session and closes it on ``stop()``.
    """

    def __init__(self, session: Session, *, step_interval_seconds: float = 0.05) -> None:
        self._session = session
        self._step_interval_seconds = step_interval_seconds
        self._commands: queue.SimpleQueue[Command] = queue.SimpleQueue()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._latest: Snapshot | None = None
        self._sequence = 0
        self._error: str | None = None
        self._stopped = False
        self._thread = threading.Thread(
            target=self._run, name=f"SessionRunner {session.info.name}", daemon=True
        )

    @property
    def latest(self) -> Snapshot | None:
        """Return the newest snapshot, or None before the first step."""
        with self._lock:
            return self._latest

    @property
    def sequence(self) -> int:
        """Return the number of snapshots published so far."""
        with self._lock:
            return self._sequence

    @property
    def error(self) -> str | None:
        """Return why the thread stopped, e.g. ``"RuntimeError: device lost"``; None while fine."""
        with self._lock:
            return self._error

    @property
    def running(self) -> bool:
        """Return whether the thread is alive."""
        return self._thread.is_alive()

    def start(self) -> None:
        """Start the thread."""
        self._thread.start()

    def submit(self, command: Command) -> None:
        """Queue a command for the next step; safe to call from any thread."""
        self._commands.put(command)

    def stop(self, timeout_seconds: float = 2.0) -> None:
        """Stop the thread, wait up to ``timeout_seconds`` for it, then close the session."""
        if self._stopped:
            return
        self._stopped = True
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout_seconds)
        self._session.close()

    def __enter__(self) -> SessionRunner:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def _run(self) -> None:
        # A thread boundary: any error ends the run and goes to ``error`` for the GUI to show.
        try:
            while not self._stop.is_set():
                self._step()
                # Catching up (a seek): step again at once; the steps themselves are short.
                self._stop.wait(0.0 if self._session.behind else self._step_interval_seconds)
        except Exception as error:
            logger.exception("The session on %s failed", self._session.info.name)
            with self._lock:
                self._error = f"{type(error).__name__}: {error}"
            try:
                self._session.close()
            except Exception:
                logger.exception("Closing the failed session on %s", self._session.info.name)

    def _step(self) -> None:
        commands = []
        while True:
            try:
                commands.append(self._commands.get_nowait())
            except queue.Empty:
                break
        self._session.step(commands)
        snapshot = self._session.snapshot()
        with self._lock:
            self._latest = snapshot
            self._sequence += 1
