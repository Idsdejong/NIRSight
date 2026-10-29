"""Butterworth filters ported from DSPFilters: low-pass, high-pass and band-pass parts in one
stage.

Two methods share the parameters: ``ts_implementation`` (the band-pass as Turbo-Satori 2.2.2 (TS)
computes it) and ``dspfilters`` (DSPFilters' full band-pass). Both are placeholders until M10.7:
the parameters mirror TS's settings (as its exports list them), and neither can be built yet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from fnirs_analyses.processing.base import Method, Status
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.per_sample import check_part


@dataclass(frozen=True, slots=True)
class ButterworthParams:
    """Each part on or off, with its order and band; TS's defaults."""

    low_pass: bool = field(default=False, metadata=param("Low pass"))
    low_pass_order: int = field(default=2, metadata=param("Low-pass order"))
    low_pass_hz: float = field(default=0.2, metadata=param("Low-pass cutoff", unit="Hz"))
    high_pass: bool = field(default=False, metadata=param("High pass"))
    high_pass_order: int = field(default=2, metadata=param("High-pass order"))
    high_pass_hz: float = field(default=0.01, metadata=param("High-pass cutoff", unit="Hz"))
    band_pass: bool = field(default=False, metadata=param("Band pass"))
    band_pass_order: int = field(default=2, metadata=param("Band-pass order"))
    band_pass_center_hz: float = field(default=0.001, metadata=param("Band-pass centre", unit="Hz"))
    band_pass_bandwidth_hz: float = field(
        default=0.001, metadata=param("Band-pass bandwidth", unit="Hz")
    )

    def __post_init__(self) -> None:
        check_params(self)
        check_part("low-pass", self.low_pass_order, self.low_pass_hz)
        check_part("high-pass", self.high_pass_order, self.high_pass_hz)
        check_part("band-pass", self.band_pass_order, self.band_pass_center_hz)
        if not 0 < self.band_pass_bandwidth_hz < math.inf:
            raise ValueError(
                f"The band-pass bandwidth must be a number > 0 Hz; got "
                f"{self.band_pass_bandwidth_hz:g}"
            )


TS_IMPLEMENTATION_METHOD = Method(
    "TS implementation",
    ButterworthParams,
    None,
    Status.PLACEHOLDER,
    "spec 'Method rules': Butterworth, a DSPFilters port with TS's band-pass (M10.7)",
)
DSPFILTERS_METHOD = Method(
    "DSPFilters",
    ButterworthParams,
    None,
    Status.PLACEHOLDER,
    "spec 'Method rules': Butterworth, a DSPFilters port with its full band-pass (M10.7)",
)
