# Program specification

Current runtime behavior and guarantees. Read the [overview](overview.md) for the workflow,
[decisions](decisions.md) for rationale, [methods](methods.md) for numerical rules,
[formats](formats.md) for saved contracts, and [UI guide](ui.md) for presentation.
Training and batch execution are [development tools](../development/tools.md).
Response is a placeholder: its GLM and event average are [planned](../development/plans/response.md).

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

## Time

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

## Input and buffering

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

## History

- The full raw history is kept (about 11 MB per hour for 96 channels at 3.91 Hz), so any setting
  change can be recomputed. Processed outputs of the view pipeline are kept the same way.
- Histories are append-only: rows below the published length are never written again; a recompute
  builds new arrays. This makes snapshots cheap and safe to read from the GUI thread (they hold
  views, not copies).

## Processing and quality

The [method specification](methods.md) defines pipeline taps, stages, presets, frequency
responses, raw-signal quality metrics and frozen flags.

## Session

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

## Classification

**Task and classes.** A task names classes, each a list of protocol labels or groups, e.g.
rest vs tapping = {rest: [rest], tapping: [tapping]}. Training resolves them to trigger values
through the protocol. The bundle stores both names and values.

**Windows** (one function for training, batch and live):

- Window ends lie on a grid `e_k = first_end + k·S`, where `b` is the baseline end, `W` the
  window length, `S` the step and `D` the label delay. The label times `e − D` sit half a step off
  the baseline end: `first_end = b + D + (k₀ + ½)·S`, the first such end with `e ≥ b + W`
  (`k₀ = ⌈(W − D)/S − ½⌉`). For W 10 s, S 1 s, D 5 s that is `b + 10.5 s`.
- Why: for protocols with triggers on whole steps after the baseline, the half-step offset
  separates label times from trigger boundaries and avoids labels depending on sample snapping.
  The [label-spacing investigation](../development/experiments/reference-run.md#label-spacing)
  records the measured margins and the older grid's effect on the reference dataset.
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
gives NaN for that channel; a window with fewer than 2 samples gives a NaN row. Planned feature
extensions are tracked in the [roadmap](../development/roadmap.md).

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

- The seed is a bundle setting. Training needs every class in its windows; the probability
  columns are the classes in task order.
- `svm`: sklearn 1.9 deprecates `SVC(probability=True)`; the calibrated wrapper is its
  replacement (Platt scaling over 5 stratified folds, then one SVC on all the data).
- `xgboost` is imported only when a model of that kind is made. It runs on one thread, which
  keeps it deterministic and keeps it from starting a thread pool next to the session.

**Bundle:** the on-disk contract, keys and loading rules are in [formats](formats.md#bundle).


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

## Recording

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
