"""Shared test helpers: synthetic recordings, a synthetic bundle, the chunk-invariance check, a
fake clock, scripted feeds, sessions stepped to a time, the reference run, test-only stage kinds,
and the package layout and its imports.

Import with ``from tests.fnirs_analyses import helpers``.
"""

from __future__ import annotations

import ast
import math
import time
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import lfilter

from fnirs_analyses.classify.bundle import Bundle, load_bundle
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.training import TrainingSettings, train_bundle
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineRule, BaselineWindow, FirstSeconds
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry, load_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.ntc import read_ntc
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from fnirs_analyses.processing.base import (
    DOMAINS,
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.presets import REFERENCE, Preset, StageSettings
from fnirs_analyses.processing.registry import STAGES, StageKind
from fnirs_analyses.session.commands import Command, LoadBundle
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from fnirs_analyses.sources.base import Chunk, FeedStatus, SourceInfo
from fnirs_analyses.sources.file import FileSource

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = REPO_ROOT / "src" / "fnirs_analyses"
# The published dataset; tests that need it are marked data.
DATASET_DIR = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025"

# Top-level scripts of the package; they may import anything and name dataset conditions.
LAUNCHERS = frozenset(
    {
        "analyses_app",
        "replay_headless",
        "train_bundle",
        "batch_run",
        "compare_presets",
        "export_montage",
    }
)

# The reference run (spec "Reference numbers"): train on the first, test on the second; never S25.
REFERENCE_FILES = tuple(DATASET_DIR / "S01" / f"S01R{run}_TRIM.nirs" for run in (1, 2))
REFERENCE_SPLIT_SECONDS = 215.0

# Prahl's molar extinction coefficients (cm⁻¹/M, decadic) as (HbO, HbR). Kept apart from the
# package's own table, so the forward model below is an independent oracle for Beer–Lambert.
PRAHL = {760: (1486.5865, 3843.707), 850: (2526.391, 1798.643)}

# A 20 s baseline block (value 1), then four 10 s task blocks (3), each followed by 15 s rest (2).
DEFAULT_BLOCKS = ((1, 20.0), *((3, 10.0), (2, 15.0)) * 4)
RESPONSE_TIME_CONSTANT_SECONDS = 3.0
# Names and roles of DEFAULT_BLOCKS' trigger values.
SYNTHETIC_PROTOCOL = Protocol(
    "synthetic",
    (
        TriggerEntry(1, "baseline", Role.BASELINE),
        TriggerEntry(2, "rest", Role.REST),
        TriggerEntry(3, "task", Role.TASK),
    ),
)


# ---------------------------------------------------------------------------
# package layout
# ---------------------------------------------------------------------------


def package_modules() -> Iterator[tuple[str, Path]]:
    """Yield ``(dotted name, path)`` for every module of the package."""
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        parts = path.relative_to(PACKAGE_DIR.parent).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        yield ".".join(parts), path


def top_level_name(module: str) -> str:
    """Return the package's top-level module or subpackage a dotted name belongs to.

    ``fnirs_analyses.core.history`` gives ``core``; the package itself gives ``""``.
    """
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else ""


def imported_names(tree: ast.Module, module: str, is_package: bool) -> Iterator[tuple[int, str]]:
    """Yield ``(line, dotted name)`` per import; ``from a import b`` gives ``a`` and ``a.b``."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = module.split(".") if is_package else module.split(".")[:-1]
                parts = parts[: len(parts) - node.level + 1]
                base = ".".join([*parts, node.module] if node.module else parts)
            else:
                base = node.module or ""
            yield node.lineno, base
            for alias in node.names:
                yield node.lineno, f"{base}.{alias.name}"


# ---------------------------------------------------------------------------
# synthetic recordings
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SyntheticRecording:
    """A recording built from known haemoglobin changes through the forward MBLL.

    - ``times``: ``(n,)`` seconds from 0, at ``sfreq`` Hz.
    - ``intensities``: ``(n, 2 · n_pairs)``, all pairs at the first wavelength, then all at the
      second (the Homer order). ``channel_names`` follow the ``S#_D# <wavelength>`` convention.
    - ``hbo_um``, ``hbr_um``: ``(n, n_pairs)``, the truth in µM. They are zero until the first task
      block, so an OD baseline over the first block recovers them exactly when there is no noise.
    - ``trigger_times``, ``trigger_values``: one trigger at the start of each block.
    """

    times: np.ndarray
    intensities: np.ndarray
    channel_names: tuple[str, ...]
    sfreq: float
    wavelengths_nm: tuple[int, ...]
    pair_names: tuple[str, ...]
    distances_mm: np.ndarray
    dpf: float
    hbo_um: np.ndarray
    hbr_um: np.ndarray
    trigger_times: np.ndarray
    trigger_values: np.ndarray


def synthetic_recording(
    *,
    n_pairs: int = 4,
    sfreq: float = 4.0,
    blocks: Sequence[tuple[int, float]] = DEFAULT_BLOCKS,
    task_values: Collection[int] = (3,),
    amplitude_um: float = 1.0,
    distance_mm: float = 30.0,
    dpf: float = 6.0,
    noise: float = 0.0,
    rng: np.random.Generator | None = None,
    pulse_amplitude: float = 0.0,
    heart_hz: float = 1.1,
    uncoupled_pairs: Collection[int] = (),
) -> SyntheticRecording:
    """Return a recording whose intensities follow the forward MBLL from known ΔHbO and ΔHbR.

    ``blocks`` are ``(trigger value, duration in s)``, back to back from 0 s. During blocks whose
    value is in ``task_values``, HbO rises towards ``amplitude_um`` (first order, 3 s time
    constant) and decays afterwards; HbR mirrors it at a third of the size. Pair *i*'s response is
    scaled by a gain going from 1 for the first pair to 0.25 for the last.

    The forward model is ``ΔOD = ln 10 · (ε_HbO · ΔHbO + ε_HbR · ΔHbR) · d · DPF`` with Prahl's
    coefficients, concentrations in M and ``d`` in cm; ``I = I0 · exp(−ΔOD)``. ``noise`` is the SD
    of multiplicative Gaussian intensity noise, drawn from ``rng``.

    ``pulse_amplitude`` multiplies the intensities by ``1 + pulse_amplitude · s``: ``s`` is one
    ``sin(2π · heart_hz · t)`` shared by every channel, so the pairs pass the quality flags, except
    for the pairs in ``uncoupled_pairs`` (1-based), whose ``s`` is independent standard-normal
    noise per channel, drawn from ``rng``, so they are flagged bad.
    """
    if (noise or uncoupled_pairs) and rng is None:
        raise ValueError("noise needs a random generator; pass rng (the rng fixture)")
    values = np.array([value for value, _ in blocks])
    durations = np.array([duration for _, duration in blocks])
    starts = np.concatenate([[0.0], np.cumsum(durations)[:-1]])
    times = np.arange(round(durations.sum() * sfreq)) / sfreq
    in_task = np.isin(values[np.searchsorted(starts, times, side="right") - 1], list(task_values))

    alpha = 1 - math.exp(-1 / (RESPONSE_TIME_CONSTANT_SECONDS * sfreq))
    response = lfilter([alpha], [1, alpha - 1], in_task.astype(float))
    hbo_um = amplitude_um * response[:, None] * np.linspace(1.0, 0.25, n_pairs)
    hbr_um = -hbo_um / 3

    pair_names = tuple(f"S{i}_D{i}" for i in range(1, n_pairs + 1))
    distances_mm = np.full(n_pairs, distance_mm)
    path_cm = distances_mm / 10 * dpf
    wavelengths_nm = tuple(PRAHL)
    optical_density = np.hstack(
        [
            math.log(10) * (hbo * hbo_um + hbr * hbr_um) * 1e-6 * path_cm
            for hbo, hbr in PRAHL.values()
        ]
    )
    baseline_intensity = np.linspace(0.5, 1.5, optical_density.shape[1])
    intensities = baseline_intensity * np.exp(-optical_density)
    if noise:
        intensities = intensities * (1 + noise * rng.standard_normal(intensities.shape))
    if pulse_amplitude:
        pulse = np.repeat(np.sin(2 * np.pi * heart_hz * times)[:, None], 2 * n_pairs, axis=1)
        for pair in uncoupled_pairs:
            columns = [pair - 1, n_pairs + pair - 1]
            pulse[:, columns] = rng.standard_normal((len(times), 2))
        intensities = intensities * (1 + pulse_amplitude * pulse)

    return SyntheticRecording(
        times=times,
        intensities=intensities,
        channel_names=tuple(f"{pair} {nm}" for nm in wavelengths_nm for pair in pair_names),
        sfreq=sfreq,
        wavelengths_nm=wavelengths_nm,
        pair_names=pair_names,
        distances_mm=distances_mm,
        dpf=dpf,
        hbo_um=hbo_um,
        hbr_um=hbr_um,
        trigger_times=starts,
        trigger_values=values,
    )


def as_recording(synthetic: SyntheticRecording, name: str = "synthetic") -> Recording:
    """Return a synthetic recording as a ``Recording``, with its triggers and a montage.

    Source *i* sits at ``(100·i, 0, 0)`` mm and detector *i* at ``(100·i + d, 0, 0)``, with ``d``
    the pair's distance, so the montage's distances equal ``synthetic.distances_mm``.
    """
    numbers = range(1, len(synthetic.pair_names) + 1)
    montage = Montage(
        name=f"{name} montage",
        sources=tuple((100.0 * i, 0.0, 0.0) for i in numbers),
        detectors=tuple(
            (100.0 * i + float(d), 0.0, 0.0)
            for i, d in zip(numbers, synthetic.distances_mm, strict=True)
        ),
        pairs=synthetic.pair_names,
    )
    triggers = tuple(
        Trigger(float(time), int(value))
        for time, value in zip(synthetic.trigger_times, synthetic.trigger_values, strict=True)
    )
    return Recording(
        name=name,
        times=synthetic.times,
        intensities=synthetic.intensities,
        channels=describe_channels(synthetic.channel_names),
        sfreq=synthetic.sfreq,
        triggers=triggers,
        montage=montage,
    )


def write_snirf(recording: Recording, path: Path) -> Path:
    """Write ``recording`` (times, intensities, triggers and montage) to a SNIRF file at ``path``
    and return the path."""
    writer = SnirfWriter(
        path,
        recording.channels,
        recording.sfreq,
        name=recording.name,
        montage=recording.montage,
        created=datetime(2026, 1, 1, tzinfo=UTC),
    )
    writer.append(recording.times, recording.intensities)
    writer.add_triggers(
        np.array([trigger.time for trigger in recording.triggers]),
        np.array([trigger.value for trigger in recording.triggers]),
    )
    writer.close()
    return path


def pulse_recording(
    coupled: Sequence[bool],
    *,
    rng: np.random.Generator,
    sfreq: float = 4.0,
    seconds: float = 60.0,
    heart_hz: float = 1.1,
    wavelengths_nm: Sequence[int] = (760, 850),
) -> Recording:
    """Return a recording for quality tests, with one pair per entry of ``coupled``.

    Intensities are ``base · (1 + 0.01 · s)``, with ``base`` from 0.5 to 1.5 over the channels. A
    coupled pair's ``s`` is the same ``sin(2π · heart_hz · t)`` at every wavelength plus
    independent noise with SD 0.05 per channel; an uncoupled pair's is independent standard-normal
    noise per channel. Channels are in Homer order, named ``S{i}_D{i} {nm}``; no triggers, no
    montage.
    """
    times = np.arange(round(seconds * sfreq)) / sfreq
    pulse = np.sin(2 * np.pi * heart_hz * times)
    n_pairs = len(coupled)
    signals = []
    for _ in wavelengths_nm:
        noise = rng.standard_normal((len(times), n_pairs))
        signals.append(np.where(coupled, pulse[:, None] + 0.05 * noise, noise))
    signal = np.hstack(signals)
    base = np.linspace(0.5, 1.5, signal.shape[1])
    pair_names = [f"S{i}_D{i}" for i in range(1, n_pairs + 1)]
    return Recording(
        name="pulse",
        times=times,
        intensities=base * (1 + 0.01 * signal),
        channels=describe_channels(
            [f"{pair} {nm}" for nm in wavelengths_nm for pair in pair_names]
        ),
        sfreq=sfreq,
    )


# ---------------------------------------------------------------------------
# classification
# ---------------------------------------------------------------------------

REST_VS_TASK = Task.from_scheme("rest vs task", {"rest": ["rest"], "task": ["task"]})


def classify_recording(
    rng: np.random.Generator, *, uncoupled_pairs: Collection[int] = ()
) -> Recording:
    """Return the standard input of model tests: the default blocks with a little noise and a
    pulse, so the quality flags are good except for ``uncoupled_pairs`` (1-based), which are bad."""
    synthetic = synthetic_recording(
        noise=0.002, pulse_amplitude=0.01, rng=rng, uncoupled_pairs=uncoupled_pairs
    )
    return as_recording(synthetic)


def synthetic_bundle(
    recording: Recording,
    *,
    kind: str = "lda",
    rule: BaselineRule = FirstSeconds(20.0),
    window: WindowSpec = WindowSpec(),
    seed: int = 0,
    preset: Preset = REFERENCE,
) -> Bundle:
    """Return a rest vs task bundle trained on ``recording`` with ``SYNTHETIC_PROTOCOL``.

    The model reads the mean and slope of every HbO and HbR channel of ``preset``'s filtered tap.
    """
    settings = TrainingSettings(
        name=f"{recording.name} {kind}",
        task=REST_VS_TASK,
        model_kind=kind,
        preset=preset,
        baseline_rule=rule,
        window=window,
        seed=seed,
    )
    return train_bundle(
        [recording], SYNTHETIC_PROTOCOL, settings, created="2026-01-01T00:00:00+00:00"
    )


# ---------------------------------------------------------------------------
# fake clock and waiting for threads
# ---------------------------------------------------------------------------


class FakeClock:
    """A clock to inject instead of ``time.monotonic``: it moves only on ``advance()``."""

    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        """Move the clock forward by ``seconds``."""
        self.now += seconds


def wait_for(condition: Callable[[], bool], timeout_seconds: float = 5.0) -> None:
    """Return once ``condition()`` is true; raise AssertionError after ``timeout_seconds``."""
    deadline = time.monotonic() + timeout_seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out after {timeout_seconds} s waiting for a thread")
        time.sleep(0.001)


# ---------------------------------------------------------------------------
# scripted feeds
# ---------------------------------------------------------------------------


def recording_chunks(recording: Recording, sizes: Sequence[int]) -> list[Chunk]:
    """Return the recording as chunks of ``sizes`` samples (summing to its length), on its clock.

    A trigger goes with the chunk holding the first sample at or after its time; a trigger after
    the last sample goes with the last chunk. Chunks may be empty.
    """
    if sum(sizes) != len(recording.times) or not sizes:
        raise ValueError(f"sizes sum to {sum(sizes)}; give at least one, summing to the length")
    edges = np.cumsum([0, *sizes])
    marker_times = np.array([trigger.time for trigger in recording.triggers], dtype=float)
    marker_values = np.array([trigger.value for trigger in recording.triggers], dtype=np.int64)
    sample_index = np.searchsorted(recording.times, marker_times, side="left")
    chunk_index = np.searchsorted(edges, sample_index, side="right") - 1
    chunk_index = np.minimum(chunk_index, len(sizes) - 1)
    return [
        Chunk(
            times=recording.times[start:end],
            values=recording.intensities[start:end],
            marker_times=marker_times[chunk_index == k],
            marker_values=marker_values[chunk_index == k],
        )
        for k, (start, end) in enumerate(zip(edges[:-1], edges[1:], strict=True))
    ]


class ScriptedFeed:
    """A ChunkFeed for session tests, as if a reader had already received every chunk.

    ``drain()`` hands out the next chunk (``[]`` when none are left). ``status()`` reports the
    chunks left as the queue, the newest sample time over all chunks, ``error`` (set it to fail
    the feed) and exhaustion once every chunk is drained. ``closed`` turns True on ``close()``.
    """

    def __init__(self, info: SourceInfo, chunks: Sequence[Chunk]) -> None:
        self.info = info
        self.error: str | None = None
        self.closed = False
        self._chunks = list(chunks)
        self._next = 0
        times = [float(chunk.times[-1]) for chunk in self._chunks if len(chunk.times)]
        self._newest_time = max(times) if times else None

    def drain(self) -> list[Chunk]:
        if self._next == len(self._chunks):
            return []
        self._next += 1
        return [self._chunks[self._next - 1]]

    def status(self) -> FeedStatus:
        left = len(self._chunks) - self._next
        return FeedStatus(
            queue_length=left,
            newest_time=self._newest_time,
            error=self.error,
            exhausted=left == 0 and self.error is None,
        )

    def close(self) -> None:
        self.closed = True


def recording_feed(recording: Recording, sizes: Sequence[int]) -> ScriptedFeed:
    """Return a ScriptedFeed of the recording in chunks of ``sizes``, with ``FileSource``'s info."""
    return ScriptedFeed(FileSource(recording).info, recording_chunks(recording, sizes))


def session_at(
    recording: Recording,
    until_seconds: float,
    settings: SessionSettings = DEFAULT_SETTINGS,
    commands: Sequence[Command] = (),
) -> Snapshot:
    """Return the snapshot of a session that has processed the samples up to ``until_seconds``
    (session time) of ``recording``, after applying ``commands`` in its first step."""
    session = session_until(recording, until_seconds, settings, commands)
    return session.snapshot()


def session_until(
    recording: Recording,
    until_seconds: float,
    settings: SessionSettings = DEFAULT_SETTINGS,
    commands: Sequence[Command] = (),
) -> Session:
    """Return a session stepped once over the samples up to ``until_seconds`` (session time) of
    ``recording``, with ``commands`` applied first; the rest of the recording is still queued, so
    one more ``step()`` processes it."""
    times = recording.times - recording.times[0]
    first = int(np.searchsorted(times, until_seconds, side="right"))
    sizes = [first, len(times) - first] if first < len(times) else [len(times)]
    session = Session(recording_feed(recording, sizes), settings)
    session.step(commands)
    return session


# ---------------------------------------------------------------------------
# the reference run
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ReferenceRun:
    """The reference run: the bundle, the protocol, the test run, and its session's snapshots at
    ``REFERENCE_SPLIT_SECONDS`` and at the end."""

    bundle: Bundle
    protocol: Protocol
    test_run: Recording
    at_split: Snapshot
    at_end: Snapshot


def reference_run(folder: Path) -> ReferenceRun:
    """Return the reference run: LDA rest vs tapping trained on ``REFERENCE_FILES[0]`` by
    train_bundle.py into ``folder``, replayed on ``REFERENCE_FILES[1]`` through a Session in two
    chunks split just after ``REFERENCE_SPLIT_SECONDS``. Needs the dataset."""
    import pytest

    from fnirs_analyses import train_bundle as train_launcher
    from fnirs_analyses.formats import read_recording

    train_file, test_file = REFERENCE_FILES
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(train_launcher, "FILES", [train_file])
        patch.setattr(train_launcher, "OUTPUT", folder)
        if train_launcher.main() != 0:
            raise RuntimeError(f"train_bundle.py failed to save {folder}")
    protocol = load_protocol(train_launcher.PROTOCOL)
    test_run = read_recording(test_file)
    times = test_run.times - test_run.times[0]
    first_chunk = int(np.searchsorted(times, REFERENCE_SPLIT_SECONDS, side="left")) + 1
    feed = recording_feed(test_run, [first_chunk, len(times) - first_chunk])
    session = Session(feed, SessionSettings(protocol, train_launcher.BASELINE))
    session.step([LoadBundle(folder)])
    at_split = session.snapshot()
    session.step()
    return ReferenceRun(load_bundle(folder), protocol, test_run, at_split, session.snapshot())


# ---------------------------------------------------------------------------
# test-only stage kinds
# ---------------------------------------------------------------------------

PLACEHOLDER_KIND = "test_placeholder"
DOUBLING_KIND = "test_doubling"
UNAVAILABLE_KIND = "test_unavailable"


@dataclass(frozen=True, slots=True)
class NoParams:
    """Parameters of the test-only kinds: none."""


class Doubling:
    """A stage that doubles its input and keeps its channels and unit."""

    def __init__(self, inputs: TapInfo) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return twice the input."""
        return 2 * values


def _doubling(params: NoParams, inputs: TapInfo, context: PipelineContext) -> Doubling:
    return Doubling(inputs)


def _unavailable(params: NoParams, inputs: TapInfo, context: PipelineContext) -> Doubling:
    raise StageUnavailable("The test stage can't handle this data")


TEST_KINDS = {
    PLACEHOLDER_KIND: StageKind(
        "Test placeholder",
        DOMAINS,
        None,
        {"placeholder": Method("Placeholder", NoParams, None, Status.PLACEHOLDER, "tests")},
    ),
    DOUBLING_KIND: StageKind(
        "Test doubling",
        DOMAINS,
        None,
        {"standard": Method("Doubling", NoParams, _doubling, Status.STANDARD, "tests")},
    ),
    UNAVAILABLE_KIND: StageKind(
        "Test unavailable",
        DOMAINS,
        None,
        {"standard": Method("Unavailable", NoParams, _unavailable, Status.STANDARD, "tests")},
    ),
}


def register_test_kinds(monkeypatch: pytest.MonkeyPatch) -> None:
    """Add the test-only kinds to ``STAGES`` for one test (``monkeypatch`` undoes it)."""
    for name, kind in TEST_KINDS.items():
        monkeypatch.setitem(STAGES, name, kind)


def placeholder_preset() -> Preset:
    """Return REFERENCE plus a stage of the test placeholder kind; needs ``register_test_kinds``."""
    return Preset(
        "With a placeholder", (*REFERENCE.stages, StageSettings(PLACEHOLDER_KIND, "placeholder"))
    )


# ---------------------------------------------------------------------------
# Turbo-Satori's exports (data/comparison-data; spec "Method rules")
# ---------------------------------------------------------------------------

# What TS was set to when it made the exports: the participant's age, its saved "SamplingRate"
# setting and the baseline, 0–20 s, which ends at sample 203.
TS_EXPORT_AGE_YEARS = 30
TS_EXPORT_RATE_HZ = 10.172772
TS_EXPORT_BASELINE = BaselineWindow(0.0, 20.0)
TS_EXPORT_FIRST_READY = 203
TS_EXPORT_NAME = "sub-Sub1_task-Motor_run-1_nirs"


def ts_export_context(recording: Recording) -> PipelineContext:
    """Return the context TS had for its exports of ``recording``."""
    return PipelineContext(
        recording.channels,
        recording.sfreq,
        recording.montage,
        TS_EXPORT_BASELINE,
        participant_age_years=TS_EXPORT_AGE_YEARS,
        processing_sample_rate_hz=TS_EXPORT_RATE_HZ,
    )


def ts_export_rows(folder: Path, *, filtered: bool) -> np.ndarray:
    """Return an export's HbO, HbR and HbT side by side ``(n, 3 · n_pairs)``, as our Hb taps are."""
    suffix = "filtered_TSI" if filtered else "TSI"
    export = read_ntc(folder / f"{TS_EXPORT_NAME}_{suffix}.ntc")
    return np.hstack([export.hbo, export.hbr, export.hbt])


def ts_preset(*filters: StageSettings) -> Preset:
    """Return TS's optical density and Beer–Lambert followed by ``filters``."""
    return Preset(
        "TS export",
        (
            StageSettings("optical_density", "ts_implementation"),
            StageSettings("beer_lambert", "ts_implementation"),
            *filters,
        ),
    )


def assert_matches_ts_export(ours: np.ndarray, export: np.ndarray, relative: float) -> None:
    """Assert equal rows from TS's first processed sample, within ``relative · max|export|``.

    TS's filtered exports hold display values before that sample, which we don't reproduce.
    """
    start = TS_EXPORT_FIRST_READY
    tolerance = relative * np.max(np.abs(export[start:]))
    np.testing.assert_allclose(ours[start:], export[start:], rtol=0, atol=tolerance)


# ---------------------------------------------------------------------------
# chunk invariance
# ---------------------------------------------------------------------------

Step = Callable[[np.ndarray, np.ndarray], np.ndarray]


def assert_chunk_invariant(
    make: Callable[[], Step],
    times: np.ndarray,
    values: np.ndarray,
    *,
    rtol: float = 0.0,
    seed: int = 0,
) -> np.ndarray:
    """Assert that a causal step gives the same output however its input is chunked.

    ``make`` returns a fresh, stateful step ``(times (k,), values (k, c)) -> rows``, for example
    ``lambda: Stage(...).process``. The concatenated outputs for single samples, chunks of 7,
    random sizes with empty chunks among them, and a prefix followed by the rest must equal the
    output for one chunk. The step must not change its input arrays.

    Equality is exact, with NaN equal to NaN; pass ``rtol`` only with a reason. Return the
    one-chunk output.
    """
    whole = _run(make(), times, values, [len(times)])
    for name, sizes in chunkings(len(times), seed).items():
        chunked = _run(make(), times, values, sizes)
        message = f"output differs when the input comes as {name}"
        if rtol:
            np.testing.assert_allclose(chunked, whole, rtol=rtol, equal_nan=True, err_msg=message)
        else:
            np.testing.assert_array_equal(chunked, whole, err_msg=message)
    return whole


def _run(step: Step, times: np.ndarray, values: np.ndarray, sizes: Sequence[int]) -> np.ndarray:
    times_before, values_before = times.copy(), values.copy()
    edges = np.cumsum([0, *sizes])
    outputs = [
        np.asarray(step(times[start:end], values[start:end]))
        for start, end in zip(edges[:-1], edges[1:], strict=True)
    ]
    np.testing.assert_array_equal(times, times_before, err_msg="the step changed its input times")
    np.testing.assert_array_equal(values, values_before, err_msg="the step changed its input")
    return np.concatenate(outputs, axis=0)


def chunkings(n: int, seed: int) -> dict[str, list[int]]:
    """Return named chunk sizes for ``n`` samples.

    Single samples, chunks of 7, random sizes with empty chunks among them, a prefix and the rest.
    """
    ends = np.minimum(np.cumsum(np.random.default_rng(seed).integers(0, 12, size=n + 1)), n)
    random_sizes = [*np.diff(ends, prepend=0).tolist(), n - int(ends[-1])]
    return {
        "single samples": [1] * n,
        "chunks of 7": [7] * (n // 7) + ([n % 7] if n % 7 else []),
        "random sizes": random_sizes,
        "a prefix and the rest": [n // 3, n - n // 3],
    }
