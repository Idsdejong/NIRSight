"""The instrument check (step 6): does the live path give exactly a replay's predictions?

    PYTHONUTF8=1 uv run python -m tools.experiments.live_path_check \\
        --out docs/development/experiments/data/live-path-check

Record: ``docs/development/experiments/live-path-check.md``. A loopback on this machine, about 12
minutes:

1. **Model.** Rest (the cued rest ``still``) vs tap on eps-finger-tapping-2026 sub-01 runs 1–4,
   the sweep's choice ``047b7c4010`` as the grid builds it (no balanced weights), saved with
   ``save_model`` in the models folder of a new dataset under ``outputs/live-path-check/``.
2. **Live.** ``fnirs_streaming.replay_stream`` plays run 5 at 1× as Aurora would: Aurora's column
   layout, the file's triggers on ``Aurora Triggers``, no loop, starting once the program reads
   both streams. It runs in a subprocess, since tools don't import ``fnirs_streaming``. The
   program's headless live path (``open_session`` with an ``LslSpec``) reads it, predicts and
   captures it into that dataset as run 5, finished as the app's Stop does (``finish_capture``).
   The live predictions are the session's own prediction log (``ModelStatus.predictions``), with
   each one's lag from the arrival of the sample that completes its window. The check also polls
   the runner every millisecond, to time when each prediction is published in a snapshot.
3. **Replays.** Headless max-speed sessions with the same settings and model: on the source file,
   on the capture, and on the source with its markers moved to the samples the stand-in sent them
   with (``source, markers moved``), which shows what moving them changes.

Compares samples and markers by sample index, predictions by the index of the sample that
completes their window. Writes ``settings.json``, ``summary.csv``, ``markers.csv``,
``predictions.csv`` and ``latency.csv``, and prints the summary.
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import Classes, Model, save_model
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.session.dataset import (
    finish_capture,
    model_path,
    new_dataset,
    prepare_recording,
    recording_ref,
)
from fnirs_analyses.session.factory import (
    LslSpec,
    LslStream,
    discover_streams,
    file_session,
    open_session,
)
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelStatus, RunState, Snapshot
from fnirs_analyses.sources.file import MAX_SPEED
from tools.datasets.finger_tapping import LabelScheme
from tools.experiments.batch_scoring import replay_settings
from tools.experiments.offline_regimes import write_csv
from tools.experiments.own_recording_schemes import DATASET, estimator, grid_for, recording
from tools.experiments.results import tree_state
from tools.experiments.sweep import Configuration
from tools.experiments.sweep_dataset import pair_count, refined
from tools.training.training import fit, prepared_windows

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
SUBJECT = "01"
TRAIN_RUNS = (1, 2, 3, 4)
TEST_RUN = 5
MODEL = "logistic"
POINT_ID = "047b7c4010"  # the sweep's choice (reports/experiments/rq4-sweep-finger-tapping.md)
SEED = 0
MODEL_NAME = "live-path-check-r1-4-still-vs-tap-lr"
CLASSES = Classes(
    (("rest", ("still",)), ("tapping", ("thumb", "index", "middle", "ring", "little")))
)
WORK = REPO_ROOT / "outputs" / "live-path-check"  # the capture's dataset and the stand-in's log
STAND_IN = {  # replay_stream's constants for the run
    "LAYOUT": "aurora",
    "SEND_TRIGGERS": True,
    "LOOP": False,
    "START": "consumers",
}
DATA_STREAM = "Aurora"
MARKER_STREAM = "Aurora Triggers"
DISCOVER_SECONDS = 60.0  # the stand-in reads the file before its streams appear
POLL_SECONDS = 0.001  # how often the live run reads the runner's newest snapshot
SETTLE_SECONDS = 1.0  # polled on after the last sample is processed
REPLAY_TIMEOUT_SECONDS = 600.0
SESSIONS = ("live", "capture", "source", "source, markers moved")


@dataclass(frozen=True, slots=True)
class LiveRun:
    """The live session's last snapshot and its measurements.

    ``published``: ``(n,)`` when each prediction was first seen in a snapshot, on the session
    clock (``time.monotonic``). ``max_queue`` and ``max_backlog_seconds``: the most chunks waiting
    and the most received but unprocessed data seen. ``warnings``: messages the LSL source logged
    (dropped sample times or markers)."""

    snapshot: Snapshot
    published: np.ndarray
    max_queue: int
    max_backlog_seconds: float
    warnings: tuple[str, ...]


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


# --- Model ------------------------------------------------------------------------------------


def chosen_configuration() -> Configuration:
    """Return the sweep's choice on rest (``still``) vs tap, found by id in the refine grid."""
    scheme = LabelScheme("L1", CLASSES)
    grid = grid_for(scheme, pair_count(recording(TRAIN_RUNS[0], subject=SUBJECT)))
    found = [item for item in refined(grid) if item.model == MODEL and item.id == POINT_ID]
    if len(found) != 1:
        raise ValueError(f"The grid has {len(found)} {MODEL} points {POINT_ID}; expected 1")
    return found[0]


def train(configuration: Configuration) -> Model:
    """Return the model of ``configuration`` fitted on the training runs."""
    setup = configuration.setup
    windows = [
        prepared_windows(
            prepare_recording(
                recording(run, subject=SUBJECT), setup.baseline_rule, setup.thresholds
            ),
            setup,
        ).used()
        for run in TRAIN_RUNS
    ]
    algorithm = f"{configuration.model} {configuration.id}"
    return fit(windows, setup, MODEL_NAME, algorithm, estimator(configuration), SEED)


def capture_dataset(folder: Path) -> Path:
    """Create the dataset the live session captures into, with the source's participants and
    sub-01's positions, so the capture gets the same age and montage; return it."""
    dataset = new_dataset(folder, "live-path-check", "motor")
    for name in ("participants.tsv", "participants.json"):
        shutil.copy2(DATASET / name, dataset / name)
    nirs = dataset / "sub-01" / "nirs"
    nirs.mkdir(parents=True, exist_ok=True)
    for name in ("sub-01_optodes.tsv", "sub-01_coordsystem.json"):
        shutil.copy2(DATASET / "sub-01" / "nirs" / name, nirs / name)
    return dataset


# --- Live -------------------------------------------------------------------------------------


def start_stand_in(source: Path, log: Path) -> subprocess.Popen[bytes]:
    """Start ``replay_stream`` on ``source`` with ``STAND_IN``, its output in ``log``."""
    assignments = "; ".join(f"stream.{name} = {value!r}" for name, value in STAND_IN.items())
    code = (
        "import fnirs_streaming.replay_stream as stream; "
        f"{assignments}; stream.OUTPUT_DIR = {str(log.parent)!r}; raise SystemExit(stream.main())"
    )
    with log.open("wb") as file:
        return subprocess.Popen(
            [sys.executable, "-c", code, str(source)],
            cwd=REPO_ROOT,
            stdout=file,
            stderr=subprocess.STDOUT,
        )


def find_streams(stand_in: subprocess.Popen[bytes]) -> tuple[LslStream, LslStream]:
    """Return the stand-in's data and marker streams once both are found on one host."""
    deadline = time.monotonic() + DISCOVER_SECONDS
    while time.monotonic() < deadline:
        if stand_in.poll() is not None:
            raise RuntimeError(f"The stand-in exited with {stand_in.returncode}; see its log")
        streams = discover_streams(1.0)
        data = [s for s in streams if s.name == DATA_STREAM and "aurora-sim" in s.source_id]
        markers = [s for s in streams if s.name == MARKER_STREAM and "aurora-sim" in s.source_id]
        if len(data) == 1 and len(markers) == 1 and data[0].hostname == markers[0].hostname:
            return data[0], markers[0]
    raise TimeoutError(
        f"No {DATA_STREAM!r} and {MARKER_STREAM!r} streams after {DISCOVER_SECONDS} s"
    )


def run_live(
    runner: SessionRunner, stand_in: subprocess.Popen[bytes], n_samples: int, timeout: float
) -> LiveRun:
    """Run the started live ``runner`` until the stand-in has exited and all ``n_samples`` are
    processed, timing each prediction's first snapshot."""
    collect = _Collect()
    source_log = logging.getLogger("fnirs_analyses.sources")
    source_log.addHandler(collect)
    published: list[float] = []
    max_queue, max_backlog = 0, 0.0
    done_at = None
    deadline = time.monotonic() + timeout
    try:
        while True:
            snapshot = runner.latest
            now = time.monotonic()
            if runner.error is not None:
                raise RuntimeError(f"The live session failed: {runner.error}")
            if snapshot is not None:
                if snapshot.model is not None:
                    published.extend([now] * (len(snapshot.model.predictions) - len(published)))
                stream = snapshot.stream
                max_queue = max(max_queue, stream.queue_length)
                max_backlog = max(max_backlog, stream.backlog_seconds or 0.0)
                finished = (
                    stand_in.poll() is not None
                    and stream.n_samples >= n_samples
                    and stream.queue_length == 0
                )
                if finished and done_at is None:
                    done_at = now
                if done_at is not None and now - done_at >= SETTLE_SECONDS:
                    return LiveRun(
                        snapshot,
                        np.asarray(published),
                        max_queue,
                        max_backlog,
                        tuple(collect.messages),
                    )
            if now > deadline:
                raise TimeoutError(f"The live run took longer than {timeout:g} s")
            time.sleep(POLL_SECONDS)
    finally:
        source_log.removeHandler(collect)


def replay(
    run: Recording, path: Path, settings: SessionSettings, model: Path
) -> tuple[ModelStatus, Snapshot]:
    """Return the model's status and the last snapshot after a max-speed replay of ``run``,
    named as the dataset recording at ``path``."""
    session = file_session(run, settings, speed=MAX_SPEED, model=model, ref=recording_ref(path))
    deadline = time.monotonic() + REPLAY_TIMEOUT_SECONDS
    with session as runner:
        while True:
            if runner.error is not None:
                raise RuntimeError(f"The replay of {path.name} failed: {runner.error}")
            snapshot = runner.latest
            if snapshot is not None and snapshot.stream.state is RunState.FINISHED:
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"The replay of {path.name} took too long")
            time.sleep(0.05)
    if snapshot.model is None:
        raise RuntimeError(f"The model didn't load in the replay of {path.name}")
    return snapshot.model, snapshot


# --- Comparisons ------------------------------------------------------------------------------


def nearest_samples(times: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Return the index of the sample nearest each of ``at (m,)`` in ``times (n,)``."""
    right = np.clip(np.searchsorted(times, at), 1, len(times) - 1)
    left = right - 1
    return np.where(np.abs(times[left] - at) <= np.abs(times[right] - at), left, right)


def completing(times: np.ndarray, predictions: Predictions) -> np.ndarray:
    """Return the index of the sample that completes each prediction's window: the first with
    ``t ≥ e``. Raise ``ValueError`` when two predictions share one."""
    indices = np.searchsorted(times, predictions.ends, side="left")
    if len(np.unique(indices)) != len(indices):
        raise ValueError("Two predictions are completed by one sample")
    return indices


def moved_markers(
    source: Recording, live_markers: Sequence[Marker], live_times: np.ndarray
) -> tuple[Marker, ...]:
    """Return the live markers placed on the source's samples of the same index."""
    at = nearest_samples(live_times, np.array([marker.time for marker in live_markers]))
    return tuple(
        Marker(float(source.times[index]), marker.value)
        for index, marker in zip(at, live_markers, strict=True)
    )


def compare(
    a: Predictions, a_times: np.ndarray, b: Predictions, b_times: np.ndarray
) -> dict[str, object]:
    """Return how predictions ``b`` agree with ``a``, matched by completing sample index."""
    ia, ib = completing(a_times, a), completing(b_times, b)
    common, pa, pb = np.intersect1d(ia, ib, return_indices=True)
    exact = (
        len(a) == len(b)
        and np.array_equal(ia, ib)
        and np.array_equal(a.ends, b.ends)
        and np.array_equal(a.probabilities, b.probabilities)
    )
    difference = np.abs(a.probabilities[pa] - b.probabilities[pb])
    return {
        "count": len(b),
        "matched": len(common),
        "same_class": int(np.sum(a.predicted[pa] == b.predicted[pb])),
        "max_probability_difference": float(difference.max()) if len(common) else float("nan"),
        "max_end_difference_seconds": (
            float(np.max(np.abs(a.ends[pa] - b.ends[pb]))) if len(common) else float("nan")
        ),
        "exact": bool(exact),
    }


def prediction_rows(
    runs: Mapping[str, tuple[Predictions, np.ndarray]],
) -> list[dict[str, object]]:
    """Return one row per completing sample index in any session: each session's end, class and
    probabilities there, empty where it issued none."""
    indexed = {name: (completing(times, p), p) for name, (p, times) in runs.items()}
    every = np.unique(np.concatenate([indices for indices, _ in indexed.values()]))
    rows = []
    for index in every:
        row: dict[str, object] = {"sample_index": int(index)}
        for name, (indices, predictions) in indexed.items():
            key = name.replace(", ", "_").replace(" ", "_")
            found = np.flatnonzero(indices == index)
            k = int(found[0]) if len(found) else None
            row[f"{key}_end_seconds"] = "" if k is None else repr(float(predictions.ends[k]))
            row[f"{key}_class"] = "" if k is None else int(predictions.predicted[k])
            for c, class_name in enumerate(CLASSES.names):
                value = "" if k is None else repr(float(predictions.probabilities[k, c]))
                row[f"{key}_p_{class_name}"] = value
        rows.append(row)
    return rows


def marker_rows(
    source: Sequence[Marker],
    source_times: np.ndarray,
    live: Sequence[Marker],
    live_times: np.ndarray,
) -> list[dict[str, object]]:
    """Return one row per marker, in order: its value and time and nearest sample in each."""
    if len(source) != len(live):
        raise ValueError(f"The source has {len(source)} markers and the live session {len(live)}")
    source_at = nearest_samples(source_times, np.array([m.time for m in source]))
    live_at = nearest_samples(live_times, np.array([m.time for m in live]))
    return [
        {
            "number": k + 1,
            "source_value": s.value,
            "live_value": m.value,
            "source_seconds": f"{s.time:.6f}",
            "live_seconds": f"{m.time:.6f}",
            "source_sample": int(si),
            "live_sample": int(li),
        }
        for k, (s, m, si, li) in enumerate(zip(source, live, source_at, live_at, strict=True))
    ]


def latency_rows(
    predictions: Predictions, times: np.ndarray, published: np.ndarray
) -> list[dict[str, object]]:
    """Return one row per live prediction: its completing sample, its end, the program's lag
    (arrival of that sample to the model's step) and the time to its first snapshot, in ms."""
    arrival = predictions.issued_times - predictions.lag_seconds
    indices = completing(times, predictions)
    return [
        {
            "sample_index": int(index),
            "end_seconds": f"{end:.6f}",
            "lag_ms": f"{lag * 1000:.3f}",
            "published_ms": f"{(seen - arrived) * 1000:.3f}",
        }
        for index, end, lag, seen, arrived in zip(
            indices, predictions.ends, predictions.lag_seconds, published, arrival, strict=True
        )
    ]


def percentiles_ms(seconds: np.ndarray) -> dict[str, float]:
    """Return the median, 95th and 99th percentile and maximum of ``seconds`` in ms."""
    ms = np.asarray(seconds) * 1000
    return {
        "median": float(np.median(ms)),
        "p95": float(np.percentile(ms, 95)),
        "p99": float(np.percentile(ms, 99)),
        "max": float(np.max(ms)),
    }


def cpu_name() -> str:
    """Return the processor's name (Windows' registry), else ``platform.processor()``."""
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        )
        return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except OSError, ImportError:
        return platform.processor()


# --- Main -------------------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="the record's data folder")
    out = parser.parse_args().out
    state = tree_state(REPO_ROOT)
    out.mkdir(parents=True, exist_ok=True)
    folder = WORK / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True)

    configuration = chosen_configuration()
    model = train(configuration)
    dataset = capture_dataset(folder)
    model_file = model_path(dataset, MODEL_NAME)
    model_file.parent.mkdir(parents=True, exist_ok=True)
    save_model(model_file, model)
    source_path = recording(TEST_RUN, subject=SUBJECT)
    source = read_bids_recording(source_path)
    settings = replay_settings(source_path, configuration.setup)
    capture_path = dataset / "sub-01" / "nirs" / source_path.name
    print(f"Model {MODEL_NAME}: {configuration.name}, saved to {model_file}")

    stand_in = start_stand_in(source_path, folder / "stand-in.log")
    try:
        data, markers = find_streams(stand_in)
        spec = LslSpec(data, markers, str(capture_path))
        print(
            f"Live: {data.name} ({data.n_channels} columns, {data.sfreq!r} Hz) and {markers.name}"
        )
        runner = open_session(spec, settings, model=model_file)
        with runner:
            live = run_live(runner, stand_in, len(source.times), source.times[-1] + 120.0)
    finally:
        if stand_in.poll() is None:
            stand_in.terminate()
        stand_in.wait(timeout=10)
    finish_capture(capture_path, markers=settings.markers)
    capture = read_bids_recording(capture_path)

    live_status = live.snapshot.model
    if live_status is None:
        raise RuntimeError("The model didn't load in the live session")
    capture_status, _ = replay(capture, capture_path, settings, model_file)
    source_status, _ = replay(source, source_path, settings, model_file)
    moved = replace(source, markers=moved_markers(source, live.snapshot.markers, capture.times))
    moved_status, _ = replay(moved, source_path, settings, model_file)

    runs = {
        "live": (live_status.predictions, capture.times),
        "capture": (capture_status.predictions, capture.times),
        "source": (source_status.predictions, source.times),
        "source, markers moved": (moved_status.predictions, source.times),
    }
    summary = summarise(source, capture, live, runs, data)
    rows_markers = marker_rows(source.markers, source.times, live.snapshot.markers, capture.times)
    write_csv(out / "markers.csv", rows_markers)
    write_csv(out / "predictions.csv", prediction_rows(runs))
    write_csv(
        out / "latency.csv", latency_rows(live_status.predictions, capture.times, live.published)
    )
    write_csv(out / "summary.csv", [{"quantity": k, "value": v} for k, v in summary.items()])
    record = {
        "format": "live-path-check",
        "version": 1,
        "commit": state.commit,
        "dirty": state.dirty,
        "run_utc": folder.name,
        "cpu": cpu_name(),
        "machine": platform.platform(),
        "python": platform.python_version(),
        "dataset": DATASET.name,
        "train_runs": list(TRAIN_RUNS),
        "test_run": TEST_RUN,
        "classes": {name: list(labels) for name, labels in CLASSES.classes},
        "configuration": configuration.name,
        "parameters": {k: repr(v) for k, v in configuration.parameters.items()},
        "model": MODEL_NAME,
        "preset": settings.view_preset.name,
        "baseline_rule": settings.baseline_rule.describe(),
        "window": {
            "window_seconds": model.info.window.window_seconds,
            "step_seconds": model.info.window.step_seconds,
            "delay_seconds": model.info.window.delay_seconds,
        },
        "predict": "during trials only (the session has a marker stream)",
        "stand_in": STAND_IN,
        "streams": {
            "data": {"name": data.name, "columns": data.n_channels, "sfreq": data.sfreq},
            "markers": {"name": markers.name},
        },
        "source_sfreq": source.sfreq,
        "poll_seconds": POLL_SECONDS,
        "lsl_warnings": list(live.warnings),
        "model_states": {
            "live": str(live_status.state),
            "capture": str(capture_status.state),
            "source": str(source_status.state),
        },
    }
    (out / "settings.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    for key, value in summary.items():
        print(f"{key}: {value}")
    return 0


def summarise(
    source: Recording,
    capture: Recording,
    live: LiveRun,
    runs: Mapping[str, tuple[Predictions, np.ndarray]],
    data: LslStream,
) -> dict[str, object]:
    """Return the record's numbers by name: samples, markers, predictions and latency."""
    names = [channel.name for channel in source.channels]
    order = [names.index(channel.name) for channel in capture.channels]
    n = min(len(source.times), len(capture.times))
    values = capture.intensities[:n]
    expected = source.intensities[:n, order]
    rate = data.sfreq
    summary: dict[str, object] = {
        "source_samples": len(source.times),
        "live_samples": len(capture.times),
        "samples_identical": bool(
            len(source.times) == len(capture.times) and np.array_equal(values, expected)
        ),
        "samples_max_abs_difference": float(np.max(np.abs(values - expected))),
        "time_max_abs_difference_seconds": float(
            np.max(np.abs(capture.times[:n] - source.times[:n]))
        ),
        "live_time_max_abs_from_k_over_rate_seconds": float(
            np.max(np.abs(capture.times - np.arange(len(capture.times)) / rate))
        ),
        "live_rate_hz": repr(rate),
        "source_rate_hz": repr(source.sfreq),
        "gaps": live.snapshot.stream.gaps,
        "max_queue_chunks": live.max_queue,
        "max_backlog_seconds": live.max_backlog_seconds,
        "lsl_warnings": len(live.warnings),
    }
    live_markers = live.snapshot.markers
    source_at = nearest_samples(source.times, np.array([m.time for m in source.markers]))
    live_at = nearest_samples(capture.times, np.array([m.time for m in live_markers]))
    same_count = len(source.markers) == len(live_markers)
    summary |= {
        "source_markers": len(source.markers),
        "live_markers": len(live_markers),
        "marker_values_identical": same_count
        and [m.value for m in source.markers] == [m.value for m in live_markers],
        "marker_samples_identical": same_count and bool(np.array_equal(source_at, live_at)),
        "marker_max_abs_time_shift_seconds": (
            float(
                np.max(
                    np.abs(
                        [s.time - m.time for s, m in zip(source.markers, live_markers, strict=True)]
                    )
                )
            )
            if same_count
            else float("nan")
        ),
        "capture_markers_identical": capture.markers == tuple(live_markers),
    }
    live_predictions, live_times = runs["live"]
    summary["live_predictions"] = len(live_predictions)
    for name in SESSIONS[1:]:
        predictions, times = runs[name]
        for key, value in compare(live_predictions, live_times, predictions, times).items():
            summary[f"{name}: {key}"] = value
    lag = live_predictions.lag_seconds
    published = live.published - (live_predictions.issued_times - lag)
    for key, value in percentiles_ms(lag).items():
        summary[f"lag_ms_{key}"] = round(value, 3)
    for key, value in percentiles_ms(published).items():
        summary[f"published_ms_{key}"] = round(value, 3)
    summary["predictions_later_than_one_sample"] = int(np.sum(published > 1.0 / rate))
    return summary


if __name__ == "__main__":
    raise SystemExit(main())
