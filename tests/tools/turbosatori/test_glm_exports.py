"""Tests for tools/turbosatori/glm_exports.py: TS's GLM results, AR orders and protocol."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from tools.turbosatori.glm_exports import read_ar_orders, read_glm_results, read_protocol

RESULTS = """GLM RESULTS

Model fit per channel for oxy-Hb (beta, t, p values)
S1-D1:     -0.305    -1.062  0.2883659      -0.720    -2.632  0.0085125
S2-D3:      0.017     0.071  0.9440246      -0.430    -1.843  0.0653201

Model fit per channel for deoxy-Hb (beta, t, p values)
S1-D1:      0.064     0.187  0.8500000       0.100     0.200  0.8400000

GLM CONTRAST RESULTS

Contrast results per channel for oxy-Hb (t, p values)
S1-D1:
"""

ORDERS = """AR GLM Orders using BIC

AR order per channel for oxy-Hb (order)
S1-D1:   10
S2-D3:   25

AR order per channel for total-hb (order)
S1-D1:   3
"""

PROTOCOL = """FileVersion:        2

NrOfConditions:  2

Cond. 1
2
 408  510
 611  713
Color: 200 0 0

Cond. 2
1
5392 5392
Color: 200 100 10
"""


def test_glm_results_give_triplets_per_species_and_pair(tmp_path: Path) -> None:
    path = tmp_path / "x_GLMResults_TSI.txt"
    path.write_text(RESULTS, encoding="utf-8")

    fits = read_glm_results(path).fits

    assert list(fits) == ["hbo", "hbr"]
    assert list(fits["hbo"]) == ["S1_D1", "S2_D3"]
    np.testing.assert_array_equal(fits["hbo"]["S1_D1"][1], [-0.720, -2.632, 0.0085125])


def test_ar_orders_read_every_species_heading(tmp_path: Path) -> None:
    path = tmp_path / "x_AROrders_TSI.txt"
    path.write_text(ORDERS, encoding="utf-8")

    assert read_ar_orders(path) == {"hbo": {"S1_D1": 10, "S2_D3": 25}, "hbt": {"S1_D1": 3}}


def test_the_protocol_gives_blocks_in_volumes(tmp_path: Path) -> None:
    path = tmp_path / "x.prt"
    path.write_text(PROTOCOL, encoding="utf-8")

    assert read_protocol(path) == (((408, 510), (611, 713)), ((5392, 5392),))
