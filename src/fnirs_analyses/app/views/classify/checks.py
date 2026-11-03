"""The Checks card: can the model be trusted right now.

The model checks come in their fixed order with failed ones first, then warnings; then the bad
channels the model fills in, a line per kept (check) channel with its baseline SCI, the lag and the
backlog.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status, StatusLineView
from fnirs_analyses.app.views.formatting import UNKNOWN, number, seconds
from fnirs_analyses.session.snapshot import CheckLevel, ModelStatus, Snapshot

NOTE = (
    "A failed model check stops the run; a warning means the run differs from training, which may "
    "weaken the result. A bad channel is filled from training statistics, which weakens it too."
)


@dataclass(frozen=True, slots=True)
class ChecksView:
    """Status lines, then a muted note."""

    lines: tuple[StatusLineView, ...]
    note: str


def checks_view(snapshot: Snapshot, model: ModelStatus) -> ChecksView:
    """Return the Checks card for the loaded ``model``."""
    return ChecksView(
        (
            *_model_checks(model),
            _bad_channels(snapshot, model),
            *_kept(snapshot, model),
            _lag(model),
            StatusLineView(None, "Backlog", "", mono=seconds(snapshot.stream.backlog_seconds)),
        ),
        NOTE,
    )


_ORDER = (CheckLevel.FAILED, CheckLevel.WARNING, CheckLevel.PASSED)
_STATUS = {
    CheckLevel.FAILED: Status.BAD,
    CheckLevel.WARNING: Status.WARNING,
    CheckLevel.PASSED: Status.GOOD,
}


def _model_checks(model: ModelStatus) -> list[StatusLineView]:
    ordered = sorted(model.checks, key=lambda check: _ORDER.index(check.level))  # stable
    return [StatusLineView(_STATUS[check.level], check.name, check.text) for check in ordered]


def _bad_channels(snapshot: Snapshot, model: ModelStatus) -> StatusLineView:
    channels = model.channels
    if snapshot.quality.unavailable is not None:
        return StatusLineView(
            None, "Bad channels", f"unknown · quality unavailable: {snapshot.quality.unavailable}"
        )
    if not channels.flags_known:
        return StatusLineView(None, "Bad channels", "pending · flags freeze at the baseline end")
    if not channels.imputed:
        return StatusLineView(Status.GOOD, "Bad channels", "none in use · flags from the baseline")
    return StatusLineView(
        Status.WARNING,
        "Bad channels",
        "· filled from training statistics",
        mono=", ".join(channels.imputed),
    )


def _kept(snapshot: Snapshot, model: ModelStatus) -> list[StatusLineView]:
    baseline = snapshot.quality.baseline
    if baseline is None:
        sci = {}
    else:
        sci = dict(zip(baseline.metrics.pairs, baseline.metrics.sci, strict=True))
    lines = []
    for pair in model.channels.kept:
        value = sci.get(pair)
        text = "· kept" if value is None else f"· SCI {number(float(value))}, kept"
        lines.append(StatusLineView(Status.WARNING, "To check", text, mono=pair))
    return lines


def _lag(model: ModelStatus) -> StatusLineView:
    lag = math.nan if model.now is None else model.now.lag_seconds
    if math.isnan(lag):
        return StatusLineView(None, "Lag", "from sample to prediction", mono=UNKNOWN)
    return StatusLineView(None, "Lag", "from sample to prediction", mono=f"{lag * 1000:.0f} ms")
