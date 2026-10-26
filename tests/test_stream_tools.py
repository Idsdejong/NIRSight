from __future__ import annotations

from pathlib import Path

import numpy as np
from mne_lsl.lsl import StreamInfo
from scipy.io import savemat

from fnirs_streaming.check_network import is_virtual_adapter
from fnirs_streaming.mock_stream import synthetic_sample
from fnirs_streaming.record_stream import parse_snirf_channels
from fnirs_streaming.replay_stream import load_fnirs_data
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
