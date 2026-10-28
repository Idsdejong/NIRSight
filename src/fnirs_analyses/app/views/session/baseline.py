"""The Session tab's montage and baseline cards: where the positions come from, and the baseline
rule with the protocol option's window or why it can't be used."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline, resolve
from fnirs_analyses.core.protocol import Role
from fnirs_analyses.session.snapshot import Snapshot, SourceInfo

DEFAULT_FIRST_SECONDS = 20.0
BASELINE_NOTE = (
    "Sets the optical-density reference and the quality flags. A change recomputes the history "
    "now; a model trained with another rule is blocked."
)


@dataclass(frozen=True, slots=True)
class MontageView:
    """The montage card: where the positions come from, and a note."""

    text: str
    note: str


class BaselineChoice(StrEnum):
    """Which baseline rule is in use."""

    PROTOCOL = "protocol"
    FIRST = "first"


@dataclass(frozen=True, slots=True)
class BaselineView:
    """The baseline card.

    - ``protocol_option``: ``"Protocol baseline trigger (1 · name): 0.0–20.0 s"``, or why it can't
      be used (then ``protocol_enabled`` is False).
    - ``first_seconds``: N of the first-N-s rule: the current one, or the default.
    """

    protocol_option: str
    protocol_enabled: bool
    first_seconds: float
    selected: BaselineChoice
    note: str


def montage_view(info: SourceInfo) -> MontageView:
    """Return the montage card for a source."""
    if info.montage is not None:
        return MontageView(
            "From the file", "A montage file is only needed when the source has no positions."
        )
    return MontageView(
        "None: this source has no optode positions",
        "Hb and everything computed from it need positions. Montage files come in M8.2.",
    )


def baseline_view(snapshot: Snapshot) -> BaselineView:
    """Return the baseline card for ``snapshot``."""
    rule = snapshot.settings.baseline_rule
    option, enabled = _protocol_option(snapshot)
    first = rule.seconds if isinstance(rule, FirstSeconds) else DEFAULT_FIRST_SECONDS
    selected = BaselineChoice.FIRST if isinstance(rule, FirstSeconds) else BaselineChoice.PROTOCOL
    return BaselineView(option, enabled, first, selected, BASELINE_NOTE)


def _protocol_option(snapshot: Snapshot) -> tuple[str, bool]:
    """Return the protocol rule's option text and whether it can be chosen."""
    option = "Protocol baseline trigger"
    protocol = snapshot.settings.protocol
    if protocol is None:
        return f"{option}: needs a protocol", False
    values = protocol.values_with_role(Role.BASELINE)
    if not values:
        return f"{option}: protocol {protocol.name} has no baseline trigger", False
    if snapshot.source.marker_source is None:
        return f"{option}: needs triggers, and this source has no marker stream", False
    start = next((trigger for trigger in snapshot.triggers if trigger.value in values), None)
    option += f" ({protocol.display(values[0] if start is None else start.value)})"
    window = resolve(ProtocolBaseline(), None, snapshot.triggers, protocol)
    if window is not None:
        return f"{option}: {window.describe()}", True
    if start is not None:
        return f"{option}: from {start.time:.1f} s to the next trigger", True
    return f"{option}: not found yet", True
