"""Read-only quality thresholds and the origin of the frozen flags."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.formatting import baseline_text
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class QualitySidebarView:
    """Flag provenance, threshold fields and explanatory notes."""

    flags_from: str
    flags_note: str
    thresholds: tuple[Definition, ...]
    sci_note: str
    exclusion_note: str


def sidebar_view(snapshot: Snapshot) -> QualitySidebarView:
    """Use the frozen thresholds after the baseline, settings beforehand."""
    baseline = snapshot.quality.baseline
    thresholds = snapshot.settings.thresholds if baseline is None else baseline.thresholds
    return QualitySidebarView(
        f"Session baseline: {baseline_text(snapshot)}",
        "Flags are fixed when the baseline ends. SCI now follows the last 60 s; "
        "it does not change the flags.",
        (
            Definition("SCI good ≥", f"{thresholds.sci_good:.2f}"),
            Definition("SCI bad <", f"{thresholds.sci_bad:.2f}"),
            Definition("CV check >", f"{thresholds.cv_check_percent:.1f}"),
            Definition("CV bad >", f"{thresholds.cv_bad_percent:.1f}"),
        ),
        "SCI is the correlation of the wavelengths in the cardiac band. "
        "Higher values suggest better scalp coupling.",
        "A trained model keeps its channel set: a channel flagged bad is filled in "
        "from training statistics, never dropped.",
    )
