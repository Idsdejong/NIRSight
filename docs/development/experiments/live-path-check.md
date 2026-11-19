# Live-path check: the live path against a replay

Step 6 of the paper plan's [order of work](../../../reports/paper-structure.md#order-of-work), the
instrument check behind C1. A captured run is played over LSL as Aurora would play it, into the
program's live path, and the live predictions are compared with headless replays.
**The live path gives exactly the predictions of a replay of what it captured: 266 of 266, with
probabilities equal to the bit.** A replay of the source file does not match exactly, because the
Aurora stand-in moves each marker onto its nearest sample. With the markers moved the same way,
the source replay gives the same class for all 266 predictions, with probabilities within 5.3 × 10⁻⁶.
Each prediction is issued a median 26 ms after its sample arrives, and at most 53 ms after it.

- **Run:** 2026-11-19, at `0ca0b53`, from a clean worktree with `data/` linked
  (`settings.json`: `"dirty": false`).
- **Command** (about 15 minutes, 817 s of them streaming):

  ```powershell
  $env:PYTHONUTF8 = 1
  uv run python -m tools.experiments.live_path_check --out docs/development/experiments/data/live-path-check
  ```

- **Output:** [`data/live-path-check/`](data/live-path-check/): `settings.json`, `summary.csv`
  (every number below), `markers.csv`, `predictions.csv` (each session's prediction per
  completing sample) and `latency.csv`. The model, the capture's dataset and the stand-in's log go
  to `outputs/live-path-check/<UTC>/`, which git ignores.
- **Machine:** AMD Ryzen AI 9 365 w/ Radeon 880M, Windows 11 (build 26200), Python 3.14.4. The
  stand-in, the program and the check ran on this one machine.

## Setup

| | |
|---|---|
| Data | eps-finger-tapping-2026, sub-01. Run 5 is played: 4155 samples, 96 channels (48 pairs × 760/850 nm), 5.086 Hz, 817 s, 56 markers. |
| Model | Rest (the cued rest `still`; a live session has no late-rest marker) vs tap (the five fingers), trained on runs 1–4 with the sweep's choice `047b7c4010` as the grid builds it: the Sweep preset (Butterworth 0.02–0.2 Hz, order 2), 4 s windows every 1 s, no label delay, mean and slope of HbO and HbR, logistic regression (C = 1, no balanced weights). Baseline from the markers. Saved with `save_model`, as the trainers save models, in the capture's dataset. |
| Stand-in | `fnirs_streaming.replay_stream` in a subprocess, its constants set for the run: Aurora's layout (`Aurora`, type `NIRS`, 193 float32 columns: a frame counter, the raw intensities at 760 and 850 nm, zeros for HbO and HbR), the file's triggers on `Aurora Triggers` (int32), real-time speed, no loop, starting once the program reads both streams. |
| Live path | The headless engine's live path, the one the app's Session → LSL stream uses: `open_session` with an `LslSpec` of the two streams (markers from the trigger stream), the model loaded, the stream captured into a new dataset as run 5 and finished as the app's Stop does (`finish_capture`). The model predicts during trials only, since the session has a marker stream. |
| Live predictions | The session's own prediction log (`ModelStatus.predictions`): window end, probabilities, the time it was issued and its lag. The check also reads the runner's newest snapshot every 1 ms, to time when each prediction is published. |
| Replays | Headless max-speed sessions with the same settings and model on (1) the live capture, (2) the source file, (3) the source with each marker moved to the source sample whose index the stand-in sent it with. |
| Matching | Samples and markers by sample index; predictions by the index of the sample that completes their window (the first sample at or after its end). |

## Results

**Samples: identical.** All 4155 samples arrived, and the capture's values equal the source's
exactly (max absolute difference 0). The run was recorded from Aurora's float32 stream, so its
values survive float32 over LSL unchanged. The times differ by at most 27 µs: the stand-in stamps
sample *k* at *k* / rate instead of sending the file's own times. The stream's nominal rate is
5.0862629844607 Hz (MNE's estimate, which the stand-in advertises) against the file's
5.086263020833333 Hz.

**Markers: the same samples, other times.** All 56 markers arrived with the same values, and each
is nearest the same sample index as in the source. Their times moved by up to 0.097 s, because the
stand-in sends each trigger with its nearest sample's time stamp. The capture holds exactly the
markers the live session received.

**Predictions.** The live session issued 266 predictions. Compared with each replay, by
completing sample:

| Replay | Predictions | At the same sample | Same class | Max probability difference | Exact |
|---|---:|---:|---:|---:|---|
| The live capture | 266 | 266 | 266 | 0 | yes |
| The source file | 266 | 155 | 154 | 0.095 | no |
| The source, markers moved | 266 | 266 | 266 | 5.3 × 10⁻⁶ | no |

- **Against the capture** the predictions are identical: the same ends, the same probabilities
  bit for bit. This is C1's claim: a replay of what a live session captured gives what it predicted.
- **Against the source** they differ, and the cause is the stand-in, not the live path. The
  marker that ends the baseline moved by 0.080 s, so the baseline's end and with it every window
  end moved by 0.080 s (`predictions.csv`). For 111 of the 266 predictions the end passes a sample,
  so the completing sample changes. Of the 155 that keep it, 66 hold the same samples and differ by
  at most 2.0 × 10⁻⁶. In the other 89 the window's start passes a sample, and they differ by a
  median 0.003 and at most 0.095. One of them changes class (p(rest) 0.528 live, 0.484 source).
- **With the markers moved** every prediction is at the same sample and has the same class. What
  remains is the times (≤ 27 µs) and the nominal rate (a relative difference of 7 × 10⁻⁹), which
  change the filter's coefficients and the slope feature slightly. The capture is the source's
  values with exactly these times, this rate and these markers, and its replay is exact, so
  nothing else differs.

**Latency.** Per prediction, from the arrival of the sample that completes its window. Arrival is
when the program's reader takes the sample from the LSL inlet. 266 predictions:

| | Median | 95th percentile | 99th percentile | Max |
|---|---:|---:|---:|---:|
| Arrival → the model's step (the session's lag) | 25.7 ms | 50.5 ms | 51.9 ms | 53.0 ms |
| Arrival → the first snapshot holding it | 29.8 ms | 54.1 ms | 55.9 ms | 58.0 ms |

- Most of it is waiting for the next step: the runner steps every 50 ms, so a sample waits 0–50 ms
  for it. The work after the step begins (features, classification, the snapshot, and the check's
  1 ms polling) is a median 3.5 ms and at most 7.5 ms.
- **Dropped or late: none.** No sample was dropped (4155 of 4155, no gaps, no LSL warnings). At
  most one chunk waited in the reader's queue, and at most one sample (0.197 s) was received but
  not yet processed. No prediction came later than one sample period (197 ms) after its sample.
- The lag doesn't include the time a sample sits in the LSL inlet before the reader's next poll
  (every 10 ms), the network, or the filter's own delay, which is a property of the signal and not
  of the program's processing.

## Pass or fail

**Pass.** The live path's predictions equal those of a replay of its capture exactly, and they
are issued well within one sample period. Against the source file the bar of exact equality is
not met. That is due to how the stand-in replays the file, and the "markers moved" replay accounts
for it: no class changes, and differences of at most 5.3 × 10⁻⁶ in probability.

## Limits

- **A loopback, not Aurora.** The stand-in ran on the same machine, so there is no network, no
  Wi-Fi from the NIRSport2 and none of Aurora's own buffering or chunking; LSL's clock correction
  between hosts was close to zero. With a real device, arrival times and the lag would include
  those. The equality itself doesn't depend on timing: the session is chunk-invariant, and the
  capture records exactly what arrived.
- **The stand-in's stream isn't Aurora's in every detail.** Its labels (`S1-D1:760`) stand in for
  Aurora's metadata-described ones (`1-1:1`; [lab record](../lab-environment.md#verified-streaming-results)),
  it sends no `NIRS-Meta-Data`, and Aurora's own trigger stream (`NIRStarTriggers`, two columns)
  isn't what the program reads. In the lab the markers come from a one-column trigger stream, at
  their own times, so they aren't moved onto samples as here.
- **One run, one model, one machine,** with no other load. The model predicts during trials only
  (266 windows); other ends of the grid weren't tested live.
- **Predictions aren't saved by the app.** No program change was made: the check reads the
  session's own prediction log at the end of the run, which is what the app displays
  ([formats](../../program/formats.md): predictions aren't saved).
