"""Marker-map editing for the Session tab: the draft and what an edit does.

The draft follows the session's marker map while it is a valid map. A finished edit applies to
the session at once (``SetMarkers``) when the draft is a valid map; an invalid draft is kept, and
the session keeps its last valid map.
"""

from __future__ import annotations

from collections.abc import Callable

from fnirs_analyses.app.views.session.draft import Edit, MarkersDraft, apply_edit, check, draft_of
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.session.commands import Command, SetMarkers


class MarkersEditing:
    """The draft; ``edit`` changes it and sends ``SetMarkers`` through ``submit`` when the
    session's map should change."""

    def __init__(self, submit: Callable[[Command], None]) -> None:
        self._submit = submit
        self._draft = MarkersDraft()
        self._session: MarkerMap | None = None
        self._sent: MarkerMap | None = None

    @property
    def draft(self) -> MarkersDraft:
        """Return the draft."""
        return self._draft

    def follow(self, markers: MarkerMap) -> None:
        """Note the session's ``markers``; a valid draft becomes a draft of it, once any map sent
        has reached the session."""
        self._session = markers
        if self._sent is not None:
            if markers != self._sent:
                return
            self._sent = None
        current = check(self._draft).markers
        if current is not None and current != markers:
            self._draft = draft_of(markers)

    def edit(self, edit: Edit) -> None:
        """Apply ``edit`` to the draft; send the map when it is valid and new."""
        self._draft = apply_edit(self._draft, edit)
        markers = check(self._draft).markers
        target = self._session if self._sent is None else self._sent
        if markers is not None and markers != target:
            self._submit(SetMarkers(markers))
            self._sent = markers
