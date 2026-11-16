"""Tests for core/channels.py: name parsing and the per-channel summaries."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.channels import (
    ChannelInfo,
    describe_channels,
    measure_label,
    measures,
    pair_name,
    pairs,
    parse_pair,
    wavelength_columns,
    wavelengths,
)


@pytest.mark.parametrize(
    ("name", "pair", "measure"),
    [
        ("S1_D3 760", "S1_D3", "760"),
        ("s01-d02 760nm", "S1_D2", "760"),
        ("S1_D1 760.0", "S1_D1", "760"),
        ("S1_D1 762.5 nm", "S1_D1", "762.5"),
        ("S2_D1 HbO", "S2_D1", "hbo"),
        ("  S2_D1 hbr ", "S2_D1", "hbr"),
        ("S23-D06:750", "S23_D6", "750"),  # the XDF NIRS metadata's example label
        ("S1 - D1 760", "S1_D1", "760"),
        ("S1-D1: HbO", "S1_D1", "hbo"),
        ("S1_D1760", "S1_D1760", ""),
        ("Frame Counter", "Frame Counter", ""),
        ("aux-1", "aux-1", ""),
        ("S1_D1", "S1_D1", ""),
        ("S1_D1 dOD", "S1_D1 dOD", ""),
    ],
)
def test_names_parse_into_pair_and_measure(name: str, pair: str, measure: str) -> None:
    (channel,) = describe_channels([name])

    assert channel == ChannelInfo(0, name, pair, measure)


def test_indices_follow_the_name_order() -> None:
    channels = describe_channels(["S1_D1 760", "S2_D2 760", "S1_D1 850"])

    assert [channel.index for channel in channels] == [0, 1, 2]
    assert isinstance(channels, tuple)


def test_summaries_keep_stream_order() -> None:
    channels = describe_channels(["S2_D2 850", "S1_D1 850", "S2_D2 760", "aux", "S1_D1 HbO"])

    assert pairs(channels) == ["S2_D2", "S1_D1", "aux"]
    assert measures(channels) == ["850", "760", "", "hbo"]
    assert wavelengths(channels) == [850.0, 760.0]


def test_wavelength_nm() -> None:
    wavelength, hbo, unparsed = describe_channels(["S1_D1 762.5", "S1_D1 hbo", "aux"])

    assert wavelength.wavelength_nm == 762.5
    assert hbo.wavelength_nm is None
    assert unparsed.wavelength_nm is None


def test_pair_name_and_parse_pair_round_trip() -> None:
    assert pair_name(1, 3) == "S1_D3"
    assert parse_pair("S1_D3") == (1, 3)
    assert parse_pair("s01-d02") == (1, 2)
    assert parse_pair(pair_name(12, 7)) == (12, 7)
    assert parse_pair("aux-1") is None
    assert parse_pair("S1_D3 760") is None


@pytest.mark.parametrize(
    ("measure", "label"),
    [("760", "760 nm"), ("762.5", "762.5 nm"), ("hbo", "HbO"), ("hbt", "HbT"), ("", "other")],
)
def test_measure_label(measure: str, label: str) -> None:
    assert measure_label(measure) == label


# ---------------------------------------------------------------------------
# wavelength_columns
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("names", "columns"),
    [
        (["S1_D1 760", "S2_D2 760", "S1_D1 850", "S2_D2 850"], [[0, 1], [2, 3]]),
        (["S1_D1 760", "S1_D1 850", "S2_D2 760", "S2_D2 850"], [[0, 2], [1, 3]]),
    ],
    ids=["homer order", "interleaved"],
)
def test_wavelength_columns_find_each_pairs_channel(
    names: list[str], columns: list[list[int]]
) -> None:
    layout = wavelength_columns(describe_channels(names))

    assert layout.pairs == ("S1_D1", "S2_D2")
    assert layout.wavelengths_nm == (760.0, 850.0)
    np.testing.assert_array_equal(layout.columns, columns)


def test_wavelength_columns_skip_other_channels_but_count_their_positions() -> None:
    channels = describe_channels(["aux 1", "S1_D1 760", "S1_D1 hbo", "S1_D1 850"])

    layout = wavelength_columns(channels)

    assert layout.pairs == ("S1_D1",)
    np.testing.assert_array_equal(layout.columns, [[1], [3]])


def test_wavelength_columns_reject_a_repeated_channel() -> None:
    channels = describe_channels(["S1_D1 760", "S1_D1 850", "S1_D1 760"])

    with pytest.raises(ValueError, match="S1_D1 760 appears twice; keep one channel per name"):
        wavelength_columns(channels)


def test_wavelength_columns_reject_a_missing_wavelength() -> None:
    channels = describe_channels(["S1_D1 760", "S3_D3 760", "S1_D1 850"])

    with pytest.raises(ValueError, match="Pair S3_D3 has no 850 nm channel"):
        wavelength_columns(channels)


def test_wavelength_columns_without_wavelengths_are_empty() -> None:
    layout = wavelength_columns(describe_channels(["aux 1", "S1_D1 hbo"]))

    assert layout.pairs == ()
    assert layout.wavelengths_nm == ()
    assert layout.columns.shape == (0, 0)


def test_wavelength_columns_are_read_only() -> None:
    layout = wavelength_columns(describe_channels(["S1_D1 760", "S1_D1 850"]))

    with pytest.raises(ValueError, match="read-only"):
        layout.columns[0, 0] = 1
