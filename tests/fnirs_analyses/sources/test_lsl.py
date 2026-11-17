"""LSL input contracts: pure parsing, fake inlets, and local network round trips."""

from __future__ import annotations

import time
from collections import deque
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from mne_lsl.lsl import StreamInfo, StreamOutlet, local_clock

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.session.capture import Capture
from fnirs_analyses.sources import lsl
from fnirs_analyses.sources.base import SourceInfo
from fnirs_analyses.sources.lsl import (
    LslSource,
    LslStream,
    discover,
    marker_values,
    same_host_markers,
)
from tests.fnirs_analyses import helpers

DATA = LslStream("data", "NIRS", "data-id", "host", 2, 4.0)
MARKERS = LslStream("events", "Markers", "marker-id", "host", 1, 0.0)
INFO = SourceInfo(
    "data", "lsl", describe_channels(["S1_D1 760", "S1_D1 850"]), 4.0, None, "events", None
)


class Inlet:
    """Scripted non-blocking inlet with a counted clock correction."""

    def __init__(self, chunks=(), *, dtype=np.float32, names=None, xml=None) -> None:
        self.chunks = deque(chunks)
        self.dtype = dtype
        self.names = names
        self.xml = xml
        self.corrections = 0
        self.closed = False

    def pull_chunk(self, *, timeout, max_samples):
        assert timeout == 0.0 and max_samples == lsl.PULL_SAMPLES
        return self.chunks.popleft() if self.chunks else ([], np.empty(0))

    def time_correction(self, *, timeout):
        self.corrections += 1
        return self.corrections * 0.001

    def get_sinfo(self, *, timeout):
        return SimpleNamespace(get_channel_names=lambda: self.names, as_xml=self.xml)

    def close_stream(self):
        self.closed = True


def test_marker_values_accept_text_and_numbers() -> None:
    samples = [
        [3],
        [4.0],
        [np.int32(-2)],
        [3.5],
        ["3"],
        [" rest "],
        ["3.0"],
        [b"task"],
        [np.nan],
        [""],
        [1, 2],
    ]
    kept, values = marker_values(samples)
    np.testing.assert_array_equal(kept, [1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0])
    assert values.tolist() == ["3", "4", "-2", "3.5", "3", "rest", "3.0", "task"]
    assert values.dtype.kind == "U"


def test_same_host_markers_prefer_type_then_name() -> None:
    other = LslStream("a", "other", "a", "host", 1, 0)
    remote = LslStream("a", "Markers", "b", "remote", 1, 0)
    assert same_host_markers(DATA, [DATA, other, remote, MARKERS]) == MARKERS
    assert same_host_markers(DATA, [DATA, remote]) is None
    assert same_host_markers(DATA, [other]) == other


def test_same_host_markers_never_pick_a_two_channel_stream() -> None:
    echo = LslStream("NIRStarTriggers", "Markers", "echo", "host", 2, 0)
    assert same_host_markers(DATA, [DATA, echo]) is None
    assert same_host_markers(DATA, [DATA, echo, MARKERS]) == MARKERS


def test_poll_drains_copies_drops_times_and_refreshes_clock(monkeypatch, caplog) -> None:
    monkeypatch.setattr(lsl, "PULL_SAMPLES", 3)
    values = np.arange(6, dtype=np.float32).reshape(3, 2)
    inlet = Inlet(
        [(values, [10.0, 10.25, 10.5]), (values, [10.5, 10.4, 10.75]), (values[:1], [11.0])]
    )
    markers = Inlet([([["3"], [""]], [9.0, 10.0])])
    clock = helpers.FakeClock()
    source = LslSource(INFO, inlet, markers, clock=clock)
    result = source.poll()
    np.testing.assert_array_equal(result.times, [10, 10.25, 10.5, 10.75, 11])
    np.testing.assert_array_equal(
        result.values, [values[0], values[1], values[2], values[2], values[0]]
    )
    assert result.values.dtype == np.float64
    values[:] = -1
    assert result.values[0, 0] == 0
    np.testing.assert_array_equal(result.marker_times, [9])
    assert source.clock_offset_seconds == 0.001
    source.poll()
    assert inlet.corrections == 1
    clock.advance(lsl.CLOCK_REFRESH_SECONDS)
    source.poll()
    assert source.clock_offset_seconds == 0.002
    assert "non-increasing" in caplog.text and "one non-empty value" in caplog.text
    assert not source.exhausted
    source.close()
    assert inlet.closed and markers.closed


def test_open_info_names_and_refusals(monkeypatch) -> None:
    inlet = Inlet(names=["S1_D1 760", "S1_D1 850"])
    monkeypatch.setattr(lsl, "_inlet", lambda stream, timeout: inlet)
    source = LslSource.open(DATA, None)
    assert [c.name for c in source.info.channels] == ["S1_D1 760", "S1_D1 850"]
    assert source.info.channels[0].pair == "S1_D1"
    assert source.info.montage is None and source.info.kind == "lsl"
    assert source.info.ignored_columns == 0
    inlet.names = ["", None]
    assert [c.name for c in LslSource.open(DATA, None).info.channels] == [
        "channel 1",
        "channel 2",
    ]
    with pytest.raises(ValueError, match="irregular"):
        LslSource.open(MARKERS, None)
    inlet.dtype = "string"
    with pytest.raises(ValueError, match="text"):
        LslSource.open(DATA, None)
    assert inlet.closed


def test_aurora_columns_keep_only_the_raw_wavelengths(monkeypatch, tmp_path) -> None:
    pairs = ("S1-D1", "S2-D1")
    names = ["Frame Counter"] + [
        f"{pair}:{measure}" for measure in ("760", "850", "HbO", "HbR") for pair in pairs
    ]
    stream = LslStream("Aurora", "NIRS", "aurora-id", "host", len(names), 10.0)
    row = np.arange(len(names), dtype=np.float32)
    inlet = Inlet([(np.stack([row, row + 100]), [1.0, 1.1])], names=names)
    monkeypatch.setattr(lsl, "_inlet", lambda stream, timeout: inlet)

    source = LslSource.open(stream, None)
    chunk = source.poll()

    info = source.info
    assert [c.name for c in info.channels] == ["S1_D1 760", "S2_D1 760", "S1_D1 850", "S2_D1 850"]
    assert [c.index for c in info.channels] == [0, 1, 2, 3]
    assert info.ignored_columns == 5
    np.testing.assert_array_equal(chunk.values, [[1, 2, 3, 4], [101, 102, 103, 104]])
    Capture(tmp_path / "capture_nirs.snirf", info, "01").close()  # it accepts the channels


def _aurora_xml(channels: list[tuple[str, str, str | None]]) -> str:
    """Return stream XML shaped as Aurora 2025.2.6 sends it: label, type and wavelength."""
    entries = "".join(
        f"<channel><label>{label}</label><type>{kind}</type>"
        + ("" if nm is None else f"<wavelength>{nm}</wavelength>")
        + "</channel>"
        for label, kind, nm in channels
    )
    return f"<?xml version='1.0'?><info><desc><channels>{entries}</channels></desc></info>"


def test_aurora_metadata_names_its_columns(monkeypatch, tmp_path) -> None:
    labels = ("1-1:1", "2-1:2")
    described = [("frame", "nirs_frame", None)]
    for kind, nm in (("nirs_raw", "760.000000"), ("nirs_raw", "850.000000")):
        described += [(label, kind, nm) for label in labels]
    for kind in ("nirs_hbo", "nirs_hbr"):
        described += [(label, kind, None) for label in labels]
    names = [label for label, _, _ in described]
    stream = LslStream("Aurora", "NIRS", "aurora-id", "host", len(names), 10.0)
    row = np.arange(len(names), dtype=np.float32)
    inlet = Inlet([(row[None, :], [1.0])], names=names, xml=_aurora_xml(described))
    monkeypatch.setattr(lsl, "_inlet", lambda stream, timeout: inlet)

    source = LslSource.open(stream, None)

    info = source.info
    assert [c.name for c in info.channels] == ["S1_D1 760", "S2_D1 760", "S1_D1 850", "S2_D1 850"]
    assert info.ignored_columns == 5
    np.testing.assert_array_equal(source.poll().values, [[1, 2, 3, 4]])
    Capture(tmp_path / "capture_nirs.snirf", info, "01").close()  # it accepts the channels


def test_described_names_keep_names_the_metadata_does_not_fit() -> None:
    names = ["1-1:1", "1-1:1"]
    raw = [("1-1:1", "nirs_raw", "760"), ("1-1:1", "nirs_raw", "850")]
    assert lsl.described_names(_aurora_xml(raw), names) == ["S1_D1 760", "S1_D1 850"]
    assert lsl.described_names(None, names) == names
    assert lsl.described_names("not xml", names) == names
    assert lsl.described_names(_aurora_xml(raw[:1]), names) == names  # another column count
    odd = [("S1-D1", "nirs_raw", "760"), ("1-1:1", "nirs_raw", "")]
    assert lsl.described_names(_aurora_xml(odd), names) == names


def test_a_stream_without_raw_wavelengths_keeps_every_column() -> None:
    hb = ["S1_D1 hbo", "S1_D1 hbr"]
    assert lsl.raw_channels(hb)[1] is None
    assert lsl.raw_channels(["S1_D1 760", "S1_D1 850"])[1] is None


def test_open_uses_only_clocksync(monkeypatch) -> None:
    inlet = Inlet()
    calls = []
    resolved = SimpleNamespace(name=DATA.name, hostname=DATA.hostname)
    monkeypatch.setattr(lsl, "resolve_streams", lambda **kw: calls.append(kw) or [resolved])
    monkeypatch.setattr(lsl, "StreamInlet", lambda info, **kw: calls.append(kw) or inlet)
    inlet.open_stream = lambda **kw: None
    assert lsl._inlet(DATA, 2.0) is inlet
    assert calls == [
        {"timeout": 2.0, "minimum": 1, "source_id": DATA.source_id},
        {"processing_flags": ("clocksync",)},
    ]


@pytest.fixture
def outlets():
    """Own uniquely identified data and integer/text marker outlets for local tests."""
    key = uuid4().hex
    data_info = StreamInfo(f"test-data-{key}", "NIRS", 2, 4.0, "float64", f"data-{key}")
    data_info.set_channel_names(["S1_D1 760", "S1_D1 850"])
    integer_info = StreamInfo(f"test-int-{key}", "Markers", 1, 0.0, "int32", f"int-{key}")
    text_info = StreamInfo(f"test-text-{key}", "Markers", 1, 0.0, "string", f"text-{key}")
    outlets = tuple(StreamOutlet(info) for info in (data_info, integer_info, text_info))
    yield outlets
    del outlets


@pytest.mark.lsl
@pytest.mark.parametrize("marker_index", [1, 2])
def test_local_discovery_delivery_and_reopening(outlets, marker_index) -> None:
    streams = []

    def all_found():
        streams[:] = discover(1.0)
        return {o.name for o in outlets} <= {s.name for s in streams}

    helpers.wait_for(all_found, timeout_seconds=10.0)
    data = next(s for s in streams if s.name == outlets[0].name)
    markers = next(s for s in streams if s.name == outlets[marker_index].name)
    for _ in range(2):
        source = LslSource.open(data, markers)
        try:
            assert outlets[0].wait_for_consumers(2.0)
            assert outlets[marker_index].wait_for_consumers(2.0)
            time.sleep(0.05)
            start = local_clock()
            expected = np.array([start, start + 0.25, start + 0.5])
            outlets[0].push_chunk(np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]]), expected)
            value = ["3"] if marker_index == 2 else np.array([3], dtype=np.int32)
            outlets[marker_index].push_sample(value, start)
            received, events = [], []

            def complete():
                chunk = source.poll()
                received.extend(chunk.times)
                events.extend(chunk.marker_values)
                return len(received) >= 3 and len(events) >= 1

            helpers.wait_for(complete)
            assert len(received) == 3 and events == ["3"]
            assert np.all(np.diff(received) > 0)
            assert source.poll().is_empty
        finally:
            source.close()
