"""Compare the Response GLM with Turbo-Satori's GLM exports of Sport2 sub-Sub1 Motor run-1.

Fits TS's own exported Hb (``_filtered_TSI.ntc``) with the program's GLM and the export's
settings (the defaults of ``ResponseSettings``), from TS's first processed sample on, with TS's
protocol as the conditions. Prints, per export and species, how close the condition betas and t
values are and how many AR orders match. Recorded in docs/development/turbosatori/replication.md
"Response".

Run: ``uv run python -m tools.turbosatori.compare_glm``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from fnirs_analyses.analysis.response.design import design
from fnirs_analyses.analysis.response.glm import GlmFit, fit
from fnirs_analyses.analysis.response.hrf import two_gamma
from fnirs_analyses.analysis.response.settings import ResponseSettings
from fnirs_analyses.core.events import Block
from tools.turbosatori.glm_exports import read_ar_orders, read_glm_results, read_protocol
from tools.turbosatori.ntc import read_ntc

ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
EXPORTS = ROOT / "data" / "raw" / "comparison-data"
FOLDERS = ("none", "default")
NAME = "sub-Sub1_task-Motor_run-1_nirs"
RATE_HZ = 10.172772  # TS's saved "SamplingRate"
FIRST_READY = 203  # TS's first processed sample, after the 0–20 s baseline
N_CONDITIONS_COMPARED = 6  # condition 7 is one volume at the end: its beta is noise


def fit_export(folder: Path) -> dict[str, GlmFit]:
    """Return our fit per measure of an export's filtered Hb, with its protocol."""
    ntc = read_ntc(folder / f"{NAME}_filtered_TSI.ntc")
    times = np.arange(ntc.hbo.shape[0]) / RATE_HZ
    blocks = {
        str(number): [
            Block(float(times[first - 1]), float(times[last - 1]) + 1 / RATE_HZ, str(number))
            for first, last in condition
        ]
        for number, condition in enumerate(read_protocol(folder / f"{NAME}_autosave.prt"), 1)
    }
    matrix = design(times, blocks, two_gamma(RATE_HZ), ResponseSettings()).matrix
    fits = {}
    for measure in ("hbo", "hbr", "hbt"):
        values = getattr(ntc, measure).copy()
        values[:FIRST_READY] = np.nan
        fits[measure] = fit(matrix, values, RATE_HZ, serial_correlation=True)
    return fits


def t_values(result: GlmFit, n: int) -> np.ndarray:
    """Return the first ``n`` columns' t per channel, ``(n, n_channels)``."""
    errors = np.sqrt(np.array([np.diag(covariance)[:n] for covariance in result.covariances]).T)
    return result.betas[:n] / errors


def main() -> int:
    n = N_CONDITIONS_COMPARED
    for name in FOLDERS:
        folder = EXPORTS / name
        results = read_glm_results(folder / f"{NAME}_GLMResults_TSI.txt")
        orders = read_ar_orders(folder / f"{NAME}_AROrders_TSI.txt")
        for measure, result in fit_export(folder).items():
            pairs = list(results.fits[measure])
            betas = np.array([results.fits[measure][pair][:n, 0] for pair in pairs]).T
            ts = np.array([results.fits[measure][pair][:n, 1] for pair in pairs]).T
            ours = result.betas[:n]
            scale = float(ours.ravel() @ betas.ravel() / (ours.ravel() @ ours.ravel()))
            line = (
                f"{name:8s} {measure}: median |Δβ| {np.median(np.abs(ours - betas)):.3f}, "
                f"median |Δt| {np.median(np.abs(t_values(result, n) - ts)):.2f}, "
                f"r {np.corrcoef(ours.ravel(), betas.ravel())[0, 1]:+.3f}, "
                f"TS ≈ {scale:+.2f} × ours"
            )
            if measure in orders:
                expected = np.array([orders[measure][pair] for pair in pairs])
                line += f", AR orders equal {np.sum(result.ar_orders == expected)}/{len(pairs)}"
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
