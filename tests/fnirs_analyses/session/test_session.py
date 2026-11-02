"""Tests for session/session.py: end-to-end chunk invariance, recomputation, commands, quality,
the stream status, snapshots, messages, the model commands and lag, and S01R1."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.classify.bundle import save_bundle
from fnirs_analyses.core.baseline import (
    BaselineRule,
    BaselineWindow,
    FirstSeconds,
    ProtocolBaseline,
)
from fnirs_analyses.core.protocol import Protocol, load_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.nirs import read_nirs
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, Preset
from fnirs_analyses.session.commands import (
    MAX_SPEED,
    LoadBundle,
    Pause,
    Resume,
    Seek,
    SetBaselineRule,
    SetParticipantAge,
    SetProcessingSampleRate,
    SetProtocol,
    SetSpeed,
    SetViewPreset,
    StopModel,
)
from fnirs_analyses.session.messages import MAX_MESSAGES
from fnirs_analyses.session.session import MAX_STEP_SECONDS, Session
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import Level, RunState, Snapshot
from fnirs_analyses.sources.base import Chunk
from fnirs_analyses.sources.file import FileSource
from fnirs_analyses.sources.reader import SyncFeed
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
RULES = [FirstSeconds(20.0), ProtocolBaseline()]
TWO_SECONDS = [8] * 60  # 2 s chunks of the 120 s synthetic recording at 4 Hz


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


@pytest.fixture
def noisy(rng: np.random.Generator) -> Recording:
    return helpers.as_recording(helpers.synthetic_recording(noise=0.01, rng=rng))


def settings_with(rule: BaselineRule, protocol: Protocol | None = PROTOCOL) -> SessionSettings:
    return SessionSettings(protocol=protocol, baseline_rule=rule)


def started(recording: Recording, settings: SessionSettings, steps: int) -> Session:
    session = Session(helpers.recording_feed(recording, TWO_SECONDS), settings)
    for _ in range(steps):
        session.step()
    return session


def run(
    recording: Recording,
    sizes: Sequence[int],
    settings: SessionSettings = DEFAULT_SETTINGS,
) -> Session:
    session = Session(helpers.recording_feed(recording, sizes), settings)
    for _ in range(len(sizes) + 1):
        session.step()
    return session


def oracle(
    recording: Recording, window: BaselineWindow, preset: Preset = REFERENCE
) -> dict[Tap, np.ndarray]:
    context = PipelineContext(recording.channels, recording.sfreq, recording.montage, window)
    return Pipeline.build(preset, context).push(
        recording.times - recording.times[0], recording.intensities
    )


def assert_taps_equal(found: Snapshot, expected: Snapshot | dict[Tap, np.ndarray]) -> None:
    expected_taps = expected.taps if isinstance(expected, Snapshot) else expected
    assert list(found.taps) == list(expected_taps)
    for tap, view in found.taps.items():
        values = expected_taps[tap]
        if isinstance(expected, Snapshot):
            np.testing.assert_array_equal(view.times, values.times, err_msg=tap)
            values = values.values
        np.testing.assert_array_equal(view.values, values, err_msg=tap)


def assert_same_result(found: Snapshot, expected: Snapshot) -> None:
    assert_taps_equal(found, expected)
    assert found.triggers == expected.triggers
    assert found.baseline == expected.baseline
    assert found.stream.gaps == expected.stream.gaps
    found_flags, expected_flags = found.quality.baseline, expected.quality.baseline
    assert found_flags.flags == expected_flags.flags
    for name in ("cv_percent", "sci", "cardiac_percent"):
        np.testing.assert_array_equal(
            getattr(found_flags.metrics, name), getattr(expected_flags.metrics, name)
        )


def texts(session: Session, level: Level | None = None) -> list[str]:
    messages = session.snapshot().messages
    return [m.text for m in messages if level is None or m.level == level]


# ---------------------------------------------------------------------------
# chunk invariance and recomputation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rule", RULES, ids=["first seconds", "protocol"])
def test_every_chunking_gives_the_one_chunk_result(noisy: Recording, rule: BaselineRule) -> None:
    whole = run(noisy, [480], settings_with(rule)).snapshot()

    assert whole.baseline.window == BaselineWindow(0.0, 20.0)
    assert_taps_equal(whole, {"raw": noisy.intensities, **oracle(noisy, whole.baseline.window)})
    for name, sizes in helpers.chunkings(480, seed=0).items():
        chunked = run(noisy, sizes, settings_with(rule)).snapshot()
        try:
            assert_same_result(chunked, whole)
        except AssertionError as error:
            raise AssertionError(f"{name}: {error}") from error


def test_a_protocol_change_keeps_the_pipeline_under_first_seconds(recording: Recording) -> None:
    session = run(recording, TWO_SECONDS, settings_with(FirstSeconds(20.0), protocol=None))
    pipeline = session.pipeline

    session.step([SetProtocol(PROTOCOL)])

    assert session.pipeline is pipeline
    assert session.snapshot().settings.protocol is PROTOCOL
    assert texts(session)[-1] == "Protocol synthetic"


def test_a_protocol_resolves_the_protocol_baseline(recording: Recording) -> None:
    session = run(recording, TWO_SECONDS, settings_with(ProtocolBaseline(), protocol=None))
    assert session.snapshot().baseline.window is None

    session.step([SetProtocol(PROTOCOL)])
    snapshot = session.snapshot()

    window = BaselineWindow(0.0, 20.0)
    assert snapshot.baseline.window == window
    assert_taps_equal(snapshot, {"raw": recording.intensities, **oracle(recording, window)})
    assert texts(session)[-3:] == [
        "Protocol synthetic",
        "Baseline 0.0–20.0 s",
        "Quality flags from the baseline: 0 good, 0 check, 4 bad",
    ]


def test_without_markers_first_seconds_still_gives_od_and_flags(recording: Recording) -> None:
    recording = dataclasses.replace(recording, triggers=())

    snapshot = run(recording, TWO_SECONDS, settings_with(FirstSeconds(20.0))).snapshot()

    od = snapshot.taps["od"]
    assert np.all(np.isnan(od.values[od.times < 20]))
    assert np.all(np.isfinite(od.values[od.times >= 20]))
    assert snapshot.quality.baseline is not None
    assert snapshot.triggers == ()


def test_without_markers_the_protocol_baseline_stays_unknown(recording: Recording) -> None:
    recording = dataclasses.replace(recording, triggers=())

    snapshot = run(recording, TWO_SECONDS, settings_with(ProtocolBaseline())).snapshot()

    assert snapshot.baseline == dataclasses.replace(snapshot.baseline, window=None, complete=False)
    assert np.all(np.isnan(snapshot.taps["od"].values))
    assert snapshot.quality.baseline is None
    assert snapshot.stream.state is RunState.FINISHED


def test_a_late_baseline_marker_recomputes_to_the_on_time_result(noisy: Recording) -> None:
    chunks = helpers.recording_chunks(noisy, TWO_SECONDS)
    assert chunks[10].marker_times.tolist() == [20.0]
    chunks[20] = dataclasses.replace(
        chunks[20], marker_times=chunks[10].marker_times, marker_values=chunks[10].marker_values
    )
    chunks[10] = dataclasses.replace(
        chunks[10], marker_times=np.empty(0), marker_values=np.empty(0, np.int64)
    )
    session = Session(
        helpers.ScriptedFeed(FileSource(noisy).info, chunks), settings_with(ProtocolBaseline())
    )

    for _ in range(18):
        session.step()
    assert session.snapshot().stream.newest_time == 35.75
    assert session.snapshot().baseline.window == BaselineWindow(0.0, 30.0)

    for _ in range(3):
        session.step()
    assert session.snapshot().baseline.window == BaselineWindow(0.0, 20.0)
    assert texts(session)[-2] == "Baseline changed to 0.0–20.0 s; recomputed 168 samples"
    assert texts(session)[-1].startswith("Quality flags from the baseline")

    for _ in range(40):
        session.step()
    on_time = run(noisy, TWO_SECONDS, settings_with(ProtocolBaseline())).snapshot()
    assert_same_result(session.snapshot(), on_time)


def test_markers_before_the_first_sample_land_on_the_session_axis(recording: Recording) -> None:
    early = Chunk(
        times=np.empty(0),
        values=np.empty((0, len(recording.channels))),
        marker_times=np.array([recording.times[0] - 1.0]),
        marker_values=np.array([9]),
    )
    chunks = [early, *helpers.recording_chunks(recording, [480])]
    session = Session(helpers.ScriptedFeed(FileSource(recording).info, chunks))

    session.step()
    assert session.snapshot().stream.state is RunState.WAITING
    session.step()

    assert session.snapshot().triggers[:2] == (Trigger(-1.0, 9), Trigger(0.0, 1))


def test_shifted_source_times_give_the_same_result(recording: Recording) -> None:
    shifted = dataclasses.replace(
        recording,
        times=recording.times + 1000.0,
        triggers=tuple(Trigger(t.time + 1000.0, t.value) for t in recording.triggers),
    )

    found = run(shifted, TWO_SECONDS, settings_with(ProtocolBaseline())).snapshot()

    expected = run(recording, TWO_SECONDS, settings_with(ProtocolBaseline())).snapshot()
    assert_same_result(found, expected)


# ---------------------------------------------------------------------------
# view preset and baseline rule
# ---------------------------------------------------------------------------


def test_a_view_preset_change_rebuilds_the_pipeline_only(recording: Recording) -> None:
    session = started(recording, settings_with(FirstSeconds(20.0)), 30)
    pipeline, flags = session.pipeline, session.snapshot().quality.baseline

    session.step([SetViewPreset(Preset("No filters", REFERENCE.stages[:2]))])
    snapshot = session.snapshot()

    assert session.pipeline is not pipeline
    np.testing.assert_array_equal(snapshot.taps["filtered"].values, snapshot.taps["hb"].values)
    assert snapshot.quality.baseline is flags
    assert snapshot.settings.view_preset.name == "No filters"
    assert texts(session)[-1] == "View preset No filters; recomputed 240 samples"


def test_a_placeholder_preset_gives_a_warning_and_changes_nothing(
    recording: Recording, placeholder_preset: Preset
) -> None:
    session = started(recording, DEFAULT_SETTINGS, 30)
    pipeline = session.pipeline

    session.step([SetViewPreset(placeholder_preset)])

    assert session.pipeline is pipeline
    assert session.settings.view_preset is REFERENCE
    assert texts(session, Level.WARNING)[-1].startswith(
        "Preset 'With a placeholder' uses placeholder methods"
    )


def test_age_and_ts_rate_reach_the_view_pipeline_and_recompute(recording: Recording) -> None:
    settings = dataclasses.replace(settings_with(FirstSeconds(20.0)), view_preset=TS_INSPIRED)
    session = started(recording, settings, 30)
    assert "needs the participant's age" in session.snapshot().unavailable_taps["hb"]

    session.step([SetParticipantAge(0)])
    before = session.snapshot().taps["hb"].values.copy()
    session.step([SetParticipantAge(30), SetProcessingSampleRate(4.5)])
    snapshot = session.snapshot()

    assert session.pipeline.context.participant_age_years == 30
    assert session.pipeline.context.processing_sample_rate_hz == 4.5
    assert (
        snapshot.settings.participant_age_years,
        snapshot.settings.processing_sample_rate_hz,
    ) == (
        30,
        4.5,
    )
    assert not np.array_equal(snapshot.taps["hb"].values, before)
    assert texts(session)[-2:] == [
        "Participant age 30 years; recomputed 248 samples",
        "Processing sample rate 4.5 Hz; recomputed 248 samples",
    ]


def test_unsetting_age_and_rate_says_what_is_used_instead(recording: Recording) -> None:
    session = started(recording, settings_with(FirstSeconds(20.0)), 30)

    session.step([SetParticipantAge(None), SetProcessingSampleRate(None)])

    assert texts(session)[-2:] == [
        "Participant age not set; recomputed 240 samples",
        "Processing sample rate the source's 4 Hz; recomputed 240 samples",
    ]


def test_a_rule_change_mid_run_recomputes_to_the_new_window(recording: Recording) -> None:
    session = started(recording, settings_with(FirstSeconds(20.0)), 30)

    session.step([SetBaselineRule(FirstSeconds(30.0))])
    for _ in range(30):
        session.step()
    snapshot = session.snapshot()

    window = BaselineWindow(0.0, 30.0)
    assert snapshot.baseline.window == window
    assert_taps_equal(snapshot, {"raw": recording.intensities, **oracle(recording, window)})
    assert "Baseline rule: first 30 s" in texts(session)


def test_a_rule_change_to_the_same_window_keeps_the_pipeline(recording: Recording) -> None:
    session = run(recording, TWO_SECONDS, settings_with(ProtocolBaseline()))
    pipeline = session.pipeline

    session.step([SetBaselineRule(FirstSeconds(20.0))])

    assert session.pipeline is pipeline
    assert texts(session)[-1] == "Baseline rule: first 20 s"


# ---------------------------------------------------------------------------
# quality
# ---------------------------------------------------------------------------


def test_quality_unavailable_gives_its_reason_once(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True], rng=rng, wavelengths_nm=(760,))

    session = run(recording, [40] * 6)
    snapshot = session.snapshot()

    assert "two or more wavelengths" in snapshot.quality.unavailable
    assert snapshot.quality.baseline is None
    assert snapshot.quality.now is None
    assert sum(text.startswith("Quality unavailable") for text in texts(session)) == 1
    assert snapshot.stream.state is RunState.FINISHED


def test_flags_appear_at_the_baseline_end(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, TWO_SECONDS))
    for _ in range(10):
        session.step()
    assert session.snapshot().quality.baseline is None
    assert not session.snapshot().baseline.complete

    session.step()
    snapshot = session.snapshot()

    assert snapshot.baseline.complete
    assert snapshot.quality.baseline.counts() == {Flag.GOOD: 0, Flag.CHECK: 0, Flag.BAD: 4}
    assert texts(session)[-1] == "Quality flags from the baseline: 0 good, 0 check, 4 bad"


def test_now_quality_refreshes_once_per_second_of_data(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, [1] * 480))
    found = []

    for _ in range(12):
        session.step()
        found.append(session.snapshot().quality.now.n_samples)

    assert found == [1, 1, 1, 1, 5, 5, 5, 5, 9, 9, 9, 9]


# ---------------------------------------------------------------------------
# transport and stream status
# ---------------------------------------------------------------------------


def test_transport_commands_reach_the_file_source(recording: Recording) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    session = Session(SyncFeed(source), transport=source)

    session.step()
    assert session.snapshot().stream.state is RunState.WAITING

    clock.advance(10.0)
    session.step()
    running = session.snapshot().stream
    assert running.state is RunState.RUNNING
    assert running.n_samples == 40
    assert running.progress.position_seconds == 10.0

    session.step([Pause()])
    clock.advance(10.0)
    session.step()
    assert session.snapshot().stream.state is RunState.PAUSED
    assert session.snapshot().stream.n_samples == 40

    session.step([Resume(), SetSpeed(MAX_SPEED)])
    finished = session.snapshot().stream
    assert finished.state is RunState.FINISHED
    assert finished.n_samples == 480


def test_transport_commands_without_a_transport_give_a_warning(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, [480]))

    session.step([Pause(), Resume(), SetSpeed(2.0), Seek(10.0)])

    assert (
        texts(session, Level.WARNING) == ["Only a file replay can pause, seek or change speed"] * 4
    )


class BurstFeed(helpers.ScriptedFeed):
    """A feed whose first drain hands out every chunk, as a reader that caught up fast would."""

    def drain(self) -> list[Chunk]:
        chunks = []
        while found := super().drain():
            chunks.extend(found)
        return chunks


def test_a_step_processes_at_most_max_step_seconds(recording: Recording) -> None:
    chunks = helpers.recording_chunks(recording, TWO_SECONDS)
    session = Session(BurstFeed(FileSource(recording).info, chunks), settings_with(RULES[0]))
    per_step = int(MAX_STEP_SECONDS * recording.sfreq)

    session.step()
    first = session.snapshot().stream

    assert first.n_samples == per_step
    assert session.behind
    assert first.queue_length == len(chunks) - per_step // 8
    assert first.state is RunState.RUNNING
    assert first.backlog_seconds == 119.75 - (per_step - 1) / 4
    steps = 1
    while session.behind:
        session.step()
        steps += 1
    assert steps == 480 // per_step
    assert session.snapshot().stream.state is RunState.FINISHED
    expected = run(recording, [480], settings_with(RULES[0])).snapshot()
    assert_same_result(session.snapshot(), expected)


def test_a_seek_gives_the_played_through_result(rng: np.random.Generator, tmp_path: Path) -> None:
    recording = helpers.classify_recording(rng)
    save_bundle(helpers.synthetic_bundle(recording), tmp_path / "bundle")
    settings = settings_with(FirstSeconds(20.0))
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    session = Session(SyncFeed(source, clock=clock), settings, transport=source, clock=clock)
    session.step([LoadBundle(tmp_path / "bundle")])
    clock.advance(5.0)
    session.step()

    session.step([Seek(60.0)])
    assert session.snapshot().stream.state is RunState.SEEKING
    while source.progress.seek_to_seconds is not None or session.behind:
        session.step()

    played = helpers.session_at(recording, 59.75, settings, [LoadBundle(tmp_path / "bundle")])
    found = session.snapshot()
    assert found.stream.newest_time == 59.75
    assert found.stream.state is RunState.RUNNING
    assert_same_result(found, played)
    np.testing.assert_array_equal(found.model.predictions.ends, played.model.predictions.ends)
    np.testing.assert_array_equal(
        found.model.predictions.probabilities, played.model.predictions.probabilities
    )
    assert "Seek to 60.0 s: every sample up to it is processed" in texts(session, Level.INFO)


def test_a_seek_back_is_refused(recording: Recording) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    session = Session(SyncFeed(source, clock=clock), transport=source, clock=clock)
    session.step()
    clock.advance(20.0)
    session.step()

    session.step([Seek(10.0)])

    assert texts(session, Level.WARNING)[-1] == (
        "Seek to 10.0 s: the replay is past it; a new session replays up to an earlier time"
    )
    assert session.snapshot().stream.state is RunState.RUNNING


def test_stream_status_comes_from_the_feed_and_the_intake(recording: Recording) -> None:
    feed = helpers.recording_feed(recording, [160, 160, 160])
    session = Session(feed)

    session.step()
    stream = session.snapshot().stream

    assert stream.state is RunState.RUNNING
    assert stream.queue_length == 2
    assert stream.backlog_seconds == 119.75 - 39.75
    assert stream.n_samples == 160
    assert stream.newest_time == 39.75
    assert stream.gaps == 0
    assert stream.received_rate_hz == pytest.approx(4.0)
    assert stream.progress is None

    feed.error = "RuntimeError: device lost"
    session.step()
    session.step()

    assert session.snapshot().stream.state is RunState.FAILED
    assert session.snapshot().stream.error == "RuntimeError: device lost"
    assert texts(session, Level.ERROR) == ["Source stopped: RuntimeError: device lost"]


def test_a_source_that_finishes_says_so_once(recording: Recording) -> None:
    session = run(recording, [480])
    session.step()

    assert texts(session).count("Source finished after 480 samples") == 1


# ---------------------------------------------------------------------------
# snapshots, messages, close
# ---------------------------------------------------------------------------


def test_snapshots_are_stable_read_only_views(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, TWO_SECONDS))
    for _ in range(15):
        session.step()
    early = session.snapshot()
    copies = {tap: view.values.copy() for tap, view in early.taps.items()}

    for _ in range(30):
        session.step()
    session.step(
        [
            SetViewPreset(Preset("No filters", REFERENCE.stages[:2])),
            SetBaselineRule(FirstSeconds(25.0)),
        ]
    )

    for tap, view in early.taps.items():
        np.testing.assert_array_equal(view.values, copies[tap], err_msg=tap)
        assert not view.values.flags.writeable
        assert not view.times.flags.writeable
    with pytest.raises(TypeError):
        early.taps["raw"] = early.taps["od"]


def test_messages_carry_the_newest_sample_time(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, [480]))

    session.step([Pause()] * 150)
    messages = session.snapshot().messages

    assert len(messages) == MAX_MESSAGES
    assert messages[0].time_seconds is None  # the pauses come before the first chunk
    assert messages[-1].time_seconds == 119.75


def test_close_closes_the_feed(recording: Recording) -> None:
    feed = helpers.recording_feed(recording, [480])

    Session(feed).close()

    assert feed.closed


# ---------------------------------------------------------------------------
# the model: commands and lag (the slot's behaviour is in test_model_slot.py)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def model_recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(5))


@pytest.fixture(scope="module")
def bundle_paths(
    model_recording: Recording, tmp_path_factory: pytest.TempPathFactory
) -> dict[str, Path]:
    paths = {}
    for name in ("first", "second"):
        paths[name] = tmp_path_factory.mktemp("bundles") / name
        save_bundle(helpers.synthetic_bundle(model_recording, name=name), paths[name])
    return paths


def test_without_a_bundle_there_is_no_model(recording: Recording) -> None:
    assert run(recording, [480]).snapshot().model is None


def test_a_bundle_that_cannot_be_loaded_gives_an_error(
    model_recording: Recording, bundle_paths: dict[str, Path], tmp_path: Path
) -> None:
    session = Session(helpers.recording_feed(model_recording, [480]), settings_with(RULES[0]))
    missing = tmp_path / "missing"

    session.step([LoadBundle(missing)])

    assert session.snapshot().model is None
    [error] = texts(session, Level.ERROR)
    assert error.startswith(f"Could not load bundle {missing}: ")

    session.step([LoadBundle(bundle_paths["first"]), LoadBundle(missing)])

    assert session.snapshot().model.path == str(bundle_paths["first"])


def test_a_second_bundle_replaces_the_first_with_a_new_log(
    model_recording: Recording, bundle_paths: dict[str, Path]
) -> None:
    session = Session(helpers.recording_feed(model_recording, [480]), settings_with(RULES[0]))
    session.step([LoadBundle(bundle_paths["first"])])
    first = session.snapshot().model

    session.step([LoadBundle(bundle_paths["second"])])
    second = session.snapshot().model

    assert first.bundle.name == "first"
    assert second.bundle.name == "second"
    assert second.path == str(bundle_paths["second"])
    np.testing.assert_array_equal(second.predictions.ends, first.predictions.ends)
    assert not np.shares_memory(second.predictions.probabilities, first.predictions.probabilities)
    assert "Bundle second loaded: rest vs task, lda" in texts(session, Level.INFO)
    assert texts(session).count("First prediction at 30.5 s") == 2


def test_stopping_without_a_model_gives_a_warning(recording: Recording) -> None:
    session = Session(helpers.recording_feed(recording, [480]))

    session.step([StopModel()])

    assert texts(session, Level.WARNING) == ["No model to stop"]


def test_lag_is_measured_on_the_session_clock(
    model_recording: Recording, bundle_paths: dict[str, Path]
) -> None:
    chunks = [
        dataclasses.replace(chunk, arrival_time=1000.0 + 2 * index + 0.1)
        for index, chunk in enumerate(helpers.recording_chunks(model_recording, TWO_SECONDS))
    ]
    clock = helpers.FakeClock(1000.0)
    feed = helpers.ScriptedFeed(FileSource(model_recording).info, chunks)
    session = Session(feed, settings_with(RULES[0]), clock=clock)
    session.step([LoadBundle(bundle_paths["first"])])

    for index in range(1, len(chunks)):
        clock.now = 1000.0 + 2 * index + 0.35
        session.step()
        model = session.snapshot().model
        if index < 15:  # the first window ends at 30.5 s, in chunk 15
            assert model.now is None
            continue
        assert model.now.lag_seconds == clock.now - chunks[index].arrival_time
        assert model.predictions.issued_times[-1] == clock.now


# ---------------------------------------------------------------------------
# S01R1
# ---------------------------------------------------------------------------


@pytest.mark.data
def test_s01r1_at_max_speed(s01_nirs: Callable[[int], Path]) -> None:
    recording = read_nirs(s01_nirs(1))
    protocol = load_protocol(helpers.REPO_ROOT / "protocols" / "finger_tapping_2025.json")
    feed = SyncFeed(FileSource(recording, speed=MAX_SPEED))
    session = Session(feed, SessionSettings(protocol, ProtocolBaseline()))

    session.step()
    snapshot = session.snapshot()

    assert snapshot.stream.state is RunState.FINISHED
    assert snapshot.stream.n_samples == 1367
    assert snapshot.stream.gaps == 0
    assert snapshot.stream.received_rate_hz == pytest.approx(3.90625, rel=1e-9)
    assert snapshot.baseline.window.start == 0.0
    assert snapshot.baseline.window.end == pytest.approx(19.968)
    assert snapshot.baseline.complete
    flags = snapshot.quality.baseline
    assert flags.counts() == {Flag.GOOD: 47, Flag.CHECK: 1, Flag.BAD: 0}
    assert flags.pairs_with(Flag.CHECK) == ("S3_D3",)
    assert "Quality flags from the baseline: 47 good, 1 check, 0 bad" in texts(session)
    assert len(snapshot.triggers) == 33
    expected = oracle(recording, snapshot.baseline.window)
    np.testing.assert_array_equal(snapshot.taps["filtered"].values, expected["filtered"])
