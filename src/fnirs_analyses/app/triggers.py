"""The app's one trigger stream, shared by the Session and Experiment tabs.

The Experiment tab opens it once its dataset has run designs, so a recorder's Trigger In finds it
without a step of its own; Connect on the Session tab opens it too when its markers are the
Experiment tab's triggers, and reads it as the capture's marker stream. It stays open across
sessions and closes when the app quits.
"""

from __future__ import annotations

from collections.abc import Callable

from fnirs_analyses.session.stimulus import TriggerOutlet


class Triggers:
    """Holds the open trigger outlet, or none; ``open_outlet`` makes one (tests pass a fake)."""

    def __init__(self, open_outlet: Callable[[str], TriggerOutlet] = TriggerOutlet) -> None:
        self._open_outlet = open_outlet
        self._outlet: TriggerOutlet | None = None
        self._error = ""

    @property
    def outlet(self) -> TriggerOutlet | None:
        """Return the open outlet, or None."""
        return self._outlet

    @property
    def error(self) -> str:
        """Return why the last open failed, ``""`` when it didn't."""
        return self._error

    def open(self, name: str) -> TriggerOutlet | None:
        """Return an outlet called ``name``: the open one when it has that name, else a new one
        (closing the other first); None when it can't be opened, with the reason in ``error``."""
        name = name.strip()
        if self._outlet is not None and self._outlet.name == name:
            return self._outlet
        self.close()
        try:
            self._outlet = self._open_outlet(name)
        except (RuntimeError, ValueError, OSError) as error:
            self._error = f"Could not open the trigger stream {name}: {error}"
            return None
        self._error = ""
        return self._outlet

    def close(self) -> None:
        """Close the outlet; nothing when none is open."""
        outlet, self._outlet = self._outlet, None
        if outlet is not None:
            outlet.close()
