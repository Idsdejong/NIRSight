from __future__ import annotations

import numpy as np
from mne_lsl.lsl import StreamInfo

from fnirs_live.mock_stream import synthetic_sample
from fnirs_live.stream_info import stream_summary


def test_synthetic_sample_is_finite_and_has_requested_width() -> None:
    sample = synthetic_sample(index=10, n_channels=8, sfreq=10.0)

    assert sample.shape == (8,)
    assert sample.dtype == np.float32
    assert np.isfinite(sample).all()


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
