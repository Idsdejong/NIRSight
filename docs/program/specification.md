# Program specification

Current runtime behavior and guarantees. Read the [overview](overview.md) for the workflow,
[decisions](decisions.md) for rationale, [methods](methods.md) for numerical rules,
[formats](formats.md) for saved contracts, and [UI guide](ui.md) for presentation.
Training and batch execution are not part of the program ([development tools](../development/tools.md)).
Response shows event averages, the GLM's statistic on a montage map and in a channel table, and
its contrasts; the engine fits the GLM on all data so far (the fit at *t* uses data up to *t*)
([design](../development/plans/response.md)).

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
   settings from the start would have produced. A marker-map change only relabels.
6. **Issued predictions** are logged with their settings and never revised.

## Time

- The session time axis is seconds since the session's first sample.
- Recordings, sources and chunks keep the source's own clock (file time, or LSL time). The session
  subtracts its first sample's time, the same way for files and LSL.
- Markers are placed on that axis by timestamp. A marker that arrives late is inserted in time
  order (rule 5).
- Markers that arrive before the first sample wait for it, then go on the axis like the rest (at a
  negative time if they are older).
- Intervals are half-open, `start <= t < end`: history slices, marker blocks, the baseline window
  and classifier windows.
- Both LSL inlets use only mne-lsl's `clocksync` flag, since markers may come from another
  computer. No dejitter or monotonic timestamp smoothing: real gaps remain visible. A sample
  whose timestamp does not increase is dropped with a logged warning; the session continues.
- Recorded SNIRF times are the session-axis float64 values, starting at 0.0 s. Replay therefore
  reproduces the exact times rather than subtracting a large LSL origin a second time.

## Input and buffering

- `Source` gives non-blocking `poll() -> Chunk` (samples and markers since the last call) and
  `info` (name, kind, channels, rate, montage if known, marker stream if any, length for files,
  and the participant's age if known). Positions and age are facts of the recording, not settings:
  a file source takes both from its dataset's BIDS files (M13.11).
- A `Chunk` holds sample times `(n,)`, values `(n, channels)`, marker times and str values `(m,)`,
  and its arrival time. Its arrays are read-only or must be treated as such.
- A feed (`ChunkFeed`) hands chunks to the session with `drain()` and stamps each with its arrival
  time on the feed's clock.
  - `SourceReader` polls a source in its own thread into an unbounded queue. It owns the source
    and closes it. A poll and queuing its chunk happen under one lock, so a status read after a
    poll shows that poll's chunk.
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
    Where the description's `desc/channels` gives a channel Aurora's way (label `1-1:1`,
    source-detector:channel, with type `nirs_raw` and a `wavelength`, or type `nirs_hbo`/`nirs_hbr`),
    its name is built from that: `S1_D1 760`, `S1_D1 hbo`. A pair is `S1_D1`, `S1-D1` or `S1 - D1`, and a colon may separate the wavelength
    (`S1-D1:760`). When some columns but not all are raw wavelength channels, only those are read,
    renamed `S1_D1 760`, and the others (Aurora's frame counter, HbO and HbR) are counted as
    ignored; otherwise every column is read as named. Unparsed names give raw data only; no
    guesses from column positions.
  - Same-host marker selection considers every irregular single-channel stream (never Aurora's
    two-column trigger echo, whose markers would all be dropped), prefers type Markers, then name.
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

`Session(feed, settings, transport=, link=, capture=, clock=)` is the engine. It has no threads:
`step(commands)` runs on the `SessionRunner` thread (tests and batch call it directly), and
`snapshot()` publishes the result. It owns the feed and the capture and closes them; `close()` is
safe to call again. `clock` (default `time.monotonic`) is the feed's
clock, which stamps each chunk's arrival; the model's issued times and lag are on it.

- **Step order:** apply the commands; drain the feed; receive at most `MAX_STEP_SECONDS` (30 s)
  of the drained chunks onto the session axis (raw history, markers), always at least one chunk,
  the rest waiting for the next step; write the step's new raw rows and markers to the capture (a
  live session); read the replay's progress and then the feed status, which the step's snapshot
  shows, so a seek that is over with no backlog has every sample up to its position processed;
  resolve the baseline window; then either rebuild (the
  window changed) or push the step's new raw rows to the view pipeline and the quality tracker;
  update the model slot (checks, channel use, build or push the LiveModel on the view's tap); post
  the step's events
  as messages.
- **Invariant:** after every step each processed tap equals the view preset's pipeline, built with
  the current window, over the whole raw history (rule 5). The window is resolved again every step,
  so a late marker, a marker-map change under the baseline-markers rule, a rule change and the first sample
  under `FirstSeconds` are one code path.

  | Change | Rebuilds |
  |---|---|
  | Baseline window (late marker, rule, marker map under the baseline-markers rule) | view pipeline and quality tracker |
  | View preset | view pipeline, and with it the model's input; the frozen flags stay (quality uses raw intensities) |
  | Marker map, window unchanged | nothing: relabels and rescores only |
  | Processing sample rate | view pipeline, and with it the model's input; quality stays frozen |

- **Settings:** one frozen `SessionSettings` (the marker map, baseline rule, view preset,
  thresholds, processing sample rate). Commands replace it; the snapshot carries it; the app saves
  it in the dataset's `nirsight.json` (M13.11). The pipeline context takes the montage and the age
  (whole years) from `SourceInfo` and the processing sample rate (Hz) from the settings; an
  unknown age makes Beer–Lambert's TS implementation unavailable, and an unset rate means the
  source's.
- **Bounded steps:** a large backlog (a seek) is processed over several short steps, so
  snapshots keep coming and commands apply between them; chunk invariance makes the result equal.
  `behind` is True while drained chunks wait. The feed status counts them in `queue_length`, and
  `exhausted` only once none wait, so `finished` still means every chunk was processed.
- **Commands:** `SetMarkers(markers)` ("Marker map: 8 value(s) mapped"), `SetBaselineRule`,
  `SetViewPreset`, `Pause`, `Resume`, `SetSpeed`,
  `Seek(position_seconds)`, `LoadModel(path)`, `StopModel()`, `SetPredictAlways(always)` ("Model
  predicts every window") and `SetProcessingSampleRate(rate_hz)`, `SetResponse(settings)` (the Response GLM) and
  `SetPositions(montage)`. The rate command recomputes the view ("Processing
  sample rate 4.5 Hz; recomputed N samples"), and the model is checked and rebuilt with it.
  `SetPositions` replaces the source's positions (`snapshot.source.montage`), recomputes the view
  and refits the GLM ("Positions of 48 pairs; recomputed N samples"), also during a capture, whose
  SNIRF probe it updates; positions that miss a pair of the source give a warning and change
  nothing. Pause,
  speed and seek reach the
  `FileSource` passed as `transport`; a seek posts "Seek to 215.0 s: every sample up to it is
  processed", or a warning when the replay is already past it. A command the session can't carry out never raises; it becomes a warning or an
  error message: a preset with placeholder methods (nothing changes), a transport command without
  a file replay, a model that can't be loaded (the current model stays), a stop without a model.
- **Snapshot:** the source info, the settings, the stream status, the
  baseline status (window, complete), read-only views of each available tap's history, the
  unavailable taps with their reason, the raw markers, quality (frozen flags, "now", why unavailable),
  the model (None without one), `recording` (active progress or last error, otherwise None),
  and the newest 100 messages. RecordingStatus holds root, folder, seconds, samples, markers, error. It holds views and frozen objects, never engine objects. `app/` may
  import only `core` and `session`, so `session.snapshot` re-exports every other type it uses.
- **Run states:** `failed` (the feed reports an error), `finished` (the source is exhausted and
  every chunk processed), `seeking` (a file replay catching up to a later position), `paused` (a
  paused file replay), `waiting` (no sample yet), `stalled` (no chunk for 5 s after the first
  sample), `running`;
  checked in that order.
- **Model:** `LoadModel` loads the `.json` file and its `.joblib` on the session thread; the new model slot replaces any
  earlier one and starts a new prediction log. The model classifies the view pipeline's tap, so the
  slot follows the view: it runs the checks on load, when the rule changes and when the view is
  recomputed (window, view preset, positions, processing rate), gives the bad pairs to the
  LiveModel when the flags freeze, and builds the LiveModel from the tap's history when it starts,
  when the view is recomputed and when it is unblocked; otherwise it pushes the step's new rows. `StopModel` stops predicting for good; the
  predictions and scores stay.
  - States, checked in this order: `stopped`; `blocked` (a failed check); `waiting for the
    baseline` (predictions began, then the baseline window became
    unknown, e.g. the baseline marker unmapped under the baseline-markers rule: nothing is predicted until
    it resolves, and the earlier predictions and scores stay); `warming up` (no prediction yet);
    `running`.
  - `snapshot.model` (`ModelStatus`): the `ModelInfo` and its path, the state and why it is
    blocked (`Processing: No optode positions, so no Hb: …`), the checks, the channel
    use, the first end (`WindowSpec.first_end(b)`, None until the window is known), read-only views of every
    prediction, the newest prediction (class, probability, held since, lag), the expected class
    at the newest end (with the raw marker in force there), why scoring is off (`No markers:
    scoring off`; `No marker name matches the model's labels (rest, tapping): scoring off; map the
    marker values in Session`), the scores and the behaviour. Scores are cached until the log, the
    markers or the marker map change, so a snapshot every 50 ms doesn't recompute them.
- **StreamStatus:** includes idle_seconds (clock minus newest non-empty chunk arrival, None before
  the first sample) and clock_offset_seconds (None until the reader has an estimate), alongside the received
  rate, gaps, queue, backlog and file progress. A kept frozen Snapshot leaves analysis tabs still;
  acquisition, processing, recording, Session and the header keep receiving the latest state.
- **"Now" quality** is refreshed at most once per second of data: 60 s of metrics take about 11 ms,
  too much for every step at 10×.
- **Messages:** an event log, numbered from 1 and logged at their level: the baseline found,
  changed (with the samples recomputed) or lost; marker-map, rule and preset changes; refused
  commands; unavailable taps or quality; flags frozen ("Quality flags from the baseline: 47 good,
  1 check, 0 bad"); the source stopping with an error or finishing. For the model: `Model ⟨name⟩
  loaded: rest vs task, lda` (the class names, then the algorithm), `Could not load model
  ⟨path⟩: …`, `Model blocked: ⟨check⟩: ⟨text⟩` (when a check newly fails), `Model checks pass`
  (first time and after a block), `Model check ⟨check⟩: ⟨text⟩` (a new warning), `Model fills bad
  channels from training statistics: S2_D2`, `First prediction at 30.5 s`, `Model waits for the
  baseline; no predictions until it is found`, `Model stopped`, `No model to stop`.
- **Runner:** `SessionRunner` drains the submitted commands, steps, takes a snapshot and publishes
  it as `latest` (with a sequence number), then waits 0.05 s, or not at all while the session is
  behind. It keeps stepping after the source finishes, so settings can still change. An
  exception ends the thread, closes the session (the reader and any capture, keeping their files)
  and goes to `error`; `stop()` closes it again harmlessly.
- **Factory** (`session/factory.py`): `app/` can't import formats or sources, so it describes a
  source as `FileSpec(path, speed, start_seconds=0.0, paused=False)` or
  `LslSpec(stream, markers, recording, age=None)`, and calls
  `open_session(spec, settings, model=)`. A `FileSpec` is a recording in a BIDS dataset: it is
  read with `read_bids_recording` (samples from the SNIRF; markers, positions and age from the
  BIDS files, which are written first when missing); a file in no dataset raises `ValueError`.
  Tests and tools replay a `Recording` directly with `file_session`. Then it wires `FileSource` →
  `SourceReader` (started) → `Session` (with the source as transport) → `SessionRunner` (not
  started), and submits `LoadModel` before the first step, so even a max-speed replay runs the
  model from the first sample. Before the reader starts, the source is paused when `paused` and
  seeks to `start_seconds` when > 0, so even at max speed nothing past the start comes out early;
  this is how the app seeks back. A missing file raises `FileNotFoundError` naming it; the reader's
  `OSError` or `ValueError` passes through. `replay_headless.py` and the app both use it.
  An `LslSpec` is always captured as `recording`, a new recording's path in a dataset
  (`open_capture`): an existing recording or capture raises `FileExistsError` before the stream
  is opened; positions come from the subject's optode files, else none (then `SetPositions`
  sets them once open); the age
  from the subject's `participants.tsv` row, else `age`; both go into the source's `SourceInfo`.
  Then the capture is created and LslSource's reader is wired into Session with `link=source`
  and `capture=`. A stream whose channels aren't named `S#_D# <nm>` fails here with the capture
  writer's error, and the stream is closed. Both specs expose `label` for opening errors.
- **Headless:** `replay_headless.py` prints new messages and `status_line(snapshot)` once per
  wall-clock second: `141.0 / 349.7 s · running · backlog 0.0 s · baseline 0.0–20.0 s · 47 good,
  1 check, 0 bad · marker 2 · rest at 140.0 s`. It opens `DATASET`/`RECORDING` with the
  dataset's `nirsight.json`. With a model (the config's, loaded before the first step) the model's
  parts follow:

  | Model | Parts |
  |---|---|
  | blocked | `model blocked: ⟨reason⟩` |
  | warming up | `warming up, first prediction at 30.5 s` (after the time trained on, on a recording the model was trained on), or `warming up, waiting for the baseline` |
  | waiting for the baseline | `waiting for the baseline · last tapping P 0.92 at 214.5 s`, then the scores |
  | running, stopped | `tapping P 0.92 since 213.5 s` (stopped: `stopped` first) |
  | with scores | `bal. acc 0.78 (chance 0.50, 18 trials) · 16 of 18 blocks` (`–` for NaN) |
  | scoring off | `rest 52 %, tapping 48 % · 3.1 switches/min` |

## Classification

**Classes.** A model's `Classes` list, per class in probability-column order, the marker names
it accepts, e.g. rest vs tapping = {rest: [rest], tapping: [thumb, index, middle, ring, little]}.
The grouping belongs to the model, not the dataset. Markers are translated with the session's
marker map before they are compared; a name in no class (`initial rest`) is left out of training
and scoring. A label is in one class at most.

**Blocks.** One rule (`core/events.blocks`): a marker's block runs from its time to the next
strictly later marker of any value; markers at the same time share that end; the last block runs
to the given end (the newest sample for shading), or stays open (scoring). No duration is ever
read.

**Windows** (one function for training, batch and live):

- Window ends lie on a grid `e_k = first_end + k·S`, where `b` is the baseline end, `W` the
  window length, `S` the step and `D` the label delay. The label times `e − D` sit half a step off
  the baseline end: `first_end = b + D + (k₀ + ½)·S`, the first such end with `e ≥ b + W`
  (`k₀ = ⌈(W − D)/S − ½⌉`). For W 10 s, S 1 s, D 0 s that is `b + 10.5 s`.
- Why: for experiments with markers on whole steps after the baseline, the half-step offset
  separates label times from marker boundaries and avoids labels depending on sample snapping.
  The [label-spacing investigation](../development/experiments/reference-run.md#label-spacing)
  records the measured margins and the older grid's effect on the reference dataset.
  `label_margins(markers, ends, D)` measures this for other data.
- Every path computes end *k* as `first_end + k * S` (`WindowSpec.first_end`), never as a running
  sum, so the floats are identical.
- The window for end `e` holds the samples with `e − W ≤ t < e`. It is complete once a processed
  sample with `t ≥ e` exists; the prediction is issued then.
- `WindowSpec(window_seconds=10, step_seconds=1, delay_seconds=0)` holds W, S and D.
- The label at time `u` is the name of the latest marker with time ≤ `u` (none before the first
  marker). A training window's label is the label at `e − D`, `D` being the label delay. `D` decides
  what a model learns and where the grid lies.
- Windows whose label is in none of the classes are not used for training. For a finger model that
  means rest windows.

**Features.** Registry of per-window functions, one value per channel: mean, slope (µM/s, least
squares over the window), peak (the largest value), minimum (the smallest), variance (ddof 0),
skewness and excess kurtosis (ddof 0, as `scipy.stats`; NaN for a constant channel), and the
k-segment means: the mean over each of k equal parts of the window's samples, for k = 2, 3, 5 and
10 (`mean_segment_1_of_5` to `mean_segment_5_of_5`). Neighbouring segments share the samples at
their boundary when the count doesn't divide by k, so none is empty. The thirds keep their first
names (`mean_first_third`, `mean_middle_third`, `mean_last_third`) and equal the 3-segment means.
NaN in the samples a feature reads gives NaN for that channel; a window with fewer than 2 samples
gives a NaN row. Planned feature extensions are tracked in the
[roadmap](../development/roadmap.md).

- **Model input** (`FeatureInput`): a tap (`filtered` by default), its channels by name
  (`S1_D1 hbo`) and the features per channel. Feature names are channel-major:
  `S1_D1 hbo mean`, `S1_D1 hbo slope`, `S1_D1 hbr mean`, …
- **Window cutter.** One class serves training and live: it takes the rows of the model's tap,
  keeps the input channels' columns for the windows still to come, and returns the ends each
  chunk completes with their features, on the grid from the baseline window's end. Training
  pushes each run's tap in one chunk, the live model the session's view tap step by step; rule 1
  makes the numbers equal exactly. Features are computed on C-ordered arrays, since numpy's column sums round
  differently in Fortran order.

**Models.** The program runs any fitted estimator whose `predict_proba` gives one column per
class, in the order of `classes`. It predicts one row at a time, so a window gets the same
probabilities in any batch, and it refuses features of the wrong count. The estimator is fitted
outside the program, by the [training tools](../development/tools.md#training-and-evaluation). Feature models should
start with `SimpleImputer(keep_empty_features=True)`, so a NaN feature (a bad channel) is filled
with the training mean. `algorithm` names the estimator for people only.

- **Steps the program ships** (`classify/steps.py`, `minirocket.py`, `riemann.py`), so a model
  that uses them loads in the app. Each reads the feature row as channels × the features per
  channel (channel-major, as `FeatureInput.names()`), which it is given as `features_per_channel`,
  and transforms each row alone.
  - `SpatialPCA(components, features_per_channel, fit_class)`: per feature, the first principal
    components across channels, fitted on the training windows of one class (rest), removed
    from each row (Zhang et al. 2005).
  - `MiniRocket(features_per_channel, n_features, max_dilations_per_kernel, random_state)`: the
    multivariate MiniRocket's PPV features of each channel's series, such as its segment means
    (Dempster, Schmidt & Webb 2021; at least 9 values per channel).
  - `TangentSpaceFeatures(features_per_channel, blocks, shrinkage)`: per block of channels (HbO,
    HbR), the window's shrunk channel covariance in the tangent space at the training mean
    (Barachant et al. 2012). It needs `pyriemann`, the `riemann` extra.

**Model files:** the on-disk contract, keys and loading rules are in [formats](formats.md#model).


**Checks when a model is loaded**, when the baseline rule changes and when the view is
recomputed. Each check passes, warns or fails. A failure blocks the model, so it never predicts,
and says why. A warning doesn't block: the model classifies the session's signal, and a setting
that shapes it differently from training is the user's choice. The checks come in this order:

| Check | Passes when | Passed | Otherwise |
|---|---|---|---|
| Channels | Every pair the model reads exists in the source with every training wavelength | `48 of 48 matched` | fails: `47 of 48 matched; missing S3_D3` (at most 5 named, then `and N more`) |
| Wavelengths | Same set as in training | `760, 850 nm, as trained` | fails: `760 nm; trained with 760, 850 nm` |
| Rate | Within 1 % of the training rate | `3.91 Hz, as trained` | fails: `7.81 Hz; trained at 3.91 Hz (more than 1 % apart)` |
| Baseline rule | Same rule as in training (same N for first N s) | `baseline markers, as trained` | warns: `first 30 s; trained with baseline markers` |
| Preset | The view preset has the stages of the model's preset (names aren't compared) | `Reference, as trained` | warns: `Mine is shown; trained with Reference` |
| Processing rate | The same processing sample rate setting as in training | `the source rate, as trained` | warns: `4.5 Hz; trained at the source rate` |
| Training data | The model wasn't trained on this recording, or a window fits after the span it was trained on | `not trained on this recording`, or `trained on 35.5–250.0 s; predicts after it` | fails: `trained on all of sport2 sub-Sub5 task-Motor run-01, 35.5–541.2 s` |
| Processing | The view pipeline has the model's tap, with every channel the model reads (Hb needs positions) | `filtered tap available` | fails: the pipeline's reason, or `the filtered tap lacks S1_D1 hbo` |

Not blocking: channels used by the model that were flagged **bad** at baseline are set to NaN and
filled by the imputer ("weakens the result"); **check** channels are kept; both are listed. The
flags freeze at the first sample with `t ≥ b`, and the first prediction needs a sample with
`t ≥ first_end ≥ b + W`, so the bad pairs are known before any prediction, whatever the chunking.

**Live model.** A `LiveModel` holds the model and a window cutter. It has no pipeline of its own:
it classifies the rows of the view pipeline's tap, so what is shown is what is classified. It
issues a prediction per grid end and
appends it (end time, probabilities, issued time on the session clock, lag) to a prediction log,
which is never revised (rule 6).

- **Only during trials, with markers.** When the session has a marker source (a marker stream, or
  a file with markers), the model predicts only on the ends where the marker in force, translated
  by the marker map, has a name in one of its classes (`windows.in_trial`): the windows it was
  trained on. Between trials, before the first trial and in a rest in no class, it issues nothing
  and the model's state is "between trials". A window still holds the W s before its end, so one
  early in a trial reads some time before the onset, as in training. Without a marker source it
  predicts on every end. The map in force when a window completes decides, so a map change applies
  to later windows only ([decision](decisions.md#predictions-only-during-trials-2026-11-17)).
  `SetPredictAlways(True)` (Classify's "Predict: Always") predicts on every end anyway, for a live
  test without an experiment; it applies to later windows and to models loaded later in the
  session, and scoring still counts trials only.

- **Trained time is never tested.** A file replay knows its recording by the dataset's folder
  name and the file's BIDS entities (`recording_ref`); a stream has none. On a recording the
  model was trained on, the live model issues only ends `e ≥ until + W` (the trained span's end
  plus the window length), so no window holds a trained sample; the span is in the model file
  ([formats](formats.md#model)). Blocks before the first prediction have no predictions and are
  not scored.
- The log belongs to the session's model slot and survives rebuilds. A rebuild (the view
  recomputed, the model unblocked) pushes the tap's history again but issues only ends after the
  log's last end, and none before the held-out time, so after a view-preset change the
  predictions continue on the new signal.
- Lag is the time from the arrival of the sample that completed the window (the first sample with
  `t ≥ e`) to the prediction, on the session clock. Training and batch have no arrival times, so
  their lag is NaN.
- A model predicts one window at a time, since BLAS rounds a batch of rows differently from single
  rows; so a window's probabilities don't depend on the chunking.

**Warm-up.** No prediction until the baseline is complete and the first window is full (and, with
markers, a trial has begun): the first prediction is at the first grid end (30.5 s for a 20 s baseline, a 10 s window, a 1 s step and a
5 s delay). On a recording the model was trained on, it is the first grid end at or after the
trained span's end + W (260.5 s for a span ending at 250 s). The snapshot has both: the first grid
end (`first_end_seconds`, the grid's anchor) and the first prediction
(`first_prediction_seconds`), which the warm-up texts show.

**Scoring** (pure functions of the predictions, the translated markers and the classes; nothing
is stored, so a marker-map change rescores without reprocessing). The session translates the
markers with its marker map and scores whenever some name is a class label, whatever the source;
without markers, or when no name matches, scoring is off and says why.

Grading is trial-locked from the onset, in the app and in the experiment tools alike
([decision](decisions.md#grading-2026-11-04)).

- **Trials** (`score_trials`): every marker whose name is in a class is a trial; it ends at the
  next strictly later marker of any name. At `t` s since its onset (−5 … 15 s in 1 s steps) it
  takes the latest prediction with end `≤ onset + t`, which is what a live user had at that moment.
  A trial counts at `t` only with a prediction issued during it (`onset ≤ end < next onset`) and
  for `t` up to its length rounded to whole seconds (markers snap to samples: a 10 s block lasts
  9.97–10.23 s at 3.91 Hz), so nothing before the onset or after the trial is scored. A running
  trial counts up to the log's newest end; a completed one's predictions are final, so it counts
  past it too. So the number of trials per `t` can differ: a trial near the first prediction or
  at the end of the log counts at some times only. Per `t`: the balanced accuracy (mean recall over
  the classes with a trial at that `t`; NaN without one), the recall per class and the number of
  trials. This is one definition for the app and the experiment tools
  ([development tools](../development/tools.md#experiments)). The paper's pre-onset control is
  offline only (`within_trial=False`): any latest prediction, from −5 s and past the trial, over
  predictions on every window.
- **The objective** (`selection_objective`): the mean of that balanced accuracy over t = 1–10 s, both
  included; NaN while a time in it has no trial. It is the app's balanced accuracy, and what
  experiments select by. Chance is 1 / number of classes.
- **Confusion** (`trial_confusion`): the same trial-locked predictions pooled over t = 1–10 s, with
  rows expected, and the recall per class (NaN for a class without a count). A trial adds one count
  per time it counts at.
- **Expected class** at end `e`: the class whose labels contain the name of the marker in force at
  `e`, for the strip and the Now card (`BlockScores.expected_at`). If none, there is no expected
  class there.
- **Blocks:** every marker whose name is in a class starts a block (the block rule above). Its
  ends are `onset ≤ e < next onset`. It is complete once the newest end is `≥ next onset`; a running
  block isn't counted. A completed block without a prediction (it ended before the first
  prediction, or while the model didn't predict) is left out: there is nothing to score. Its
  predicted class is the class with the highest mean probability over those ends (lowest index on
  ties); it is right when that is the expected class (for two classes: mean P(expected) > 0.5).
- **Switched after:** the first block end `e_i` where the predicted class is the expected class at
  `e_i` and at the next end `e_{i+1}` (which may lie past the block); the value is `e_i − onset`.
  The search starts at the onset itself.
  - "already ⟨class⟩" when the switch is found at the block's first end and the prediction at the
    last end before the onset was already the expected class, in the block right before (not in
    an earlier trial across a rest without predictions).
  - "never" when the block is complete and no such end exists; "pending" while it may still come.
  - The median switch delay uses the numeric values of completed blocks only.

**Without markers** there is no ground truth, so Classify shows how the prediction behaves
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

### Robotic hand

While a model runs with "Predict: Always" (`SetPredictAlways(True)`), the app orders the
robotic hand (`fnirs_bci`, a Hiwonder uHand UNO on USB) from every new prediction
(`app/hand.py`). With "During trials", or with no running model, the hand is released and opens.

- **What moves.** The predicted class's fingers (`fnirs_bci.fingers_for`): the finger its name
  is (`index`; `little` and `small` are the pinky); otherwise the fingers among its labels
  (`tapping ← thumb, index, middle, ring, little` is all five); otherwise none, and the hand
  opens (`rest`). The app passes the class's name and labels only, so it stays data-agnostic.
- **How.** The fingers tap together, bent to 40° and extended (180°) every 0.5 s, for as long as
  the class is predicted. Each prediction holds for 3 model steps (at least 3 s): when the
  predictions stop (a paused replay, a stopped model) the hold runs out and the fingers open.
- **No hand, no effect.** The follower connects on the first order (the one Arduino UNO port,
  found by its USB vendor id or name), and, while ordered, tries again every 5 s when none is
  found or the connection is lost. The message bar says "Robotic hand connected on COM9" and, when
  the board drops off, "Robotic hand on COM9 lost: …; reconnecting"; a hand never found says
  nothing. When the app quits, it opens the hand and releases the port.
- The board runs `uhand_s.ino` (one `servo:angle` line per command at 9600 baud, an `OK` reply;
  servo 1–5 the thumb to the pinky, 6 the wrist). The serial I/O runs on the follower's own
  thread, so it never stalls the GUI or the session.

## Capture

A live stream is always captured into a dataset (M13.13); there is no connected-but-not-capturing
state and no backfill.

- `Capture(path, info, subject, now=)` (`session/capture.py`) owns a `SnirfWriter` at
  `capture_path(recording)` = `sourcedata/nirsight/<recording name>`, which must not exist, with
  the source's channels, rate and positions (mm), SubjectID the subject label and the measurement
  date and time from `now`. It imports no session code; Session owns it.
- Each step writes the new raw rows and the markers `Intake.receive` returned (markers that came
  before the first sample included, once it comes), all float64 on the session axis (first
  sample 0.0 s). One stim group per distinct marker value is named by the value, rows
  `(onset, 0, 1)`, so the condition rule reads each value back as itself (text markers included);
  late and duplicate markers are written as they arrive. HDF5 is flushed every second of data and
  on close. `snapshot.capture` is a `CaptureStatus` (path, seconds, samples, markers).
- A write error propagates: the runner closes the session (reader and writer) and keeps the
  error; the partial file stays, readable, to be finalized or discarded.
- Stop: the app stops the runner, then `session.dataset.finish_capture(recording, age=,
  markers=)` runs `finalize_capture`, which writes `events.tsv` (`trial_type` from the marker
  map), the participant row and optode files when new, and moves the SNIRF into place last; on
  failure the capture stays and the call can be repeated. Discard: `discard_capture(recording)`
  deletes the capture, so the run stays free.
- A captured stream, finalized and replayed with the same settings and model, gives exactly equal
  raw samples, markers, taps and predictions. A synthetic test covers this with a scripted LSL
  feed, and an `lsl`-marked test with a real outlet (the S01R2 reference test is suspended until
  training returns). LSL marker times are preserved.

## Stimulus

The Experiment tab (M14) shows a run's cues and sends a trigger on every screen change; the run
design and its draw are in [formats](formats.md#file-formats) (`stimulus.json`).

- **The outlet** (`sources/trigger_outlet.py`): `TriggerOutlet(name)` is an LSL stream of type
  `Markers`, one int32 channel, irregular rate, source_id `nirsight-<name>`. `send(value)` pushes a
  value 1–255 stamped with `local_clock()` and returns that stamp. The recorder (Aurora's Trigger
  In) and the session can both read it; read as the session's marker stream, the capture holds
  the same markers at the program's push times, on the data's clock. Its `stream` is the
  `LslStream` discovery would list, so Connect reads it without a discovery.
- **One trigger stream** (`app/triggers.py`): the app holds at most one outlet, shared by the
  Session and Experiment tabs. The Experiment tab opens it under the dataset's `trigger_stream`
  once the dataset has run designs; Connect opens it too when the markers are the Experiment
  tab's triggers. Opening another name closes the old one first. Start is off while a capture
  runs whose marker stream is not this one.
- **Timing.** Onsets are counted from the run's start on the monotonic clock (Start, or the end of
  its countdown, before which nothing is sent or logged): step *i* is due at the sum of
  the steps before it. A 2 ms precise timer checks; each step due is shown (the text set and the
  screen painted at once) and then its value pushed, and the offset from Start is logged with the
  LSL stamp. A late check sends every step it missed, in order, so lateness never accumulates
  and every trigger goes out. The run ends after its last step's duration.
- **Ending.** A run completes, or is aborted by Esc (after a question), Stop, a failed send or the
  app quitting; the log says which and holds every trigger sent. The outlet closes when the app
  quits.
- The test trigger is off while a capture runs: an unmapped value would end the baseline.
