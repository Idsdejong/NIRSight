"""The modified Beer–Lambert law as Turbo-Satori 2.2.2 (TS) computes it: ΔA per pair and
wavelength to scaled HbO, HbR and HbT.

See docs/program/methods.md. TS builds one matrix per pair from Gratzer's table (``gratzer.tsv``),
its DPF formula with the participant's age and the pair's distance, and inverts it without
a threshold.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import numpy as np

from fnirs_analyses.core.channels import (
    ChannelInfo,
    describe_channels,
    wavelength_columns,
    wavelengths,
)
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.processing.base import (
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.per_sample import SampleGate

TABLE_PATH = Path(__file__).with_name("gratzer.tsv")
_LN10_AS_TS_WRITES_IT = 2.303
_MILLIMOLAR_PER_MOLAR = 1000.0


@dataclass(frozen=True, slots=True)
class BeerLambertTsImplementationParams:
    """TS's Hb settings: the scale factor and where the pair distances come from."""

    scale: float = field(
        default=200.0,
        metadata=param("Scale factor", help="TS's 'Scale factor', kept as a float32"),
    )
    distance_source: str = field(
        default="positions",
        metadata=param(
            "Distances",
            choices=("positions", "fixed"),
            help="positions: from the optode positions, as TS plays back a file; fixed: the "
            "same distance for every pair, as TS does live",
        ),
    )
    fixed_distance_cm: float = field(
        default=3.0, metadata=param("Fixed distance", unit="cm", help="TS's live default is 3 cm")
    )

    def __post_init__(self) -> None:
        check_params(self)
        if not 0 < self.scale < math.inf:
            raise ValueError(f"The scale factor must be a number > 0; got {self.scale:g}")
        if not 0 < self.fixed_distance_cm < math.inf:
            raise ValueError(
                f"The fixed distance must be a number > 0 cm; got {self.fixed_distance_cm:g}"
            )


def scaled_hb_unit(scale: float) -> str:
    """Return the unit of the scaled Hb for ``scale``: ``"a.u. (×200)"``."""
    return f"a.u. (×{scale:g})"


@cache
def gratzer_table() -> Mapping[int, tuple[float, float]]:
    """Return Gratzer's coefficients ``(HbO, HbR)`` in cm⁻¹/M per even wavelength in nm."""
    table = {}
    for line in TABLE_PATH.read_text(encoding="utf-8").splitlines():
        cells = line.split("\t")
        if line.startswith("#") or not cells[0].isdigit():
            continue
        table[int(cells[0])] = (float(cells[1]), float(cells[2]))
    return table


def extinction(wavelength_nm: int) -> tuple[float, float]:
    """Return ``(HbO, HbR)`` in cm⁻¹/M at a whole wavelength in nm, as in TS's 1 nm table.

    An odd wavelength is the mean of its neighbours (assumed: TS's 455 nm HbO equals it). Raise
    ``StageUnavailable`` outside the table's 250–1000 nm.
    """
    table = gratzer_table()
    if wavelength_nm in table:
        return table[wavelength_nm]
    below, above = table.get(wavelength_nm - 1), table.get(wavelength_nm + 1)
    if below is None or above is None:
        raise StageUnavailable(
            f"Gratzer's table covers 250–1000 nm; {wavelength_nm} nm is outside it"
        )
    return ((below[0] + above[0]) / 2, (below[1] + above[1]) / 2)


def dpf(wavelength_nm: int, age_years: int) -> float:
    """Return TS's DPF (Scholkmann and Wolf's formula), in TS's order of operations."""
    nm = float(wavelength_nm)
    return (
        ((age_years**0.8493 * 0.05624 + 223.3) - nm**3 * 5.723e-7) + nm * nm * 0.001245
    ) - nm * 0.9025


class BeerLambertTsImplementation:
    """Hb per pair: ``[vA, vB] = pinv(M) · ΔA``, output ``s·vA``, ``s·vB``, ``s·(vA + vB)``.

    ``M[λ, species] = ((ε' / 10) · DPF(λ)) · L`` with ``ε' = (ε · 2.303) / 1000`` from Gratzer's
    table, the DPF from the participant's age (0 when unknown, as in TS) and ``L`` the pair's
    distance in cm. ``s`` is the scale factor as a float32. Rows numbered before the end of the
    baseline are 0.

    The output is measure-major, as the standard stage's: every pair's ``hbo``, then ``hbr``, then
    ``hbt``, pairs in stream order.
    """

    def __init__(
        self,
        channels: Sequence[ChannelInfo],
        context: PipelineContext,
        params: BeerLambertTsImplementationParams,
    ) -> None:
        found = _whole_wavelengths(channels)
        try:
            layout = wavelength_columns(channels)
        except ValueError as error:
            raise StageUnavailable(str(error)) from error
        self.pairs = layout.pairs
        self.output_channels = describe_channels(
            [f"{pair} {measure}" for measure in ("hbo", "hbr", "hbt") for pair in self.pairs]
        )
        self.output_unit = scaled_hb_unit(params.scale)
        self._columns = list(layout.columns)
        self._scale = float(np.float32(params.scale))
        self._gate = SampleGate(context)
        age_years = context.participant_age_years or 0
        distances_cm = _distances_cm(params, context.montage, self.pairs)
        self._unmix = np.stack(
            [_operator(found, age_years, distance_cm) for distance_cm in distances_cm]
        )

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return ``(k, 3 · n_pairs)`` scaled Hb for ΔA ``(k, n_channels)``."""
        out = np.zeros((len(values), len(self.output_channels)))
        ready = self._gate.ready(self._gate.take(len(values)))
        if not ready.any():
            return out
        absorbances = [values[ready][:, columns] for columns in self._columns]
        hbo = _weighted_sum(absorbances, self._unmix[:, 0, :])
        hbr = _weighted_sum(absorbances, self._unmix[:, 1, :])
        out[ready] = np.hstack([self._scale * hbo, self._scale * hbr, self._scale * (hbo + hbr)])
        return out


def _whole_wavelengths(channels: Sequence[ChannelInfo]) -> list[int]:
    for channel in channels:
        if channel.wavelength_nm is None:
            raise ValueError(
                f"Beer–Lambert takes optical density per wavelength; channel {channel.name!r} "
                "has no wavelength"
            )
    found = wavelengths(channels)
    if len(found) < 2:
        listed = ", ".join(f"{nm:g} nm" for nm in found)
        raise StageUnavailable(
            f"Beer–Lambert needs two or more wavelengths per pair; this source has {listed} only"
        )
    for nm in found:
        if nm != int(nm):
            raise StageUnavailable(
                f"Beer–Lambert's TS implementation looks up whole wavelengths only; {nm:g} nm "
                "isn't one, so it can't run on this source"
            )
    return [int(nm) for nm in found]


def _distances_cm(
    params: BeerLambertTsImplementationParams, montage: Montage | None, pairs: Sequence[str]
) -> np.ndarray:
    """Return each pair's distance in cm: TS keeps the distance in mm as a float32."""
    if params.distance_source == "fixed":
        return np.full(len(pairs), params.fixed_distance_cm)
    if montage is None:
        raise StageUnavailable(
            "No optode positions, so no distances: open a file with positions, pick a montage "
            "file in Session, or use a fixed distance in the preset"
        )
    uncovered = montage.missing(pairs)
    if uncovered:
        raise StageUnavailable(
            f"Montage '{montage.name}' has no positions for {', '.join(uncovered)}; use a "
            "montage that covers them"
        )
    distances_mm = montage.distances_mm(pairs)
    for pair, distance_mm in zip(pairs, distances_mm, strict=True):
        if not distance_mm > 0:
            raise StageUnavailable(
                f"Pair {pair} is {distance_mm:g} mm long in montage '{montage.name}'; check its "
                "positions"
            )
    return distances_mm.astype(np.float32).astype(float) / 10.0


def _operator(found: Sequence[int], age_years: int, distance_cm: float) -> np.ndarray:
    """Return ``pinv(M)``, ``(2, n_wavelengths)``, for one pair."""
    matrix = np.array(
        [
            [
                ((coefficient * _LN10_AS_TS_WRITES_IT / _MILLIMOLAR_PER_MOLAR) / 10.0)
                * dpf(nm, age_years)
                * distance_cm
                for coefficient in extinction(nm)
            ]
            for nm in found
        ]
    )
    return np.linalg.pinv(matrix, rcond=0.0)


def _weighted_sum(terms: Sequence[np.ndarray], weights: np.ndarray) -> np.ndarray:
    """Return ``Σ terms[w] · weights[:, w]``, added in wavelength order.

    The same order for every chunk, so the output doesn't depend on the chunking.
    """
    total = terms[0] * weights[:, 0]
    for index in range(1, len(terms)):
        total = total + terms[index] * weights[:, index]
    return total


def _build(
    params: BeerLambertTsImplementationParams, inputs: TapInfo, context: PipelineContext
) -> BeerLambertTsImplementation:
    return BeerLambertTsImplementation(inputs.channels, context, params)


METHOD = Method(
    "TS implementation",
    BeerLambertTsImplementationParams,
    _build,
    Status.VERIFIED,
    "docs/program/methods.md: Beer–Lambert, with Gratzer's table (omlc.org)",
    assumed=("an odd wavelength's coefficients: the mean of its neighbours in the 2 nm table",),
)
