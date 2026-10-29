"""The modified Beer–Lambert law: optical density per pair and wavelength to ΔHbO, ΔHbR, ΔHbT.

Extinction tables map a wavelength in nm to the molar extinction coefficients of (HbO, HbR) in
cm⁻¹/M, decadic. To support a new wavelength, add its row to ``PRAHL``; to add a table, add an
entry to ``EXTINCTION_TABLES``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np

from fnirs_analyses.core.channels import (
    ChannelInfo,
    describe_channels,
    wavelength_columns,
    wavelengths,
)
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.processing.base import (
    HB_UNIT,
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.params import PerWavelength, check_params, param

Extinction = Mapping[float, tuple[float, float]]

PRAHL: Extinction = MappingProxyType(
    {
        760.0: (1486.5865, 3843.707),
        850.0: (2526.391, 1798.643),
    }
)
EXTINCTION_TABLES: dict[str, Extinction] = {"prahl": PRAHL}

_MICROMOLAR_PER_MOLAR = 1e6


class BeerLambert:
    """Modified Beer–Lambert law: OD per pair and wavelength → ΔHbO, ΔHbR, ΔHbT in µM.

    ``ΔHb = pinv(ln 10 · E) · (OD_λ / (d · DPF_λ))``, with ``E`` the extinction coefficients in
    cm⁻¹/M and ``d`` the pair's distance in cm, × 10⁶ for µM; HbT = HbO + HbR. With more than two
    wavelengths the pseudo-inverse gives the least-squares fit.

    The output is measure-major: every pair's ``hbo``, then every pair's ``hbr``, then every
    pair's ``hbt``, with pairs in stream order (``pairs``). A NaN at any wavelength of a pair makes
    that pair's three outputs NaN for that row.
    """

    def __init__(
        self,
        channels: Sequence[ChannelInfo],
        montage: Montage | None,
        extinction: Extinction,
        dpf: Mapping[float, float],
    ) -> None:
        if montage is None:
            raise StageUnavailable(
                "No optode positions, so no Hb: open a file with positions or pick a montage file "
                "in Session"
            )
        for channel in channels:
            if channel.wavelength_nm is None:
                raise ValueError(
                    f"Beer–Lambert takes optical density per wavelength; channel {channel.name!r} "
                    "has no wavelength"
                )
        _check_wavelengths(wavelengths(channels), extinction, dpf)
        try:
            layout = wavelength_columns(channels)
        except ValueError as error:
            raise StageUnavailable(str(error)) from error
        found = layout.wavelengths_nm
        self.pairs = layout.pairs
        self.output_channels = describe_channels(
            [f"{pair} {measure}" for measure in ("hbo", "hbr", "hbt") for pair in self.pairs]
        )
        self.output_unit = HB_UNIT
        self._columns = list(layout.columns)
        distances_cm = _distances_cm(montage, self.pairs)
        self._path_cm = [distances_cm * dpf[nm] for nm in found]
        coefficients = np.array([extinction[nm] for nm in found], dtype=float)
        self._unmix = np.linalg.pinv(math.log(10) * coefficients) * _MICROMOLAR_PER_MOLAR

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return ``(k, 3 · n_pairs)`` ΔHb in µM for OD ``(k, n_channels)``."""
        scaled = [
            values[:, columns] / path_cm
            for columns, path_cm in zip(self._columns, self._path_cm, strict=True)
        ]
        hbo = _weighted_sum(scaled, self._unmix[0])
        hbr = _weighted_sum(scaled, self._unmix[1])
        return np.hstack([hbo, hbr, hbo + hbr])


def _check_wavelengths(
    found: Sequence[float], extinction: Extinction, dpf: Mapping[float, float]
) -> None:
    if len(found) < 2:
        listed = ", ".join(f"{nm:g} nm" for nm in found)
        raise StageUnavailable(
            f"Beer–Lambert needs two or more wavelengths per pair; this source has {listed} only"
        )
    for nm in found:
        if nm not in extinction:
            raise StageUnavailable(
                f"No extinction coefficients for {nm:g} nm; add the wavelength to PRAHL in "
                "processing/beer_lambert.py"
            )
        if nm not in dpf:
            raise StageUnavailable(
                f"No DPF for {nm:g} nm; add it to the preset's Beer–Lambert settings"
            )


def _distances_cm(montage: Montage, pair_names: Sequence[str]) -> np.ndarray:
    """Return the pairs' source–detector distances in cm, ``(n_pairs,)``."""
    covered = set(montage.pairs)
    uncovered = [pair for pair in pair_names if pair not in covered]
    if uncovered:
        raise StageUnavailable(
            f"Montage '{montage.name}' has no positions for {', '.join(uncovered)}; use a "
            "montage that covers them"
        )
    distances_cm = montage.distances_mm(pair_names) / 10
    for pair, distance in zip(pair_names, distances_cm, strict=True):
        if not distance > 0:
            raise StageUnavailable(
                f"Pair {pair} is {distance * 10:g} mm long in montage '{montage.name}'; check "
                "its positions"
            )
    return distances_cm


def _weighted_sum(terms: Sequence[np.ndarray], weights: np.ndarray) -> np.ndarray:
    """Return ``Σ terms[w] · weights[w]``, added elementwise in order.

    A matrix product could round differently for different row counts; this keeps the output
    independent of the chunking.
    """
    total = terms[0] * weights[0]
    for term, weight in zip(terms[1:], weights[1:], strict=True):
        total = total + term * weight
    return total


@dataclass(frozen=True, slots=True)
class BeerLambertParams:
    """The extinction table (a key of ``EXTINCTION_TABLES``) and the DPF per wavelength in nm."""

    extinction: str = field(
        default="prahl", metadata=param("Extinction table", choices=tuple(EXTINCTION_TABLES))
    )
    dpf: PerWavelength = field(
        default=((760.0, 6.0), (850.0, 6.0)),
        metadata=param("DPF", help="Differential pathlength factor per wavelength"),
    )

    def __post_init__(self) -> None:
        check_params(self)

    def dpf_by_wavelength(self) -> dict[float, float]:
        """Return the DPF per wavelength in nm."""
        return dict(self.dpf)


def _build(params: BeerLambertParams, inputs: TapInfo, context: PipelineContext) -> BeerLambert:
    return BeerLambert(
        inputs.channels,
        context.montage,
        EXTINCTION_TABLES[params.extinction],
        params.dpf_by_wavelength(),
    )


METHOD = Method(
    "Standard",
    BeerLambertParams,
    _build,
    Status.STANDARD,
    "Modified Beer–Lambert law with Prahl's table; distances from the montage",
)
