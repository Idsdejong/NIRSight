"""The exponential moving average: low-pass and high-pass parts in one stage.

A placeholder until M10.7 (spec "Method rules"): the method can't be built yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fnirs_analyses.processing.base import Method, Status
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.per_sample import check_part


@dataclass(frozen=True, slots=True)
class ExponentialMovingAverageParams:
    """Each part on or off, with its order and cutoff."""

    low_pass: bool = field(default=False, metadata=param("Low pass"))
    low_pass_order: int = field(
        default=2, metadata=param("Low-pass order", help="Smoothing stages in series")
    )
    low_pass_hz: float = field(default=0.4, metadata=param("Low-pass cutoff", unit="Hz"))
    high_pass: bool = field(default=False, metadata=param("High pass"))
    high_pass_order: int = field(
        default=2, metadata=param("High-pass order", help="Smoothing stages in series")
    )
    high_pass_hz: float = field(default=0.03, metadata=param("High-pass cutoff", unit="Hz"))

    def __post_init__(self) -> None:
        check_params(self)
        check_part("low-pass", self.low_pass_order, self.low_pass_hz)
        check_part("high-pass", self.high_pass_order, self.high_pass_hz)


METHOD = Method(
    "Standard",
    ExponentialMovingAverageParams,
    None,
    Status.PLACEHOLDER,
    "spec 'Method rules': exponential moving average (M10.7)",
)
