"""Stream discovery off the GUI thread; only one discovery can run at a time."""

from __future__ import annotations

from collections.abc import Callable
from threading import Thread

from PySide6.QtCore import QObject, Signal

from fnirs_analyses.app.views.session.streams import Discovery
from fnirs_analyses.session.factory import LslStream, discover_streams


class StreamDiscovery(QObject):
    """Run an injected network search on a daemon thread and emit its result."""

    finished = Signal(object)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        discover: Callable[[], tuple[LslStream, ...]] = discover_streams,
    ) -> None:
        super().__init__(parent)
        self._discover = discover
        self._thread: Thread | None = None

    def start(self) -> None:
        """Start a search, ignoring requests while one is running."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = Thread(target=self._run, name="LSL discovery", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            result = Discovery(self._discover())
        except Exception as error:
            result = Discovery(error=f"Discovery failed: {error}")
        self.finished.emit(result)
