# fnirs_analyses: specification

What the app does and the rules it follows. [plan.md](plan.md) says in which order it gets
built, [ui.md](ui.md) how it looks, and [../CLAUDE.md](../CLAUDE.md) how the code is written.
This file replaces the planning notes `happy-knitting-catmull.md`. When a decision changes,
change it here first.

## Purpose

`fnirs_analyses` is a Qt desktop app and a set of headless tools for fNIRS data. It is used to:

- look at the signals and their quality, live or replayed from a file;
- run a trained classifier continuously and see how it behaves, second by second;
- train and compare classifiers offline, on exactly the windows the live app sees.

It is comparable to Turbo-Satori (TS) but does not copy it. We want to test whether other
classifiers beat TS's built-in SVM without depending on TS's features.

## Decisions

| Topic | Decision |
|---|---|
| Independence | Nothing in `fnirs_analyses` imports or copies code from `fnirs_offline` or `fnirs_streaming`, models included. Channel-name parsing, stream discovery, file reading and the SNIRF writer are written here. The Qt app replaces the retired Textual monitor and live plot (M8). |
| Data-agnostic | The app knows only what the source provides and what the user supplies (protocol, montage, bundle). Dataset knowledge lives in `protocols/*.json`, `montages/*.json` and `datasets/`, never in the engine or the app. |
| Sources | A file (`.nirs` or `.snirf`, replayed) or an LSL data stream with an optional marker stream. Real live runs may have no marker stream. |
| Protocol | A JSON file that maps each trigger value to a name, a role (`baseline`, `rest`, `task`, `ignore`) and an optional duration, and defines groups. Without one, triggers are raw values. A block lasts the entry's duration, else until the next strictly later trigger (`core/blocks.py`); Signals shades task blocks and Response's boxcars use the same rule. |
| Baseline | A session setting, not part of a preset: the first N s (default 20 s, works without triggers) or the block started by the protocol's `baseline` trigger. It sets the OD reference and the quality flags. |
| Montage | From the file when it has optode positions; otherwise a montage file from `montages/`, matched to the stream by channel name. Needed for distances (Beer–Lambert) and positions (maps). |
| Presets | Built-in presets in code (`REFERENCE`, `TS_INSPIRED`), read-only. Saved presets are JSON files in `presets/`. A preset is one ordered list of stages, optical density and Beer–Lambert included; each stage has a kind and a method (`standard`, `ts_implementation`, `dspfilters`, …) with its own parameters. A `ts_implementation` method computes what Turbo-Satori 2.2.2 computes where TS's algorithm differs from our standard one; until a method is written it is a placeholder. The header's view preset drives Signals and Response; quality uses raw intensities, so its flags don't depend on the preset. A model always runs on the preset stored in its bundle. |
| Turbo-Satori | **Naming:** the Turbo-Satori name appears in code and the GUI only where we follow TS's specification and our own method differs (method `ts_implementation`, module `<kind>_ts_implementation.py`), and for TS's preset (`TS_INSPIRED`). Where TS's algorithm is the only one we have, it carries the plain name: the moving average, the EMA and the linear detrend are the `standard` methods of their kinds and are the same as TS's; only these docs say so ("Method rules"). The methods that follow TS reproduce its deliberate behaviour, odd constants and float32 settings included, and are checked against TS exports. Where TS's code shows nothing, a method uses the published default and lists it as assumed. A TS bug is not reproduced unless the user asks for it as a separate method. The participant's age and the processing sample rate are session settings. |
| Classification | Training happens in Python (scripts and batch). The app loads **one bundle at a time** and predicts every step. Loading another bundle replaces it. The engine keeps one `LiveModel` per bundle, so several can run at once later. |
| Bundle checks | Any mismatch between bundle and session blocks the model: channels, wavelengths, rate, baseline rule, an unimplemented preset stage. Channels flagged bad at baseline do not block: they are filled from training statistics and listed. |
| Scoring | Only with triggers and a protocol. Without them Classify shows predictions only. |
| Label timing | A window's label is read at `e − D`, and those label times sit half a step off the baseline end, `b + (k + ½)·S`. Protocols put triggers on whole steps after the baseline, so no label time lands on a trigger, where sample snapping would decide the label by chance (M9.1; see "Reference numbers"). It is a rule of the grid, not a bundle setting. |
| Recording | Live LSL sessions are recorded by default: raw data and markers to SNIRF (own writer), plus the protocol, presets and bundle used and every issued prediction. A recording replays as a file. |
| Live and offline | One set of causal processing code. File, LSL, training and batch go through the same path. |
| Speed | A test tool, not hard real time. Input is buffered; when processing lags, the app shows by how much. |
| UI | PySide6 and pyqtgraph. Tabs: Session, Signals, Pipeline, Quality, Response, Classify. It replaces the Textual monitor. |

## Where information comes from

| Information | Comes from | Without it |
|---|---|---|
| Channel names, wavelengths, sample rate | The source (file or LSL stream info) | Required |
| Optode positions, distances | The source, else a montage file chosen in Session | Raw and OD only; no Hb, no maps |
| Trigger values and times | File stim data or the marker stream | No events: Response off, Classify predicts only |
| Trigger names, roles, durations, groups | The protocol (dataset-specific): edited in the Session tab, stored in `protocols/*.json` | Raw values; Response and scoring off |
| Baseline window | Session setting | First 20 s |
| Participant age, processing sample rate | Session settings (the per-sample methods only); in batch and training, the launcher | Our unset age maps to 0; the source's rate. TS file-loading defaults can differ; see Method rules. |
| Processing | View preset (views), the bundle's preset (model) | Required |
| Classes, window, step, label delay, channel schema | The bundle | Required for Classify |

## Program flow

1. **Session tab, pick a source.** File: open a `.nirs` or `.snirf`. LSL: discover streams, pick
   the data stream and a marker stream (default: the one on the same host; or none). The tab lists
   what the source provides: channels, wavelengths, rate, positions, triggers.
2. **Set up.** Montage (skipped when the file has positions), protocol (optional), baseline rule.
   Trigger values without a protocol entry are listed. A protocol is opened from a file, or
   created and edited in the Session tab; a valid edit applies to the session at once, and Save
   writes the file. The file format is unchanged.
3. **Start.** LSL sessions start recording unless recording is off.
4. **Views fill in.** Until the baseline is complete, OD and Hb are NaN and the quality flags are
   pending; the header says so.
5. **Changes while running.** A protocol change relabels and rescores, without reprocessing,
   unless it moves the protocol baseline. A baseline-rule or view-preset change recomputes the
   history (rule 5). A new source starts a new session.
6. **Moving in time (file replays).** A seek forward processes every sample up to the position,
   fast, so the result equals playing through (rule 1). A seek back starts a new session that
   replays the file up to the position, so nothing after it is known (rules 5 and 6); the speed
   and pause state carry over. A live stream can't seek.

| Situation | Signals | Quality | Response | Classify |
|---|---|---|---|---|
| Triggers + protocol | Named triggers | Flags at baseline end | On | Predictions and scores |
| Triggers, no protocol | Raw values | Same | Off: "add a protocol" | Predictions; "Add a protocol in Session to score" |
| No marker stream | No trigger list | Same (first N s baseline) | Off: "needs events" | Predictions only; "No marker stream: scoring off" |

## Causality and recomputation rules

1. **Causal.** Output for sample *t* depends only on input up to *t*, whatever the chunking. Tested
   per stage and end to end (predictions included): one chunk, many chunks and a prefix give
   identical overlapping output. A linear detrend subtracts from each sample the trend fitted on
   data up to that sample, never on the whole recording.
2. **Baselines.** Output that needs a baseline is NaN until the baseline is complete, regardless of
   chunking. Samples inside the baseline stay NaN.
3. **Standard filters** start per channel at their first finite input sample, with their state set
   to that sample's steady state. After the start, a non-finite sample gives NaN and leaves the
   state unchanged.
4. **Per-sample methods** (built on `processing/per_sample.py`: the TS implementations, the moving
   average, the EMA, the linear detrend and the DSPFilters Butterworth) follow TS instead of rules 2
   and 3: they number the samples from the first one, output 0 (not NaN) until the baseline has
   passed, and start their filters there with TS's own initial state. A non-finite sample after that
   gives NaN and leaves the state unchanged, as in rule 3 (TS never gets one).
5. **Recomputation.** A preset or baseline-rule change, or a late marker that changes the baseline,
   rebuilds the pipeline and replays the raw history. The result equals what a live run with those
   settings from the start would have produced. A protocol change only relabels.
6. **Issued predictions** are logged with their settings and never revised.

## Engine

### Time

- The session time axis is seconds since the session's first sample.
- Recordings, sources and chunks keep the source's own clock (file time, or LSL time). The session
  subtracts its first sample's time, the same way for files and LSL.
- Markers are placed on that axis by timestamp. A marker that arrives late is inserted in time
  order (rule 5).
- Markers that arrive before the first sample wait for it, then go on the axis like the rest (at a
  negative time if they are older).
- Intervals are half-open, `start <= t < end`: history slices, trigger ranges, the baseline window
  and classifier windows.
- Both LSL inlets use only mne-lsl's `clocksync` flag, since triggers may come from another
  computer. No dejitter or monotonic timestamp smoothing: real gaps remain visible. A sample
  whose timestamp does not increase is dropped with a logged warning; the session continues.
- Recorded SNIRF times are the session-axis float64 values, starting at 0.0 s. Replay therefore
  reproduces the exact times rather than subtracting a large LSL origin a second time.
  session.json retains the first sample's source time for cross-reference.

### Input and buffering

- `Source` gives non-blocking `poll() -> Chunk` (samples and markers since the last call) and
  `info` (name, kind, channels, rate, montage if known, marker stream if any, length for files).
- A `Chunk` holds sample times `(n,)`, values `(n, channels)`, marker times and int values `(m,)`,
  and its arrival time. Its arrays are read-only or must be treated as such.
- A feed (`ChunkFeed`) hands chunks to the session with `drain()` and stamps each with its arrival
  time on the feed's clock.
  - `SourceReader` polls a source in its own thread into an unbounded queue. It owns the source
    and closes it.
  - `SyncFeed` polls once per `drain()` without a thread, for tests and batch; errors propagate.
- `FeedStatus` holds the queue length, the newest sample time received, the reader error
  (`"RuntimeError: device lost"`) and whether the source is exhausted and fully drained.
  - The session derives the backlog from it: newest received sample time minus newest processed
    sample time, on the session axis, never below 0.
  - The session counts timestamp gaps from the times it appends: a step between samples longer
    than 1.5 sample periods, across chunk boundaries too.
  - The received rate is measured from the sample times of the newest 10 s: `(count − 1) / span`.
- `FileSource` paces a recording by sample time × speed (1×, 2×, 10×, max):
  - Samples and markers go out in packets of `chunk_seconds` (0.25 s) of file time, counted from
    the first sample. A packet is released once the replay position has passed its end.
  - The replay clock starts at the first poll; pause stops it.
  - At max speed one poll returns everything left; batch and tests use it this way, without
    threads.
  - Pause and speed are thread-safe setters.
  - `seek(position_seconds)` catches up to a later position: the packets up to it go out over
    the next polls, at most `SEEK_SECONDS_PER_POLL` (10 s) of file time per poll, whatever the
    speed or pause, and the replay clock waits meanwhile; then the replay goes on at its speed or
    stays paused. A position at or before the current one changes nothing (a replay never goes
    back); at or past the length it releases everything. `Progress.seek_to_seconds` is the
    target while catching up. At max speed the replay runs on to the end once caught up.
- `LslSource` with `discover(timeout_seconds=1.0)` returns regular streams first, then name/host.
  `LslStream` retains name, type, source_id, hostname, channel count and nominal rate (0 means
  irregular). Reopening resolves by source_id with minimum=1. Irregular or text data streams
  are refused with an instruction to pick a regular numeric stream.
  - Inlets drain non-blocking pulls of at most 1024 until fewer arrive. Values and times are
    float64 copies, independent of the inlet's reusable buffers. Live input is never exhausted.
  - Channel names come from the full stream description, falling back to "channel k" when absent.
    Unparsed names give raw data only; no Aurora-specific naming or position guesses.
  - Same-host marker selection considers every irregular stream, prefers type Markers, then name.
    Markers accept numeric whole numbers or integer text, including whitespace; decimal text and
    other values are dropped with a logged warning. Marker timestamps are not snapped to samples.
  - The data clock offset is refreshed at most every 5 s on the reader thread and read safely by
    snapshots. Discovery waits for its timeout, so the app runs it on a daemon worker thread.

### History

- The full raw history is kept (about 11 MB per hour for 96 channels at 3.91 Hz), so any setting
  change can be recomputed. Processed outputs of the view pipeline are kept the same way.
- Histories are append-only: rows below the published length are never written again; a recompute
  builds new arrays. This makes snapshots cheap and safe to read from the GUI thread (they hold
  views, not copies).

### Processing

A pipeline runs a preset's enabled stages in order. A preset is one ordered list of stages:
optical density converts raw intensities to OD, Beer–Lambert converts OD to Hb, and every other
stage sits where its kind allows. The pipeline exposes four taps, each with its channels and unit:

| Tap | What | Channels | Unit (`REFERENCE`; `TS_INSPIRED`) |
|---|---|---|---|
| `raw` | the input, untouched | the source's | `a.u.` |
| `od` | what enters Beer–Lambert | the wavelength channels, in input order | `OD`; `OD (log10)` |
| `hb` | Beer–Lambert's output | every pair's `hbo`, then `hbr`, then `hbt` (`S1_D1 hbo`, …) | `µM`; `a.u. (×200)` |
| `filtered` | the last stage's output; `hb` without later stages | as `hb` | as `hb` |

- **Stage interface:** a stage is built knowing its input, so `output_channels` and `output_unit`
  are attributes; `process(times, values) -> values` keeps its state between chunks.
- **Kinds and methods** (`processing/registry.py`, `STAGES`): a `StageKind` has a label, the
  domains it takes (`raw`, `od`, `hb`) and what it converts to. Optical density takes `raw` and
  gives `od`; Beer–Lambert takes `od` and gives `hb`; the filter kinds take any domain. Each kind
  has methods; a `Method` (`processing/base.py`) holds its params dataclass, its factory (None for
  a placeholder), its status, its source, its assumed parts and, for linear filters, its frequency
  response `gain(params, context, freqs)`.

  | Kind | Methods |
  |---|---|
  | `optical_density` | `standard`, `ts_implementation` |
  | `beer_lambert` | `standard`, `ts_implementation` |
  | `butterworth` | `standard` (band-pass), `ts_implementation`, `dspfilters` (DSPFilters ports) |
  | `moving_average` | `standard` (TS's moving average) |
  | `exponential_moving_average` | `standard` (TS's EMA) |
  | `linear_detrend` | `standard` (TS's structure, exact least squares) |

  - **Statuses:** `standard` (our textbook definition), `placeholder` (not written yet; it can't
    be built), `unverified` (written from "Method rules", no reference export compared yet),
    `verified` (equals a reference export, here TS's, in a `data` test).
  - **Parameters:** a frozen dataclass per method, mirroring the source's settings. Each field
    has `param(label, unit, choices, help)` metadata, and its type gives its kind (number, whole,
    boolean, choice, per wavelength), so the Pipeline tab edits every method the same way
    (`processing/params.py`).
  - The per-sample methods (`optical_density_ts_implementation.py`,
    `beer_lambert_ts_implementation.py`, `butterworth_dspfilters.py`, `moving_average.py`,
    `exponential_moving_average.py`, `linear_detrend.py`) import only `processing.base`,
    `processing.params` and `processing.per_sample` within `processing` (a test checks it), so
    they never depend on a standard method.
- **Building:** `Pipeline.build(preset, context)`. The context holds the raw channels, the rate, the
  montage, the baseline window, the participant's age and the processing sample rate. The stages up
  to Beer–Lambert end at `od`, Beer–Lambert is `hb`, the rest end at `filtered`. To recompute (rule
  5), build a new pipeline and push the raw history in one call; `push` rejects times that don't
  increase.
- **Unavailable taps:** data a stage can't handle makes its tap and every later one unavailable,
  with a reason the UI shows: no positions (raw and OD only), an unknown wavelength, a pair
  missing a wavelength or a position, a band edge above the Nyquist frequency.
- **Placeholders:** a preset with an enabled placeholder method can't be built
  (`NotImplementedError`); `Preset.unimplemented()` lists those stages for the bundle check.
- **Optical density (standard):** `-ln(I / I0)`, `I0` the mean intensity over the session's
  baseline window.
  - Without a baseline window, OD and every later tap stay NaN.
  - A ratio `I / I0` that isn't finite and > 0 gives NaN; a channel whose `I0` isn't finite and > 0
    is NaN throughout.
  - A window that holds no samples gives NaN throughout and logs a warning.
- **Beer–Lambert (standard):**
  - OD uses the natural log; the extinction coefficients (cm⁻¹/M, decadic) are multiplied by ln 10.
  - Wavelengths are paired per source–detector pair by channel name.
  - Distances come from the montage, in mm, converted to cm in one place.
  - `ΔHb = E⁻¹ · OD / (d · DPF)`, output in µM, with the pseudo-inverse for more than two
    wavelengths. HbT = HbO + HbR.
  - Prahl's table, stored for the wavelengths we meet (760 nm: HbO 1486.5865, HbR 3843.707;
    850 nm: HbO 2526.391, HbR 1798.643). An unknown wavelength makes Hb unavailable, naming it.
  - MNE's default table isn't Prahl's (760 nm: 586, 1548.52; 850 nm: 1058, 691.32), so our Hb
    differs from MNE's defaults by design. With MNE's coefficients they agree to 1.8 × 10⁻⁴ (MNE
    rounds ln 10 / 10 to 0.2303).
- **Butterworth (standard):** a band-pass, `scipy` SOS, causal (rule 3).
- **TS's methods:** the rules are in "Method rules". Optical density's, Beer–Lambert's and
  Butterworth's `ts_implementation`, the moving average and the EMA (TS's) match TS's exports
  (`data` tests); `TS_INSPIRED` is built from them. Butterworth's `dspfilters` shares the
  low-pass and high-pass (checked against the same exports) but its band-pass has no export, and
  the linear detrend is checked by unit tests only: both are `unverified`.
- **Presets:**
  - `REFERENCE`: standard optical density; standard Beer–Lambert with Prahl and DPF 6 at both
    wavelengths; standard Butterworth band-pass 0.01–0.2 Hz, SOS order 2
    (`butter(2, [0.01, 0.2], "bandpass")`).
  - `TS_INSPIRED`: TS 2.2's default preprocessing: optical density's and Beer–Lambert's
    `ts_implementation` (scale 200, distances from the positions), the moving average (low-pass
    order 2 at 0.4 Hz, high-pass order 2 at 0.03 Hz).
- **Preset editing** (`processing/preset_editing.py`, for the Pipeline tab): pure functions from a
  preset to a changed one (insert, remove, move, enable, method, parameter; the kinds that may be
  inserted at a position). A change that breaks the chain raises `ValueError`; a new method keeps
  the stage's parameters when it has the same params type.
- **Frequency responses** (`processing/frequency_response.py`): `stage_gains(preset, context,
  freqs)` gives each enabled filter stage's complex response from its method's `gain`, at the
  frequencies of the source's rate; `chain_gain` multiplies them. Optical density and
  Beer–Lambert act on each sample alone and aren't listed. A stage without a response (the linear
  detrend changes with every sample; a placeholder; a band above Nyquist) says why, and the chain
  leaves it out.
- Adding a method is its `Method` and an entry in its kind's methods; adding a kind is an entry in
  `STAGES`. Presets, the pipeline and the Pipeline tab need no change.

### Quality

- **Metrics,** per pair, from the raw intensities of one window: the baseline window for the
  flags, the last 60 s (`newest − 60 < t ≤ newest`) for "now".
  - **CV** per wavelength: `100 · SD / mean` of the raw intensity, SD at ddof 0.
  - **SCI:** each wavelength's window OD, `−ln(I / mean of I over the window)`, band-passed with
    `butter(2, [0.5, 1.5], "bandpass", output="sos")` through `sosfiltfilt` (zero phase, default
    padding); the Pearson correlation between the two wavelengths. With more than two
    wavelengths, the lowest correlation over all wavelength pairs.
  - **Cardiac share** per wavelength: a Welch spectrum of the window OD (Hann segments of the
    shortest power of two covering 16 s, at most the window; half overlap; constant detrend);
    `100 ·` the power in 0.7–1.5 Hz ÷ the power above 0 Hz. Shown only; flags don't use it.
  - Zero phase is still causal here: a metric is a statistic of a completed window, so it never
    uses a sample after the window's end. Quality therefore uses neither the pipeline's OD (NaN
    inside the baseline) nor its causal filters, and the view preset doesn't change it.
- **Flags,** from the baseline: **bad** if SCI < 0.6 or max CV > 15 %, or either is NaN; **check**
  if SCI < 0.8 or max CV > 7.5 %; else **good**. Thresholds are a setting (`QualityThresholds`).
- **NaN and short windows:**
  - A channel with a non-finite or non-positive intensity in the window gives NaN metrics, and so
    does a flat channel (its SCI and cardiac share are 0/0). Other pairs are unaffected.
  - A window with fewer than 16 samples gives NaN everywhere (`sosfiltfilt` pads 15 samples). A
    baseline that short flags every pair bad and logs a warning.
- **Freezing:** flags are computed at the first sample with `t ≥` the baseline end (the moment OD
  gets its reference) and frozen for the session, so a model sees the same channels throughout.
  Without a baseline window they stay pending. There is no reset: to recompute, the session builds
  a new `QualityTracker` and pushes the raw history once; only a new baseline window does that, and
  a view-preset change keeps it. "Now" is shown, never used.
- **Unavailable:** no wavelength channels; one wavelength; a pair missing a wavelength, or a
  duplicate channel; a sample rate ≤ 3 Hz (the 1.5 Hz band edge). The tracker raises
  `StageUnavailable` with the reason.
- **Our numbers:** S01R1's baseline (78 samples) gives S3_D3 SCI 0.690 (check), and 0.805 over the
  last 60 s; S01R2's gives 0.796. They match the design's prototype numbers to 0.01 (S4_D2's
  baseline SCI is 0.875 where the design shows 0.88), and its cardiac % (the 760 nm value) to 0.1.

### Session

`Session(feed, settings, transport=, link=, clock=)` is the engine. It has no threads: `step(commands)`
runs on the `SessionRunner` thread (tests and batch call it directly), and `snapshot()` publishes
the result. It owns the feed and closes it. `clock` (default `time.monotonic`) is the feed's
clock, which stamps each chunk's arrival; the model's issued times and lag are on it.

- **Step order:** apply the commands; drain the feed; receive at most `MAX_STEP_SECONDS` (30 s)
  of the drained chunks onto the session axis (raw history, triggers), always at least one chunk,
  the rest waiting for the next step; read the feed status; resolve the baseline window; then either rebuild (the window changed) or
  push the step's new raw rows to the view pipeline and the quality tracker; update the model slot
  (checks, channel use, build or push the LiveModel); post the step's events as messages; append new data, events, settings and predictions to the recorder.
- **Invariant:** after every step each processed tap equals the view preset's pipeline, built with
  the current window, over the whole raw history (rule 5). The window is resolved again every step,
  so a late marker, a protocol change under the protocol rule, a rule change and the first sample
  under `FirstSeconds` are one code path.

  | Change | Rebuilds |
  |---|---|
  | Baseline window (late marker, rule, protocol under the protocol rule) | view pipeline and quality tracker |
  | View preset | view pipeline; the frozen flags stay (quality uses raw intensities) |
  | Protocol, window unchanged | nothing: relabels and rescores only |
  | Montage | view and model pipelines; raw-data quality stays frozen |
  | Participant age, processing sample rate | view and model pipelines; quality stays frozen |

- **Settings:** one frozen `SessionSettings` (protocol, baseline rule, view preset, thresholds,
  montage for a source without positions, participant age, processing sample rate). Commands
  replace it; the snapshot carries it. The age (whole years) and the processing sample rate (Hz)
  reach the per-sample methods through the pipeline context; None means unknown (0 for the DPF of
  Beer–Lambert's TS implementation, as TS does) and the source's rate.
- **Bounded steps:** a large backlog (a seek) is processed over several short steps, so
  snapshots keep coming and commands apply between them; chunk invariance makes the result equal.
  `behind` is True while drained chunks wait. The feed status counts them in `queue_length`, and
  `exhausted` only once none wait, so `finished` still means every chunk was processed.
- **Commands:** `SetProtocol`, `SetBaselineRule`, `SetViewPreset`, `Pause`, `Resume`, `SetSpeed`,
  `Seek(position_seconds)`, `LoadBundle(path)`, `StopModel()`, `SetMontage(montage)`,
  `SetParticipantAge(age_years)`, `SetProcessingSampleRate(rate_hz)`, `StartRecording(root)` and
  `StopRecording()`. The age and rate commands recompute the view ("Participant age 30 years;
  recomputed N samples"), and the model is checked and rebuilt with them. Pause, speed and seek reach the
  `FileSource` passed as `transport`; a seek posts "Seek to 215.0 s: every sample up to it is
  processed", or a warning when the replay is already past it. A command the session can't carry out never raises; it becomes a warning or an
  error message: a preset with placeholder methods (nothing changes), a transport command without
  a file replay, a bundle that can't be loaded (the current model stays), a stop without a model.
- **Montage command:** source positions take precedence: "This source has its own positions; a
  montage file isn't used" and no change. Otherwise settings.montage and processing change at once,
  with "Montage ?name?: 48 of 48 pairs; recomputed N samples". The quality tracker stays intact.
- **Snapshot:** the source info, the settings, the presets on offer, the stream status, the
  baseline status (window, complete), read-only views of each available tap's history, the
  unavailable taps with their reason, the triggers, quality (frozen flags, "now", why unavailable),
  the model (None without a bundle), `recording` (active progress or last error, otherwise None),
  and the newest 100 messages. RecordingStatus holds root, folder, seconds, samples, triggers, error. It holds views and frozen objects, never engine objects. `app/` may
  import only `core` and `session`, so `session.snapshot` re-exports every other type it uses.
- **Run states:** `failed` (the feed reports an error), `finished` (the source is exhausted and
  every chunk processed), `seeking` (a file replay catching up to a later position), `paused` (a
  paused file replay), `waiting` (no sample yet), `stalled` (no chunk for 5 s after the first
  sample), `running`;
  checked in that order.
- **Model:** `LoadBundle` loads the folder on the session thread; the new model slot replaces any
  earlier one and starts a new prediction log. The slot runs the checks on load and whenever the
  rule or montage changes, gives the bad pairs to the LiveModel when the flags freeze, and builds the
  LiveModel from the raw history when it starts, when the window or montage changes and when it is
  unblocked; otherwise it pushes the step's new rows. `StopModel` stops predicting for good; the
  predictions and scores stay.
  - States, checked in this order: `stopped`; `blocked` (a failed check, or the LiveModel could
    not be built); `waiting for the baseline` (predictions began, then the baseline window became
    unknown, e.g. the protocol set to None under the protocol baseline: nothing is predicted until
    it resolves, and the earlier predictions and scores stay); `warming up` (no prediction yet);
    `running`.
  - `snapshot.model` (`ModelStatus`): the `BundleInfo` and folder, the state and why it is
    blocked (`Baseline rule: protocol baseline; trained with first 20 s`), the checks, the channel
    use, the first end (`WindowSpec.first_end(b)`, None until the window is known), read-only views of every
    prediction, the newest prediction (class, probability, held since, lag), the expected class
    at the newest end (the trigger in force at `e − D`), why scoring is off (`No marker stream:
    scoring off`; `Add a protocol in Session to score`; `Protocol ⟨name⟩ can't score this task:
    …`), the scores and the behaviour. Scores are cached until the log, the triggers or the
    protocol change, so a snapshot every 50 ms doesn't recompute them.
- **StreamStatus:** includes idle_seconds (clock minus newest non-empty chunk arrival, None before
  the first sample) and clock_offset_seconds (None until the reader has an estimate), alongside the received
  rate, gaps, queue, backlog and file progress. A kept frozen Snapshot leaves analysis tabs still;
  acquisition, processing, recording, Session and the header keep receiving the latest state.
- **"Now" quality** is refreshed at most once per second of data: 60 s of metrics take about 11 ms,
  too much for every step at 10×.
- **Messages:** an event log, numbered from 1 and logged at their level: the baseline found,
  changed (with the samples recomputed) or lost; protocol, rule and preset changes; refused
  commands; unavailable taps or quality; flags frozen ("Quality flags from the baseline: 47 good,
  1 check, 0 bad"); the source stopping with an error or finishing. For the model: `Bundle ⟨name⟩
  loaded: ⟨task⟩, ⟨kind⟩`, `Could not load bundle ⟨path⟩: …`, `Model blocked: ⟨check⟩: ⟨text⟩`,
  `Bundle checks pass` (first time and after a block), `Model fills bad channels from training
  statistics: S2_D2`, `Model can't run: …`, `First prediction at 30.5 s`, `Model waits for the
  baseline; no predictions until it is found`, `Model stopped`, `No model to stop`.
- **Runner:** `SessionRunner` drains the submitted commands, steps, takes a snapshot and publishes
  it as `latest` (with a sequence number), then waits 0.05 s, or not at all while the session is
  behind. It keeps stepping after the source finishes, so settings can still change. An exception ends the thread and goes to `error`.
- **Factory** (`session/factory.py`): `app/` can't import formats or sources, so it describes a
  source as `FileSpec(path, speed, start_seconds=0.0, paused=False)` or
  `LslSpec(stream, markers, record_to=None)`, and calls
  `open_session(spec, settings, bundle=)`. That reads the file, wires `FileSource` →
  `SourceReader` (started) → `Session` (with the source as transport) → `SessionRunner` (not
  started), and submits `LoadBundle` before the first step, so even a max-speed replay runs the
  model from the first sample. Before the reader starts, the source is paused when `paused` and
  seeks to `start_seconds` when > 0, so even at max speed nothing past the start comes out early;
  this is how the app seeks back. A missing file raises `FileNotFoundError` naming it; the reader's
  `OSError` or `ValueError` passes through. `replay_headless.py` and the app both use it.
  Live specs open LslSource and wire its reader into Session with link=source. If record_to is set,
  StartRecording is submitted after LoadBundle, before the first step. Both specs expose label
  for opening errors. `find_lsl_spec(name, timeout_seconds)` discovers one regular name match and
  same-host markers; none or several matches raise ConnectionError with the hosts found.
- **Headless:** `replay_headless.py` prints new messages and `status_line(snapshot)` once per
  wall-clock second: `141.0 / 349.7 s · running · backlog 0.0 s · baseline 0.0–20.0 s · 47 good,
  1 check, 0 bad · trigger 2 · rest at 140.0 s`. With a bundle (`BUNDLE`, loaded before the first
  step) the model's parts follow:

  | Model | Parts |
  |---|---|
  | blocked | `model blocked: ⟨reason⟩` |
  | warming up | `warming up, first prediction at 30.5 s`, or `warming up, waiting for the baseline` |
  | waiting for the baseline | `waiting for the baseline · last tapping P 0.92 at 214.5 s`, then the scores |
  | running, stopped | `tapping P 0.92 since 213.5 s` (stopped: `stopped` first) |
  | with scores | `bal. acc 0.78 (chance 0.50, 185 s) · 16 of 18 blocks` (`–` for NaN) |
  | scoring off | `rest 52 %, tapping 48 % · 3.1 switches/min` |

### Response (built later)

Answers "where and how strongly does the task show up?", to check that a preset keeps the
response, to choose channels and to compare with TS's map by eye. Needs events and a protocol.

- **GLM:** each channel regressed on the expected response to each task label, plus drift terms;
  refit on all data so far every N seconds.
  - Intercept included. One predictor per protocol label with role `task`: the boxcar (duration
    from the protocol, else until the next trigger) convolved with a two-gamma HRF normalised to
    peak 1, so a beta is the response amplitude in µM. Labels with role `rest` are the implicit
    baseline.
  - Confounds: linear trend and DCT high-pass; optional AR(1) correction.
  - Early in a run only labels with an onset get a predictor; a beta is NaN until estimable (no
    rank-deficient fits).
  - On the filtered signal (TS's "use fully preprocessed signal") the same causal filter is
    applied to the design columns.
  - Contrasts: each task label vs rest, and each protocol group vs rest.
  - t-values are trusted only after validation on synthetic data with autocorrelated noise.
- **Event average** for the selected channel, per label: from 5 s before onset to 10 s after the
  block ends, baseline-corrected on the pre-onset mean, mean ± SE, updated as blocks complete.

### Classification

**Task and classes.** A task names classes, each a list of protocol labels or groups, e.g.
rest vs tapping = {rest: [rest], tapping: [tapping]}. Training resolves them to trigger values
through the protocol. The bundle stores both names and values.

**Windows** (one function for training, batch and live):

- Window ends lie on a grid `e_k = first_end + k·S`, where `b` is the baseline end, `W` the
  window length, `S` the step and `D` the label delay. The label times `e − D` sit half a step off
  the baseline end: `first_end = b + D + (k₀ + ½)·S`, the first such end with `e ≥ b + W`
  (`k₀ = ⌈(W − D)/S − ½⌉`). For W 10 s, S 1 s, D 5 s that is `b + 10.5 s`.
- Why: protocols put their triggers on whole steps after the baseline (in the finger tapping runs,
  every trigger lies within 0.192 s of the 1 s grid that starts at the baseline end). With
  `first_end = b + W`, label times fell on trigger times, and `.nirs` onsets snapped to samples
  decided labels by chance. Half a step off, every label time is at least 0.3 s from every trigger
  in all runs, for any step whose multiple matches the trigger spacing.
  `label_margins(triggers, ends, D)` measures this for other data; batch results report the
  smallest margin.
- Every path computes end *k* as `first_end + k * S` (`WindowSpec.first_end`), never as a running
  sum, so the floats are identical.
- The window for end `e` holds the samples with `e − W ≤ t < e`. It is complete once a processed
  sample with `t ≥ e` exists; the prediction is issued then.
- `WindowSpec(window_seconds=10, step_seconds=1, delay_seconds=5)` holds W, S and D.
- The label at time `u` is the value of the latest trigger with time ≤ `u` (none before the first
  trigger). A window's label is the label at `e − D`, `D` being the label delay.
- Windows whose label is in none of the task's classes are not used for training and not scored.
  For a finger model that means rest windows.

**Features.** Registry of per-window functions, one value per channel: mean, slope (µM/s, least
squares over the window), peak (the largest value), variance (ddof 0). NaN in a channel's window
gives NaN for that channel; a window with fewer than 2 samples gives a NaN row. Later:
single-trial GLM betas, raw windows for the GRU.

- **Model input** (`FeatureInput`): a tap (`filtered` by default), its channels by name
  (`S1_D1 hbo`) and the features per channel. Feature names are channel-major:
  `S1_D1 hbo mean`, `S1_D1 hbo slope`, `S1_D1 hbr mean`, …
- **Feature stream.** One class serves training and live: it builds the bundle's preset in the
  session's context (the baseline window must be known), keeps the input tap's columns for the
  windows still to come, and returns the ends each chunk completes with their features. Training
  pushes each run in one chunk, the live model the session's chunks; rule 1 makes the numbers
  equal exactly. Features are computed on C-ordered arrays, since numpy's column sums round
  differently in Fortran order.

**Models.** Fixed, documented settings. Feature models are sklearn pipelines:
`SimpleImputer(keep_empty_features=True) → StandardScaler → model`, so a NaN feature is filled
with the training mean.

| Kind | Model |
|---|---|
| `lda` | `LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto")` |
| `svm` | `CalibratedClassifierCV(SVC(kernel="linear", C=1.0, random_state=seed), method="sigmoid", cv=5, ensemble=False)`, the TS-like baseline |
| `logreg` | `LogisticRegression(C=1.0, max_iter=1000, random_state=seed)` |
| `xgboost` | `XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.1, tree_method="hist", n_jobs=1, random_state=seed)` |
| `gru` | GRU on the raw window (PyTorch, optional extra; later) |

- The seed is a bundle setting. Training needs every class in its windows; the probability
  columns are the classes in task order.
- `svm`: sklearn 1.9 deprecates `SVC(probability=True)`; the calibrated wrapper is its
  replacement (Platt scaling over 5 stratified folds, then one SVC on all the data).
- `xgboost` is imported only when a model of that kind is made. It runs on one thread, which
  keeps it deterministic and keeps it from starting a thread pool next to the session.

**Bundle** (a folder; in code `Bundle(info, model)`, and snapshots carry the `BundleInfo` only):

- `bundle.json` (`BundleInfo`), keys in this order: `format`, `version`, `name`, `task`
  (`{name, classes: [{name, labels}]}`), `classes` (`[{name, labels, values}]`, the model's
  column order), `model_kind`, `feature_input` (`{tap, channels, features}`), `window`
  (`{window_seconds, step_seconds, delay_seconds}`), `sfreq`, `wavelengths_nm`, `preset` (the full
  preset file, header included), `baseline_rule`, `protocol_name`, `training_files`
  (`[{name, sha256}]`), `training_metrics` (`{name: number}`), `seed`, `git_commit` (or null),
  `created` (ISO 8601, UTC). Strict: unknown and missing keys are errors.
- Saving refuses a folder that already holds a bundle unless told to overwrite. Every load
  problem, a broken `model.joblib` included, is an error naming the folder.
- The model next to it: `model.joblib` (whole sklearn pipeline) or `model.pt` (`state_dict` plus
  an architecture name; loaded with `weights_only=True`).
- joblib files can run code when loaded: load only bundles you made.

**Checks when a bundle is loaded** and whenever the baseline rule changes (any failure blocks the
model, so it never predicts, and says why; the checks come in this order):

| Check | Passes when | Passed | Failed |
|---|---|---|---|
| Channels | Every pair the model reads exists in the source with every training wavelength | `48 of 48 matched` | `47 of 48 matched; missing S3_D3` (at most 5 named, then `and N more`) |
| Wavelengths | Same set as in training | `760, 850 nm, as trained` | `760 nm; trained with 760, 850 nm` |
| Rate | Within 1 % of the training rate | `3.91 Hz, as trained` | `7.81 Hz; trained at 3.91 Hz (more than 1 % apart)` |
| Baseline rule | Same rule as in training (same N for first N s) | `protocol baseline, as trained` | `first 30 s; trained with protocol baseline` |
| Preset | Every enabled stage has an implemented method | `Reference, as trained` | `Mine uses placeholder methods: Linear detrend (standard)` |
| Processing | The model's tap can be built from this source (Hb needs positions) | `filtered tap available` | the pipeline's reason, or `not built: the preset uses placeholder methods` |

Not blocking: channels used by the model that were flagged **bad** at baseline are set to NaN and
filled by the imputer ("weakens the result"); **check** channels are kept; both are listed. The
flags freeze at the first sample with `t ≥ b`, and the first prediction needs a sample with
`t ≥ first_end ≥ b + W`, so the bad pairs are known before any prediction, whatever the chunking.

**Live model.** A `LiveModel` holds the bundle and a feature stream with its own pipeline built
from the bundle's preset in the session's context. It issues a prediction per grid end and
appends it (end time, probabilities, issued time on the session clock, lag) to a prediction log,
which is never revised (rule 6).

- The log belongs to the session's model slot and survives rebuilds. A rebuild (a new baseline
  window, the model unblocked) pushes the raw history again but issues only ends after the log's
  last end.
- Lag is the time from the arrival of the sample that completed the window (the first sample with
  `t ≥ e`) to the prediction, on the session clock. Training and batch have no arrival times, so
  their lag is NaN.
- A model predicts one window at a time, since BLAS rounds a batch of rows differently from single
  rows; so a window's probabilities don't depend on the chunking.

**Warm-up.** No prediction until the baseline is complete and the first window is full: the first
prediction is at the first grid end (30.5 s for a 20 s baseline, a 10 s window, a 1 s step and a
5 s delay).

**Scoring** (pure functions of the predictions, triggers and the task's classes; nothing is
stored, so a protocol change rescores without reprocessing). The session resolves the bundle's
task through its current protocol to score; without a protocol, or when the protocol lacks the
task's labels, scoring is off and says why.

- **Expected class** at end `e`: the class whose labels contain the label at `e − D`. If none, the
  second is not scored.
- **Per second:** confusion matrix (rows expected), recall per class (NaN for a class never
  expected), balanced accuracy (mean recall over classes present; NaN with nothing scored), chance
  level (1 / number of classes), number of scored seconds. The scores keep the expected class per
  prediction (`SecondScores.expected`, `NO_CLASS` where not scored), so the app's strip doesn't
  recompute it.
- **Blocks:** every trigger whose label is in a class starts a block that lasts until the next
  trigger with a later time, of any value. Its ends are `onset + D ≤ e < next onset + D`, the same
  ends the per-second rule gives the block's class. It is complete once the newest end is
  `≥ next onset + D`; a running block isn't counted. Its predicted class is the class with the
  highest mean probability over those ends (lowest index on ties); it is right when that is the
  expected class (for two classes: mean P(expected) > 0.5).
- **Switched after:** the first block end `e_i` where the predicted class is the expected class at
  `e_i` and at the next end `e_{i+1}` (which may lie past the block); the value is `e_i − onset`.
  The search starts at the block's first end, `onset + D`.
  - "already ⟨class⟩" when the switch is found at the block's first end and the prediction at the
    last end ≤ onset was already the expected class.
  - "never" when the block is complete and no such end exists; "pending" while it may still come.
  - The median switch delay uses the numeric values of completed blocks only.

**Without triggers** there is no ground truth, so Classify shows how the prediction behaves
(`Behaviour`, computed whenever there are predictions, with or without scores; numbers only, no
warnings):

- `share`: the share of predictions per class.
- `switches`: predictions whose class differs from the one before; `switches_per_minute` between
  the first and the last end (NaN with fewer than 2 predictions).
- Holds: a run of one class ended by a switch, so there are `switches` holds; the running one is
  not counted. A hold lasts from its first end to the first end of the next run.
  `median_hold_seconds` over all holds and `median_hold_by_class` (NaN without one).
- `mean_probability`: mean P(c) over the predictions of class c (NaN for a class never predicted).
- `uncertain_share`: the share of predictions with P(predicted) < `UNCERTAIN_PROBABILITY` (0.6).

### Recording

- `Recorder(root, info, now=)` creates a unique `<YYYY-MM-DD_HH-MM-SS>_<name>/` folder, suffixing
  same-second collisions. It imports no session code; RecordingSlot owns its lifecycle in Session.
- `StartRecording(root)` writes the whole history so far, then appends each step. Starting twice
  or stopping without a recording gives a warning. Session.close flushes and closes the writer.
  App stream connections record by default unless the checkbox is off. Direct LslSpec callers
  opt in with record_to. Reconnect carries the latest active root, else None.
- Raw data and markers go incrementally to recording.snirf. Times and values are float64 on the
  session axis (first sample 0.0 s). One stim group per distinct value has name=str(value), rows
  `(onset, 0, 1)`; group numbers are unrelated to values, so value 0 and late/duplicate markers
  remain exact. A Counter difference detects markers inserted into the middle of the log.
- HDF5 is flushed every second of data and on close. Probe positions are written in mm only
  when known, and rewritten when the montage changes. Channels must parse as `S#_D# <nm>`;
  otherwise recording reports that it is not possible. Input still runs as raw data.
- Sidecars are rewritten when their setting changes: protocol.json, preset.json via save_preset,
  montage.json, and session.json. Optional sidecars are removed when no longer in use.
  messages.csv keeps the entire numbered event history, including changes before recording began.
- Each model slot gets `model_<n>_<bundle>/bundle.json` and predictions.csv, preserving prior slots
  after another bundle loads. Columns: end_seconds, predicted (class name), P(?class?) in class
  order, issued_seconds, lag_seconds, baseline_start_seconds, baseline_end_seconds.
  Predictions already issued when recording starts have empty baseline columns, since their
  historical baseline is not known. New predictions keep the baseline in use when issued.
- An OSError or ValueError stops recording and posts "Recording stopped: ?"; acquisition and
  processing continue. The error remains visible in snapshot.recording and the transport row.
- A recorded SNIRF opened as a file with the same settings and bundle gives exactly equal raw
  samples, triggers and predictions. Synthetic and S01R2 tests cover this, including the frozen
  reference numbers at 215 s. LSL marker times are preserved.

### Training, evaluation and batch

- **Prepared runs** (`classify/runs.py`): `prepare_run(recording, protocol, rule, thresholds,
  participant_age_years=, processing_sample_rate_hz=)` puts a run on the session axis (seconds since
  its first sample, triggers moved with it), resolves its baseline from its own triggers (a run
  whose baseline can't be resolved is an error naming it) and freezes its baseline flags as a
  session does. The age and the processing sample rate go to the pipeline, as the session settings
  do; a bundle stores neither. Training and evaluation both start from a `PreparedRun`.
- **Training** processes each training run in one chunk through the causal pipeline (identical to
  live by rule 1), cuts windows on the grid, extracts features and fits. Everything learned
  (scaling, imputation, selection) is fit on training runs only.
  - `classify/training.py`, in steps that batch reuses: `run_features(run, preset, window,
    feature_input)` (no task needed), `with_classes(features, run, classes, D)`, and
    `fit_bundle(windows, classes, feature_input, settings, sfreq=, wavelengths_nm=,
    protocol_name=, …)`. `run_windows(recording, protocol, classes, settings, feature_input)` and
    `train_bundle(recordings, protocol, settings)` chain them. `TrainingSettings` holds the name,
    task, model kind, preset, baseline rule, windows, tap, measures (`hbo`, `hbr`), features
    (`mean`, `slope`), quality thresholds and seed.
  - **Bad pairs are masked per run:** the run's own baseline flags make the features of its bad
    pairs NaN before fitting, as live does; the imputer fills them.
  - The model reads the tap's channels of the chosen measures, in tap order, from the first run
    (`model_input`). All runs need the same channels and wavelengths, and rates within 1 % of the
    first (`check_alike`).
  - Training metrics: `windows`, `windows ⟨class⟩` per class, and `training balanced accuracy`
    (in-sample, never a test score). `bundle.json` also keeps each file's SHA-256 and the git
    commit (`core/provenance.py`).
  - Launcher `train_bundle.py`: constants for the files, scheme, model kind, preset, baseline,
    windows, seed, the participant's age and the processing sample rate, and output folder; it
    refuses to overwrite a bundle unless `OVERWRITE`. `train_bundle(..., participant_age_years=,
    processing_sample_rate_hz=)` trains on one participant's runs.
- **Evaluation** (`classify/evaluation.py`):
  - A `Fold` names its group (a subject), a unique name, its training runs and its test run.
    `EVALUATIONS` maps a scheme to a function from groups (group → run names in recording order)
    to folds; a scheme is one function and one entry.
  - `last_run_held_out` (primary): per group, train on every earlier run, test on the last; a group
    with one run gives no fold (S15, S23). `leave_one_run_out` (secondary, M11.2) also trains on
    runs recorded after the test run.
  - `replay(bundle, run)`: the bundle checks against the run (a failure raises `ValueError`
    "Model blocked on S03R2: …"), then a `LiveModel` with the run's bad pairs filled in, pushed the
    whole run in one chunk. It is the session's code path, so batch numbers equal what the app
    shows for the same file and bundle; a test proves it exactly, with a filled-in pair.
  - `run_scores(predictions, classes, triggers, D)` → `RunScores`: predictions and scored seconds,
    accuracy, balanced accuracy, chance, recall per class, the confusion matrix, blocks right of
    completed, median switch delay, switches per minute, the uncertain share and the smallest
    label margin.
  - Tuning, if any, uses nested run-level validation, never the reported test results: inner
    folds over a fold's training runs are a function of `Fold.train`.
- **Against TS's SVM:** TS predicts per trial, so comparison uses block-level scores on the same
  trials. TS's predictions are typed into `ts_predictions.csv` (subject, run, trial onset,
  predicted label); there is no TS importer.
- **Batch** (`batch/`, no dataset knowledge: the launcher passes the runs and tasks):
  - `Candidate(name, model_kind, preset=REFERENCE, tap="filtered", measures, features)`: a model
    and its input, so one batch can compare model kinds, presets (M10), feature sets (M12) and the
    GRU (M11). Candidates with the same input share their features.
  - `BatchRun(group, name, path, notes, participant_age_years=None)`: an input file; a group's
    runs are listed in recording order.
  - `BatchSettings(name, protocol, tasks, candidates, evaluation="last_run_held_out",
    reference="svm", baseline_rule, window, thresholds, seeds=(0,), write_features=True,
    processing_sample_rate_hz=None)`.
  - `run_batch(settings, runs, output_root, repo_root=, now=, on_result=)`: each run is read and
    prepared once (named after its `BatchRun`, not its file), and its features computed once per
    model input. A run whose baseline can't be resolved, or whose channels, wavelengths or rate
    differ from the first usable run's, is left out and listed. For each task × fold × candidate ×
    seed it fits a bundle on the training windows, saves it, replays the test run and scores it.
    An error in one fold (a blocked model, a class without training windows) becomes a results
    row with its text; the batch goes on. The same inputs give byte-identical tables.
  - Launcher `batch_run.py`: constants for the subjects, schemes, candidates, reference, evaluation,
    baseline, windows, seeds, the processing sample rate, and output; ages are read from the
    dataset's demographics workbook. It
    prints a line per result (`S03 · rest vs tapping · lda: bal. acc 0.57 (chance 0.50, 305 s) · 19
    of 31 blocks`) and the folder.
  - Launcher `compare_presets.py`: the M10.4 comparison, both presets for each of LDA, SVM,
    logistic regression and XGBoost, both label schemes, S01–S24, seed 0. Same baseline, window,
    features and quality handling as `batch_run.py`; age from the workbook, source rate used.
    `summary-<model>.md` compares presets within that model, using the existing summary writer;
    `demographics.txt` records the workbook's path and SHA-256. No GUI or LSL is required.
- **Batch outputs** in `outputs/analyses/<YYYY-MM-DD_HH-MM-SS>_<name>/` (UTC; git-ignored). A
  window is `<run>#<k>`, `k` its index on the run's grid; empty cells are missing, NaN or
  infinite numbers.

| File | Contents |
|---|---|
| `settings.json` | Format `fnirs-analyses/batch` v2: the settings (protocol, tasks, candidates with their full presets and features file, evaluation, reference, baseline rule, windows, thresholds, seeds, the processing sample rate), the inputs (group, name, file, SHA-256, notes, participant age, why left out), the folds, the groups without a fold and why, Python and package versions, git commit and dirty flag, start and finish times |
| `features/<candidate>.csv` | Once per distinct model input, for every run in a fold: `window_id, group, run, end_seconds, label` (the raw value at `e − D`), `class(<task>)` per task, then the features |
| `folds.csv` | `task, fold, role, window_id`: the training windows a model is fitted on (those with a class) and every test window |
| `predictions.csv` | `candidate, task, evaluation, seed, group, fold, run, window_id`, then `end_seconds, predicted` and `P(<class>)` for every class of any task (as a recording's predictions.csv starts), then `expected` |
| `results.csv` | One row per candidate × task × fold × seed: the keys, `test_run, train_runs, n_train_windows`, the `RunScores` (recall as `recall(<class>)`, the confusion as JSON) and `error` |
| `summary.md` | Per task: per candidate the mean ± SD over groups of each metric, with chance; paired differences against the reference candidate; errors |
| `models/<candidate>_<task>/<fold>[_seed<k>]/` | The bundles; any one loads in the app |

- **Summary** (`batch/summary.py`, `summarize(folder)` regenerates it from `results.csv` and
  `settings.json`):
  - Seeds are averaged per group first; failed results are listed, not scored; empty values are
    left out of every mean.
  - Per task and candidate: groups, then mean ± SD (sample SD) of balanced accuracy, accuracy,
    share of blocks right, median switch delay, switches per minute and scored seconds; chance in
    the heading.
  - Paired against the reference (the linear SVM by default), for balanced accuracy and the share
    of blocks right: mean ± SD of the per-group differences over the groups both have, how many
    groups are better, equal or worse, a two-sided Wilcoxon signed-rank p (exploratory, not
    corrected; none below 6 groups), and the per-group table.
  - `METRICS` lists the metrics: one entry per metric. TS's per-trial predictions (M11.2) join as
    a candidate with block metrics only.

## File formats

All JSON files carry `"format"` and `"version"`; loaders reject unknown versions with a message.

**Protocol** (`protocols/<name>.json`):

```json
{
  "format": "fnirs-analyses/protocol",
  "version": 1,
  "name": "Finger tapping 2025",
  "triggers": [
    {"value": 1, "name": "initial rest", "role": "baseline", "duration_seconds": 20},
    {"value": 2, "name": "rest", "role": "rest", "duration_seconds": 10},
    {"value": 3, "name": "thumb", "role": "task", "duration_seconds": 10},
    {"value": 8, "name": "final rest", "role": "ignore", "duration_seconds": 20}
  ],
  "groups": {"tapping": [3, 4, 5, 6, 7]}
}
```

(Values 4–7 omitted here: index, middle, ring, little.)

- `duration_seconds` is optional; other entry fields are rejected.
- Values are unique, and entry and group names are unique together.
- Every group value needs an entry.

**Preset** (`presets/<name>.json`), version 2: name, `copied_from` (left out when there is none)
and the ordered stages, each with `kind`, `method`, `enabled` and its method's `params`.

```json
{
  "format": "fnirs-analyses/preset",
  "version": 2,
  "name": "Reference",
  "stages": [
    {"kind": "optical_density", "method": "standard", "enabled": true, "params": {}},
    {"kind": "beer_lambert", "method": "standard", "enabled": true,
     "params": {"extinction": "prahl", "dpf": {"760": 6.0, "850": 6.0}}},
    {"kind": "butterworth", "method": "standard", "enabled": true,
     "params": {"low_hz": 0.01, "high_hz": 0.2, "order": 2}}
  ]
}
```

- Presets are strict: unknown keys anywhere and missing params are errors, and defaults never fill
  gaps, because a bundle keeps a preset snapshot.
- `kind` is a key of `STAGES` and `method` one of its methods; `params` are that method's fields.
  A placeholder method loads and saves, but a pipeline can't be built from it.
- The chain is checked by walking the domains from `raw`: every stage must take the domain it is
  in, and the preset must end in Hb. So optical density and Beer–Lambert come exactly once, in
  that order, and can't be turned off.
- Version 1 (a Beer–Lambert object and a filter list) is refused: "make it again from a built-in
  preset, or retrain the bundle that holds it".

**Montage** (`montages/<name>.json`): name, units (`mm`), source and detector positions, and the
channel pairs. Chosen in Session for a source without positions. `montage_from_recording` and
`export_montage.py` export a `.nirs` or `.snirf` that has positions; missing positions raise ValueError.
The versioned reference file is montages/finger_tapping_2025.json (S01R1).

```json
{
  "format": "fnirs-analyses/montage",
  "version": 1,
  "name": "positions from S01R1_TRIM.nirs",
  "units": "mm",
  "sources": [[x, y, z], ...],
  "detectors": [[x, y, z], ...],
  "pairs": ["S1_D1", "S1_D3", ...]
}
```

Source *k* in a pair name is `sources[k − 1]`. Only `mm` is accepted; readers convert a file's
unit (`mm`, `cm`, `m`) on reading.

**Recordings** (`.nirs`, `.snirf`; incremental SNIRF writing in formats/snirf_writer.py):

- **Trigger values.** One rule serves both formats (`formats/conditions.py`). A condition's value
  is its name when the name is an integer (`"3"`). Otherwise it is the condition's number: the
  column of `s` + 1 in `.nirs`, or *k* of `stim<k>` in SNIRF.
  - A name that isn't just the value is kept as a stim name, for the Session tab.
  - Two conditions with the same value are an error.
  - A stim counts only when its `s` entry or its amplitude is > 0.
- **`.nirs`:**
  - channels follow `SD.MeasList`;
  - positions come from `SD.SrcPos3D`/`DetPos3D` when present, else `SrcPos`/`DetPos`, in
    `SD.SpatialUnit`.
- **SNIRF:**
  - only raw-intensity columns are read: `dataType` 1, or `dataTypeLabel` "RAW";
  - `measurementList<k>` is ordered by *k* as a number, and `measurementLists` isn't supported;
  - positions come from `probe/sourcePos3D`/`detectorPos3D` in `metaDataTags/LengthUnit`.
- **Missing positions.** Without positions or a known unit, the recording has no montage, and a
  warning is logged.

**Recording folders:** recording.snirf plus session.json, optional protocol.json, preset.json,
montage.json, messages.csv, and model_<n>_<bundle>/{bundle.json,predictions.csv}. session.json has
format `fnirs-analyses/recording`, version 2, source name/kind/channel names/rate/marker source,
first_sample_source_seconds, started (ISO 8601), baseline_rule, thresholds, montage_name,
participant_age_years, processing_sample_rate_hz (each null when not set), and `time_axis: "session"`. The nominal rate is also stored as metaDataTags/SamplingRate in SNIRF,
so replay uses exactly the rate used for live processing; older files infer it from sample times.
MontageName and MontagePairs preserve the montage identity/coverage, alongside the standard probe
position datasets and LengthUnit mm. Each measurementList stores channelName to preserve the
sender's original parsed spelling. Raw time/data datasets are resizable float64.

**Bundle:** see Classification.

**Turbo-Satori exports** (`.ntc`, read by `formats/ntc.py` only to compare with TS): int16
version 1, int32 sources, detectors and samples (14 bytes), then float64 values series-major:
HbO for every channel, then HbR, then HbT, each `samples` long, channels in the input's pair
order.

## Dataset: finger tapping 2025

Used by `datasets/finger_tapping.py`, `protocols/finger_tapping_2025.json` and the training
scripts only.

- 96 channels: 48 pairs at 760 and 850 nm; 3.91 Hz. Files in
  `data/NIRS-FingerTappingDataset_Published2025/Sxx/SxxRy_TRIM.nirs` (SNIRF copies in
  `data/FingerTappingDataset_Published2025/`).
- The SNIRF copies' metadata include `SatoriVersion` 204.
  - They hold the 96 RAW columns plus dOD, HbO and HbR columns (288 in all; `dataType` 99999 with
    a label).
  - Their raw data equal the `.nirs` files exactly.
  - Their onsets are exact (20.0 s), while `.nirs` snaps them to samples (19.968 s), up to 0.128 s
    apart.
- S01R1 has optode distances of 25.9–40.2 mm (S1_D1: 34.2 mm).
- Conditions: 1 initial rest 20 s (`baseline`), 2 rest 10 s ×16 (`rest`), 3–7 thumb, index,
  middle, ring, little 10 s ×3 each (`task`, group `tapping`), 8 final rest 20 s (`ignore`).
- Exceptions (`Experimental notes.txt`, corrected where the files disagree):
  - S19 (both runs): initial rest 120 s, final rest under 5 s. The notes file says S18, but S18's
    baseline is 20 s and S19's is 120.064 s; a `data` test checks this.
  - S02R4–R6 and S20: condition 1 is both initial and final rest (30 s each), no condition 8,
    condition 2 occurs 15 times.
  - S25 uses different labels (0–5) and is excluded. Never use S25 for development or replay.
  - S15 and S23 have a single run and are dropped from per-subject schemes.
- **Run discovery** (`discover_runs(root)`, `find_run(root, subject, run)`): `Sxx/` folders and
  the files in them named `SxxRy_TRIM.nirs`, with `S` for `R` accepted (`S07S2_TRIM.nirs` is run 2)
  and any case. Other files and folders are ignored, S25 is skipped, and a file whose subject
  differs from its folder's, or a run found twice, is an error. Each `Run` carries the exceptions
  above that apply to it as notes.
- **Label schemes** (`LABEL_SCHEMES`, plain data): rest vs tapping = {rest: [rest], tapping:
  [tapping]}; which finger = {thumb, index, middle, ring, little}, one label each.
  `Task.from_scheme` turns one into a task.
- **Ages** (`read_ages(root, subjects) -> dict[int, int]`): read the first worksheet of
  `SubjectDemographics.xlsx` with `openpyxl` in read-only/data-only mode. Locate the unique
  `Subject` and `Age` headers; accept case-insensitive S-numbers and positive whole numeric
  ages. Ignore rows with neither subject nor age (the workbook's totals footer). Missing,
  duplicate or invalid requested ages raise `ValueError`; S25 cannot be requested. Batch
  launchers pass the ages explicitly into `BatchRun`; the engine does not read demographics.
  S01 is 32, S03 is 34. Standalone training and Session still take explicit age settings.
- Development and replay data: S01R1 (and S01R2 to test a model trained on R1).

## Reference numbers

M10.4 adds a separate TS_INSPIRED regression (2026-10-30): S01R1 → S01R2, LDA rest vs tapping,
age 32 from the workbook, source processing rate, protocol baseline, 10 s / 1 s / 5 s windows.
Whole-run balanced accuracy `0.7870967741935484`, 320 predictions, 305 scored seconds, confusion
`[[120, 35], [30, 120]]` (rest, tapping). Saved-bundle Session predictions match batch exactly
across five chunking patterns, including each intermediate prefix. These are separate from the
REFERENCE values below; the cross-subject preset comparison is recorded under M10.4 in plan.md.

From the earlier prototype (not in the repo): LDA rest vs tapping, mean and slope of HbO and HbR
per pair, 10 s window, 1 s step, 5 s delay, REFERENCE chain, OD baseline from trigger 1 to the
next trigger. Trained on S01R1, replayed on S01R2:

| At | Prototype | Ours |
|---|---|---|
| 215.0 s | balanced accuracy 0.75 (chance 0.50) over 186 scored seconds | 0.784 (chance 0.50) over 185 scored seconds |
| 215.0 s | confusion (rows expected rest, tapping): [[75, 19], [27, 65]], recall 0.80 / 0.71 | [[74, 21], [19, 71]], recall 0.78 / 0.79 |
| 215.0 s | 16 of 19 blocks right, median switch delay 5.0 s over 13 blocks | 16 of 18, median 6.372 s over 17 blocks |
| 215.0 s | prediction tapping, P 1.00, since 214.0 s; first prediction at 30.0 s | tapping, P 0.918, since 213.468 s; first prediction at 30.468 s (shown as 30.5 s) |
| Whole run | 25 of 31 blocks right | 29 of 31 (balanced accuracy 0.826 over 305 s) |
| S01R2 baseline | quality: S3_D3 "check", no bad channels | the same |
| S01R1 baseline | quality: 47 good, 1 check (S3_D3), 0 bad | the same |

Our numbers are the regression test (`classify/test_reference_run.py`). At 215.0 s the newest end
is 214.468 s; its label time is before the 209.9 s trigger, so that block hasn't started for
scoring and 18 blocks are complete, where the prototype counted 19.

**Re-frozen in M9.1 (label timing).** Before M9.1 the grid started at `b + W`, and our numbers
were 0.699 over 186 s, [[65, 29], [27, 65]], 12 of 19 blocks (median 6.968 s over 18), tapping
P 1.00 since 212.968 s, and 23 of 31 over the whole run (0.774 over 306 s). We measured why they
differed from the prototype's (batch runs, which equal the session exactly; one change at a time
from the old grid):

| Variant | Balanced accuracy at 215.0 s | Blocks at 215.0 s | Whole run |
|---|---|---|---|
| Old grid (`b + W`) | 0.699 | 12 of 19 | 23 of 31 |
| Exact trigger times (SNIRF copies) for labels and scoring | 0.795 | 16 of 18 | 29 of 31 |
| Window ends on whole seconds (30.0 s, …) | 0.715 | 13 of 19 | 24 of 31 |
| OD with values during the baseline | 0.742 | 14 of 19 | 25 of 31 |
| Slope in units per window (×10) | 0.699 (identical) | 12 of 19 | 23 of 31 |
| Slope as last minus first sample | 0.752 | 16 of 19 | 28 of 31 |

The largest effect was trigger timing: the old grid started at a trigger, so a window's label time
`e − D` fell on the nominal trigger times, and `.nirs` onsets snapped to samples (up to 0.128 s)
decided by chance whether a label switched one window early. M9.1 moved the label times half a
step off the triggers (Classification → Windows); the new numbers are close to the exact-times
variant. The prototype's other differences stay: its OD had values during the baseline (rule 2
makes them NaN, so its filters started earlier) and its slope was per window. We changed nothing
to match them.

## Method rules

How Turbo-Satori 2.2.2 (TS) processes, which the per-sample methods follow. Each rule comes from
TS's code, read for us by the user's local AI, or was measured on a TS export; where the two
disagreed (three times), the export won.

**Which methods are TS's.** Optical density's, Beer–Lambert's and Butterworth's
`ts_implementation` follow TS where our `standard` method differs. The moving average, the EMA and
the linear detrend have no other version: their `standard` methods are TS's algorithms, the same
as TS's, under their plain names (the linear detrend with the fit corrected, see below).
Butterworth's `dspfilters` is TS's Butterworth with DSPFilters' full band-pass instead of TS's.
The later DSPFilters families (RBJ, Chebyshev, Elliptic, Bessel, Legendre) get a `dspfilters`
method, and a `ts_implementation` one only where TS's form differs from DSPFilters.

**The exports** (`data/comparison-data/<name>/`, git-ignored; the `data` tests read them): TS
playing back `data/Sport2FingerTapping/sub-Sub1/nirs/sub-Sub1_task-Motor_run-1_nirs.nirs` (20
pairs at 760 and 850 nm, 5734 samples, 3-D positions in mm), participant age 30, TS restarted
before each.

- Folders by what was on: `none`; `ma-lp`, `ma-hp`, `default` (moving-average low-pass and
  high-pass: `TS_INSPIRED`); `ema-lp`, `ema-hp`, `ema-lphp`; `bw-lp`, `bw-lp3` (order 3), `bw-hp`,
  `bw-lphp`, `bw-bp` (centre and bandwidth 0.001 Hz, TS's defaults); `dt`, `dt-ma`; `ma_bw`
  (moving-average high-pass and Butterworth low-pass).
- Each holds `_TSI.ntc` (Beer–Lambert's output, the same in all), `_filtered_TSI.ntc`, and the
  settings in `_filtered_TSI.txt` and `.sri`.

**Raw-wavelength options check** (2026-10-30): the user supplied `none-with-raw` with raw
linear detrend and moving average enabled. Compared with `none`, `_TSI.ntc` is byte-identical.
The filtered NTC differs only at indices 0–202, before the baseline completes; all HbO, HbR
and HbT values from index 203 onward are exactly equal, with no tolerance (5,734 samples,
20 pairs). In both exports, filtered Hb equals unfiltered Hb after baseline. Settings text,
`.sri`, GLM results, AR orders and protocol are byte-identical too. This supports the code
reading below for processed output, but does not prove the controls took effect in the raw
display: their state is not recorded in these settings files. Filtered pre-baseline display
values are excluded. A `data` regression test checks full Hb byte equality and exact
post-baseline filtered equality.

**M10.4 published-dataset exports** (`data/ts-exports/`, inspected 2026-10-30): a separate
experiment on `NIRS-FingerTappingDataset_Published2025`, not the exports above. Every copied
input matches the canonical `.nirs` by SHA-256: 1,367 samples, 48 pairs, 760/850 nm, positions
in mm, 3.90625 Hz. Baseline 0–20 s, first processed sample index 78, Hb scale 200.

- `S01R1/age-30-diagnostic` and `S01R1/default`: effective age 30, moving-average LP 0.4 Hz
  and HP 0.03 Hz, both order 2. Full `TS_INSPIRED` matches after baseline to 3.63 × 10⁻¹³.
  The age-32 sidecar added beside `default` later does not describe its existing export.
- `S03R1/age-30`, `age-34`, `age-50`: the respective effective ages, no Hb filters. Hb and
  filtered Hb are identical after baseline and match to 7.11 × 10⁻¹⁵. Controlled differences
  agree with independently computed age-dependent DPF conversion to 8.89 × 10⁻¹⁵.
- All ten NTCs were also checked with an independent two-wavelength linear solve and FIR
  reconstruction. Regression tolerance per species: `1e-8 + 1e-5 * max(abs(export))` after
  baseline, without fitted gains or time shifts. Filtered pre-baseline display values are
  excluded; our per-sample prefix remains zero. This validates Hb processing, not TS's GLM
  statistics or AR orders. Diagnostic script and report: `outputs/m10-4-export-audit/`.

**Age loading in TS 2.2.2** (user-supplied code tracing, corroborated by the controlled S03
exports; not a claim from the TS user guide): the `.nirs` loader reads the adjacent
`<stem>_description.json`, a top-level object with a string age, e.g. `{"age": "32"}`. A JSON
number is not accepted by that reader; `.inf` belongs to the legacy wavelength-file loader.
Reload the `.nirs` after editing the sidecar, then start the run; the MBLL operator uses the
loaded age at run start. The exports confirm effective ages, but do not by themselves prove
the parser, reload behavior or a universal missing-sidecar default. Use explicit workbook
ages for our published-dataset tests and batch, independently of TS's loader defaults.

**How TS processes:**

- One new sample at a time, all channels; history is never filtered again.
- Sample 0 is the first one after a run reset; the per-sample methods number the pushed samples
  the same way.
- The input is the raw intensity. TS's raw-wavelength preprocessing (linear detrend, moving
  average) changes only the raw display, never what Beer–Lambert reads (code reading,
  corroborated by the `none-with-raw` export check above for processed Hb).
- No handling of saturated or missing samples.
- **Sample rate:** TS uses its saved "SamplingRate" setting, a float32, not the file's rate:
  10.172772 (10.172772407531738) in every export, where the file says 10.172526 (the `.sri` shows
  10.1728). Butterworth pins the value: each neighbouring float32 is off by 1.9 × 10⁻⁷. The
  per-sample methods take it from the session setting `processing_sample_rate_hz`.
- **Baseline:** samples `[trunc(start · rate), qRound(end · rate))`; for 0–20 s that is 0–202.
  Sample 203 is the first TS processes, and every output before it is 0 (deliberate, so the
  per-sample methods output 0, not NaN; causality rule 4). The sample that completes the baseline is
  still 0.

**Optical density:** `v = max(I + DBL_EPSILON, 1e-6)`; `I0 = Σ v / max(end − begin, 1)` over the
baseline's samples; `ΔA = −log10(v / I0)`.

**Beer–Lambert:**

- Gratzer's table, Prahl's compilation (https://omlc.org/spectra/hemoglobin/summary.html), which
  TS holds in 1 nm steps. We store the 2 nm table verbatim (`processing/gratzer.tsv`); an odd
  wavelength is the mean of its neighbours (assumed; TS's 455 nm HbO, 51524, equals it). A
  wavelength is looked up as a whole number of nm.
- Per pair: `M[λ, species] = ((ε' / 10) · DPF(λ)) · L` with `ε' = (ε · 2.303) / 1000`; the
  operator is the SVD pseudo-inverse of `M` without a threshold.
- `DPF(λ) = (((A^0.8493 · 0.05624 + 223.3) − λ³ · 5.723e−7) + λ · λ · 0.001245) − λ · 0.9025`, `A`
  the participant's age in whole years. Our unset setting maps to 0; an effective age supplied
  by TS's file loader may differ (see age-loading evidence above).
- `L = float32(3-D distance in mm) / 10` when TS plays back a file with positions; live, every
  pair is 3.0 cm (`distance_source`).
- `[vA, vB] = pinv(M) · ΔA`; the outputs are `s · vA`, `s · vB` and `s · (vA + vB)`, `s` the
  "Scale factor" (float32, default 200), applied before the filters.
- Ours matches `_TSI.ntc` to 5.3 × 10⁻¹⁵ (values up to 9.3).

**Filter bank:** after the baseline, per sample, in a fixed order: Hb linear detrend, moving
average, EMA, Butterworth, then RBJ biquad, Chebyshev I, Chebyshev II, Elliptic, Bessel and
Legendre. Each family has low-pass and high-pass parts (Butterworth also band-pass), each on or
off with its own order and cutoff, and several families can be on. A family reads the previous
family's output (`ma_bw` matches the moving-average high-pass, then the Butterworth low-pass, to
1.0 × 10⁻¹³). HbO, HbR and HbT are separate series. TS's filtered exports hold display values
before sample 203; we don't reproduce those.

**Moving average:**

- Window length per part: `x = float32(fc) / float32(rate)`; `N = 1` if `x > 0.49`, else
  `N = trunc(sqrt(double(float32(x · x)) + 0.196196) / x + 0.5)`: 150 points at 0.03 Hz and 11 at
  0.4 Hz at TS's rate.
- A part is `order` causal boxcars of `N` points in series (sum / N), with zero history.
- `lp` is the low-pass boxcars of the input `x`; `m` the high-pass boxcars, also of `x`. The
  output is `(base + 10) − (m + 10)` with `base = lp` (or `x` without the low-pass); with the
  low-pass only, it is `lp`.
- Ours matches `ma-lp`, `ma-hp` and `default` to 1.2 × 10⁻¹⁴, 3.6 × 10⁻¹³ and 3.6 × 10⁻¹³.

**EMA:** `α = T / (1 / ((fc + fc) · π) + T)` with `T = 1 / rate` and `fc` the float32 cutoff,
clamped to [0, 1]. Each stage starts with `state = x` at its first sample after the baseline,
then `state = (1 − α) · state + α · x`; `order` stages in series. Wired as the moving average,
with offsets 100: `(base + 100) − (m + 100)`. Ours matches `ema-lp` to 4.9 × 10⁻¹⁵ and `ema-hp`
and `ema-lphp` to 2.8 × 10⁻¹².

**Butterworth:** a port of DSPFilters by Vinnie Falco (MIT,
https://github.com/vinniefalco/DSPFilters): analog poles `π/2 + (2i + 1)π / (2N)`, prewarped with
`tan(π fc)`; `setLayout` normalises the gain on stage 0; Direct Form II sections
`w = (x − a1·v1) − a2·v2`, `y = (b1·v1 + b0·w) + b2·v2`, with no anti-denormal term. Frequencies
are `cutoff / rate` in double; the parts run in series, low-pass, then high-pass, then band-pass.
Ours matches `bw-lp`, `bw-lp3`, `bw-hp` and `bw-lphp` to 2.4 × 10⁻¹⁴, 2.1 × 10⁻¹⁴, 3.5 × 10⁻¹¹ and
5.2 × 10⁻¹¹ with either method, and `ma_bw` to 1.2 × 10⁻¹³.

- The port was checked against the DSPFilters sources (2026-10-30). It equals scipy's bilinear
  `butter` for the low-pass, the band-pass and an even-order high-pass.
- **An odd-order high-pass is sign-inverted.** DSPFilters' `setOnePole` writes the one-pole
  section's numerator as `−zero + z⁻¹`, so the high-pass zero at +1 gives `−(1 − z⁻¹)`, and the
  gain normalisation fixes only the magnitude. No export has an odd-order high-pass; the user
  chose to port it as is (2026-10-30), listed as assumed in both methods.
- **TS's band-pass is a bug.** Section 0 is the first pole pair with low-pass zeros, `b = k · (1, 2,
  1)`, `k` from the correct two-section cascade (9.533041 × 10⁻⁸ for `bw-bp`); section 1 writes its
  pole pair into the numerator too (`b = a`), so it cancels itself. Our `ts_implementation` leaves
  that section out: the output is the same up to rounding, whatever its values. It matches
  `bw-bp` to 3.3 × 10⁻⁸ (values up to 0.94; poles within 3 × 10⁻⁴ of the unit circle amplify
  rounding). For an order other than 2 the second section of each pole pair is left out the same
  way, and an odd order's last section is DSPFilters' (assumed). The user wants both: method
  `ts_implementation` is TS's form, `dspfilters` DSPFilters' full band-pass.
- A cutoff or band-pass centre at or above half the processing rate makes the stage unavailable.

**Hb linear detrend** (TS's "Enable linear detrending for HbO/Hb data"): one fit per
channel and series, first in the bank; `x` is the sample number from the run's start, `y` the
current value; the fit is fed, then `y − line(x)` is output for the current sample only; the first
output is 0. TS's own fit is a float32 online update that isn't least squares, and the quoted
update doesn't reproduce `dt` or `dt-ma`. By the user's bug decision ours is the exact causal
least-squares fit, with TS's structure (listed as assumed): running sums of `x`, `y`, `x²` and
`x · y` per column, with `x` counted from the first sample after the baseline. It is
`unverified`, checked by unit tests only.

**SVM** (M11, M12): TS's SVM (LIBSVM) reads per-sample rows built after the baseline: a linear
term, cosine terms, a channel average, the selected channels' values and a constant; masked
channels are left out.

**From the S02R1 TSI log:** linear and high-pass confounds; serial correlation on; GLM high-pass
for an expected run length of 600 with cutoff 0.006.

Still to ask the user (they can check TS); record each answer here:

| Question | Needed for |
|---|---|
| Where TS's "SamplingRate" setting (10.172772 here) comes from, and when it is written | Setting `processing_sample_rate_hz` for new data |
| GLM: HRF parameters, the high-pass confound, the serial-correlation method | Response (M12) |
| SVM: input features (single-trial betas?), window, normalisation, kernel and C, classes, training runs | TS comparison (M11) |
| Per-trial TS predictions for `ts_predictions.csv` | M11 |
| Aurora: channel names, montage, marker stream name, type and value format (first lab check) | LSL (M8) |

## Risks

- Only 3 trials per finger per run: 5-class results are noisy. Always report chance level, counts
  and the spread across subjects. A GRU will overfit at this size; compare it with LDA.
- **Subjects differ more than models.** M9's full run (last_run_held_out, 22 subjects): rest vs
  tapping balanced accuracy spans 0.51–0.91 across subjects for every model, an SD of about 0.12,
  while the model means lie within 0.03 of each other (SVM 0.705, LDA 0.729). Which finger spans
  0.03–0.64 (chance 0.20; means 0.27–0.32). Compare models by paired per-subject differences, not by
  their means.
- **Rest decay inflates tapping-vs-rest accuracy.** Every rest block follows a tapping block; in
  S01R1 (S2_D2) mean rest-trial HbO over 3–12 s is −0.20 µM, the previous block's decay. A
  tapping-vs-rest classifier partly learns "rising vs decaying". The prototype gave 0.82–0.86
  balanced accuracy across 22 subjects (last_run_held_out) and 0.23–0.27 for which finger (chance
  0.20); M9 gives 0.71–0.73 and 0.27–0.32 (the model means). Consider rest windows that start later,
  or a label scheme that accounts for it.
- LDA probabilities saturate at 0 and 1, so they read as overconfident.
- A model trained on one device or montage needs the same channel names on another; a mismatch
  blocks it.

## Later

- Quality's montage map and editable thresholds (including a decision on recomputing frozen flags).
- Quality flags from an earlier run.
- [Timestral](https://mistral.ai/news/timestral/) as another model kind behind the adapter (compare
  forecasts under each class), or as an artifact detector via forecast error. Exploratory.
