"""Tests for core/channels.py: name parsing and the per-channel summaries."""

from __future__ import annotations

import pytest

from fnirs_analyses.core.channels import (
    ChannelInfo,
    describe_channels,
    measure_label,
    measures,
    pair_name,
    pairs,
    parse_pair,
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
