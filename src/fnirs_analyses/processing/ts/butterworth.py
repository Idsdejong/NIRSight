"""TS's Butterworth filter: low-pass, high-pass and band-pass parts in one stage.

Two methods share the parameters: ``ts`` (TS 2.2.2's band-pass, as TS computes it) and
``ts_corrected`` (the full DSPFilters band-pass). Both are placeholders until M10.7: the
parameters mirror TS's settings (as its exports list them), and neither can be built yet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from fnirs_analyses.processing.base import Method, Status
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.ts.common import check_part


@dataclass(frozen=True, slots=True)
class ButterworthParams:
    """TS's Butterworth settings: each part on or off, with its order and band; TS's defaults."""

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


METHOD = Method(
    "Turbo-Satori",
    ButterworthParams,
    None,
    Status.PLACEHOLDER,
    "TS facts: Butterworth, a DSPFilters port (M10.7)",
)
CORRECTED_METHOD = Method(
    "Turbo-Satori, corrected band-pass",
    ButterworthParams,
    None,
    Status.PLACEHOLDER,
    "TS facts: Butterworth, with DSPFilters' full band-pass (M10.7)",
)
