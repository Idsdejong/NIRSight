"""M12.4: the Response GLM against Turbo-Satori's GLM exports of Sport2 sub-Sub1 Motor run-1.

Our GLM fits TS's own exported Hb with the export's settings, so only the GLM is compared. What
matches (the AR orders, exactly) and what differs (the betas' scale, HbR's sign) is recorded in
docs/development/turbosatori/replication.md "Response"; the bounds below are that record, not a
claim of equality.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from tools.turbosatori.compare_glm import N_CONDITIONS_COMPARED, NAME, fit_export, t_values
from tools.turbosatori.glm_exports import read_ar_orders, read_glm_results

pytestmark = pytest.mark.data
N = N_CONDITIONS_COMPARED


@pytest.mark.parametrize("export", ["none", "default"])
def test_the_ar_orders_equal_ts_and_the_hbo_t_values_are_close(
    ts_export: Callable[[str], Path], export: str
) -> None:
    folder = ts_export(export)
    results = read_glm_results(folder / f"{NAME}_GLMResults_TSI.txt")
    orders = read_ar_orders(folder / f"{NAME}_AROrders_TSI.txt")

    fits = fit_export(folder)

    for measure, fit in fits.items():
        pairs = list(orders[measure])
        np.testing.assert_array_equal(fit.ar_orders, [orders[measure][p] for p in pairs])
        assert all(results.fits[measure][pair].shape == (15, 3) for pair in pairs)
    ts_hbo = np.array([results.fits["hbo"][pair][:N, 1] for pair in pairs]).T
    assert np.median(np.abs(t_values(fits["hbo"], N) - ts_hbo)) < 0.5
    # TS reports HbR with the opposite sign (open question, replication.md).
    ts_hbr = np.array([results.fits["hbr"][pair][:N, 1] for pair in pairs]).T
    assert np.corrcoef(t_values(fits["hbr"], N).ravel(), ts_hbr.ravel())[0, 1] < -0.9
