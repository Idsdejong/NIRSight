"""The Session card for the method settings: the processing sample rate."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.session.snapshot import Snapshot

NOTE = (
    "The per-sample methods (the TS implementations, the moving averages and the linear detrend) "
    "count samples at the processing rate instead of the source's. A change recomputes the "
    "history now; a model is rebuilt with it."
)


@dataclass(frozen=True, slots=True)
class MethodSettingsView:
    """The card.

    - ``rate_hz``: the processing sample rate; None means the source's, which ``unset_rate`` names
      (``"source's 10.1725 Hz"``).
    - ``can_reset_rate``: whether a rate is set, so the reset button can go back to the source's.
    """

    rate_hz: float | None
    unset_rate: str
    can_reset_rate: bool
    reset_rate_tip: str
    note: str


def method_settings_view(snapshot: Snapshot) -> MethodSettingsView:
    """Return the card for ``snapshot``."""
    settings = snapshot.settings
    sfreq = snapshot.source.sfreq
    return MethodSettingsView(
        rate_hz=settings.processing_sample_rate_hz,
        unset_rate=f"source's {sfreq:g} Hz",
        can_reset_rate=settings.processing_sample_rate_hz is not None,
        reset_rate_tip=f"Reset to the source's rate ({sfreq:g} Hz)",
        note=NOTE,
    )
