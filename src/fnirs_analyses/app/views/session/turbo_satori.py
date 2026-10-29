"""The Session card for Turbo-Satori's methods: the participant's age and TS's sample rate."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.session.snapshot import Snapshot

TS_NOTE = (
    "Only Turbo-Satori (ts) methods use these. TS's DPF depends on the participant's age, and TS "
    "computes with its saved SamplingRate setting instead of the source's rate. A change "
    "recomputes the history now; a model is rebuilt with them."
)
AGE_UNSET_NOTE = "Age not set: ts methods use 0 years, as TS does."


@dataclass(frozen=True, slots=True)
class TurboSatoriView:
    """The card.

    - ``age_years``: the participant's age; None when not set.
    - ``rate_hz``: TS's sample rate; None means the source's, which ``unset_rate`` names
      (``"source's 10.1725 Hz"``).
    - ``age_note``: why the age matters while it is not set, else ``""``.
    """

    age_years: int | None
    rate_hz: float | None
    unset_rate: str
    age_note: str
    note: str


def turbo_satori_view(snapshot: Snapshot) -> TurboSatoriView:
    """Return the card for ``snapshot``."""
    settings = snapshot.settings
    age = settings.participant_age_years
    return TurboSatoriView(
        age_years=age,
        rate_hz=settings.ts_sample_rate_hz,
        unset_rate=f"source's {snapshot.source.sfreq:g} Hz",
        age_note=AGE_UNSET_NOTE if age is None else "",
        note=TS_NOTE,
    )
