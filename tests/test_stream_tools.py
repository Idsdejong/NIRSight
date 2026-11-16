from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pytest
from mne_lsl.lsl import StreamInfo
from scipy.io import savemat

from fnirs_streaming.check_network import is_virtual_adapter
from fnirs_streaming.markers import load_triggers, marker_stream_info
from fnirs_streaming.mock_stream import mock_trigger, synthetic_sample
from fnirs_streaming.record_stream import _write_stimuli, parse_snirf_channels
from fnirs_streaming.replay_stream import (
    FALLBACK_TRIGGER,
    Received,
    aurora_layout,
    aurora_sample,
    load_fnirs_data,
    trigger_frame,
    trigger_value,
    triggers_by_sample,
    write_triggers,
)
from fnirs_streaming.session_start import consumer_summary, wait_for_start
from fnirs_streaming.stream_info import stream_summary
from fnirs_streaming.validate_aurora import parse_nirs_channel

# ---------------------------------------------------------------------------
# mock_stream
# ---------------------------------------------------------------------------


def test_synthetic_sample_is_finite_and_has_requested_width() -> None:
    sample = synthetic_sample(index=10, n_channels=8, sfreq=10.0)

    assert sample.shape == (8,)
    assert sample.dtype == np.float32
    assert np.isfinite(sample).all()


# ---------------------------------------------------------------------------
# stream_info
# ---------------------------------------------------------------------------


def test_stream_summary_contains_transport_fields() -> None:
    info = StreamInfo(
        name="test-stream",
        stype="NIRS-mock",
        n_channels=2,
        sfreq=10.0,
        dtype="float32",
        source_id="test-source",
    )
    info.set_channel_names(["one", "two"])
    info.set_channel_types("misc")
    info.set_channel_units("none")

    summary = stream_summary(info)

    assert summary["name"] == "test-stream"
    assert summary["source_id"] == "test-source"
    assert summary["channel_count"] == 2
    assert summary["channel_names"] == ["one", "two"]


# ---------------------------------------------------------------------------
# check_network — is_virtual_adapter
# ---------------------------------------------------------------------------


def test_virtual_adapter_hyper_v() -> None:
    assert is_virtual_adapter("vEthernet (Default Switch)") is True


def test_virtual_adapter_docker() -> None:
    assert is_virtual_adapter("Docker Desktop Ethernet") is True


def test_virtual_adapter_vmware() -> None:
    assert is_virtual_adapter("VMware Network Adapter VMnet8") is True


def test_real_adapter_not_flagged() -> None:
    assert is_virtual_adapter("Intel(R) Wi-Fi 6 AX201 160MHz") is False


def test_real_adapter_ethernet_not_flagged() -> None:
    assert is_virtual_adapter("Realtek PCIe GbE Family Controller") is False


# ---------------------------------------------------------------------------
# validate_aurora — parse_nirs_channel
# ---------------------------------------------------------------------------


def test_parse_nirs_channel_wavelength() -> None:
    result = parse_nirs_channel("S1_D2 760")
    assert result == {"source": 1, "detector": 2, "wavelength": 760.0}


def test_parse_nirs_channel_decimal_wavelength() -> None:
    result = parse_nirs_channel("S3_D4 850.5")
    assert result == {"source": 3, "detector": 4, "wavelength": 850.5}


def test_parse_nirs_channel_chromophore() -> None:
    result = parse_nirs_channel("S1_D1 hbo")
    assert result == {"source": 1, "detector": 1, "chromophore": "hbo"}


def test_parse_nirs_channel_hbr() -> None:
    result = parse_nirs_channel("S2_D3 HbR")
    assert result == {"source": 2, "detector": 3, "chromophore": "hbr"}


def test_parse_nirs_channel_no_match() -> None:
    assert parse_nirs_channel("mock-01") is None
    assert parse_nirs_channel("EEG Fp1") is None


# ---------------------------------------------------------------------------
# record_stream — parse_snirf_channels
# ---------------------------------------------------------------------------


def test_parse_snirf_channels_two_wavelengths() -> None:
    names = ["S1_D1 760", "S1_D1 850", "S2_D1 760", "S2_D1 850"]
    measurements, wavelengths = parse_snirf_channels(names)

    assert wavelengths == [760.0, 850.0]
    assert len(measurements) == 4
    assert measurements[0] == {"source_index": 1, "detector_index": 1, "wavelength_index": 1}
    assert measurements[1] == {"source_index": 1, "detector_index": 1, "wavelength_index": 2}
    assert measurements[2] == {"source_index": 2, "detector_index": 1, "wavelength_index": 1}
    assert measurements[3] == {"source_index": 2, "detector_index": 1, "wavelength_index": 2}


def test_parse_snirf_channels_non_nirs_get_placeholder() -> None:
    names = ["mock-01", "S1_D1 760"]
    measurements, wavelengths = parse_snirf_channels(names)

    assert wavelengths == [760.0]
    assert measurements[0] == {"source_index": 0, "detector_index": 0, "wavelength_index": 0}
    assert measurements[1] == {"source_index": 1, "detector_index": 1, "wavelength_index": 1}


def test_parse_snirf_channels_empty() -> None:
    measurements, wavelengths = parse_snirf_channels([])
    assert measurements == []
    assert wavelengths == []


# ---------------------------------------------------------------------------
# replay_stream — read_nirs
# ---------------------------------------------------------------------------


def test_read_nirs_names_channels_from_measurement_list(tmp_path: Path) -> None:
    path = tmp_path / "run.nirs"
    intensity = np.arange(6, dtype=np.float64).reshape(3, 2)
    savemat(
        str(path),
        {
            "d": intensity,
            "t": [[0.0], [0.256], [0.512]],
            "SD": {"Lambda": [760.0, 850.0], "MeasList": [[1, 3, 1, 1], [1, 3, 1, 2]]},
        },
        appendmat=False,
    )

    data, channel_names, sfreq = load_fnirs_data(str(path))

    assert channel_names == ["S1_D3 760", "S1_D3 850"]
    assert data.dtype == np.float32
    np.testing.assert_array_equal(data, intensity)
    assert np.isclose(sfreq, 1 / 0.256)


# ---------------------------------------------------------------------------
# replay_stream — the Aurora simulator
# ---------------------------------------------------------------------------


def test_aurora_layout_groups_wavelengths_and_adds_the_other_columns() -> None:
    names = ["S1_D1 760", "S1_D1 850", "S2_D1 760", "S2_D1 850"]

    order, labels = aurora_layout(names)
    sample = aurora_sample(7, np.array([1.0, 2.0, 3.0, 4.0]), order)

    assert order.tolist() == [0, 2, 1, 3]
    assert labels == [
        "Frame Counter",
        "S1-D1:760",
        "S2-D1:760",
        "S1-D1:850",
        "S2-D1:850",
        "S1-D1:HbO",
        "S2-D1:HbO",
        "S1-D1:HbR",
        "S2-D1:HbR",
    ]
    assert sample.tolist() == [7, 1, 3, 2, 4, 0, 0, 0, 0]


def test_aurora_layout_refuses_what_it_cannot_lay_out() -> None:
    with pytest.raises(ValueError, match="S2_D1 has no 850"):
        aurora_layout(["S1_D1 760", "S1_D1 850", "S2_D1 760"])
    with pytest.raises(ValueError, match="LAYOUT = 'file'"):
        aurora_layout(["S1_D1 hbo", "S1_D1 hbr"])


def test_trigger_values_and_frames_follow_aurora() -> None:
    assert [trigger_value(raw) for raw in (3, 3.0, "9", 0, 255)] == [3, 3, 9, 0, 255]
    assert {trigger_value(raw) for raw in (256, -1, 2.5, "rest", None, float("nan"))} == {
        FALLBACK_TRIGGER
    }
    assert trigger_frame(100.0 + 12.34, 100.0, 10.0) == 123
    assert trigger_frame(99.0, 100.0, 10.0) == 0


def test_write_triggers_writes_one_row_per_trigger(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    rows = [Received(12, 1.2, 101.2, 101.23, 3)]

    path = write_triggers(rows, tmp_path, datetime(2026, 11, 16, 9, 0, tzinfo=UTC))

    assert path.name == "aurora_simulator_20261116T090000Z_triggers.tsv"
    assert path.read_text(encoding="utf-8").splitlines() == [
        "frame\tseconds\tframe_lsl_time\tsent_lsl_time\tvalue",
        "12\t1.200\t101.200000\t101.230000\t3",
    ]


# ---------------------------------------------------------------------------
# triggers: markers, replay, mock, record
# ---------------------------------------------------------------------------


def test_nirs_triggers_use_the_column_as_value_and_the_first_sample_as_zero(
    tmp_path: Path,
) -> None:
    path = tmp_path / "run.nirs"
    marks = np.zeros((4, 3))
    marks[0, 0] = 1  # condition 1 at the first sample
    marks[2, 2] = 1  # condition 3 at the third
    savemat(
        str(path),
        {"d": np.ones((4, 1)), "t": [[100.0], [100.5], [101.0], [101.5]], "s": marks},
        appendmat=False,
    )

    assert load_triggers(str(path)) == [(0.0, 1), (1.0, 3)]


def test_marker_stream_info_is_an_irregular_int_marker_stream() -> None:
    info = marker_stream_info("Aurora Triggers", "test-markers")

    assert (info.stype, info.n_channels, info.sfreq) == ("Markers", 1, 0.0)
    assert np.dtype(info.dtype) == np.int32


def test_triggers_by_sample_maps_onsets_to_the_nearest_sample() -> None:
    triggers = [(0.0, 1), (19.968, 2), (20.0, 3), (999.0, 4)]

    by_sample = triggers_by_sample(triggers, sfreq=3.90625, n_samples=100)

    assert by_sample == {0: [1], 78: [2, 3], 99: [4]}


def test_mock_trigger_alternates_rest_and_task_blocks() -> None:
    sent = {i: mock_trigger(i, sfreq=10.0, interval=2.0) for i in range(61)}

    assert {i: v for i, v in sent.items() if v is not None} == {0: 1, 20: 2, 40: 1, 60: 2}
    assert mock_trigger(0, sfreq=10.0, interval=None) is None


def test_write_stimuli_puts_value_k_in_stim_group_k(tmp_path: Path) -> None:
    with h5py.File(tmp_path / "rec.snirf", "w") as f:
        _write_stimuli(f, [(10.0, 3), (12.0, 1), (15.0, 3)])

        assert sorted(f["nirs1"]) == ["stim1", "stim2", "stim3"]
        assert f["nirs1/stim3/name"][()] == b"3"
        np.testing.assert_array_equal(f["nirs1/stim3/data"][()], [[10, 0, 1], [15, 0, 1]])
        np.testing.assert_array_equal(f["nirs1/stim1/data"][()], [[12, 0, 1]])
        assert f["nirs1/stim2/data"].shape == (0, 3)


# ---------------------------------------------------------------------------
# session_start
# ---------------------------------------------------------------------------


class _FakeOutlet:
    """Reports a consumer from the ``connect_after``-th check on."""

    def __init__(self, connect_after: int) -> None:
        self.checks = 0
        self.connect_after = connect_after

    @property
    def has_consumers(self) -> bool:  # a property, as on mne_lsl's StreamOutlet
        self.checks += 1
        return self.checks >= self.connect_after


def test_consumer_summary() -> None:
    outlets = {"data": _FakeOutlet(0), "triggers": _FakeOutlet(99)}

    assert consumer_summary(outlets) == "data: connected · triggers: waiting"


def test_wait_for_start_consumers_waits_for_every_stream() -> None:
    data, triggers = _FakeOutlet(1), _FakeOutlet(4)

    wait_for_start({"data": data, "triggers": triggers}, "consumers", poll_seconds=0.0)

    assert triggers.checks >= 4


def test_wait_for_start_enter_and_now() -> None:
    never = _FakeOutlet(10**9)

    wait_for_start({"data": never}, "enter", poll_seconds=0.01, read_line=lambda: "")
    wait_for_start({"data": never}, "now")

    with pytest.raises(SystemExit):
        wait_for_start({"data": never}, "later")
