# fnirs_analyses: implementation plan

The order in which [spec.md](spec.md) gets built. Each task is sized for one Claude Code session
and one commit. Tick the box when a task is done; add a line under it if something was decided
or deferred.

**Priority:** live classification results first (M0–M6), then the other views, LSL and research
tooling. Every milestone ends with something you can run.

## How to work through this plan

1. Start a session with: *"Do task M1.2 from `src/fnirs_analyses/docs/plan.md`."* Claude Code reads
   [../CLAUDE.md](../CLAUDE.md) automatically once it opens a file in the package; the task names
   the spec sections to read.
2. For tasks that add or change an interface (marked **interface**), use plan mode first and agree
   on the signatures before code is written.
3. If a task needs Turbo-Satori behaviour that isn't in spec "Method rules", stop and ask the user
   rather than guess.
4. Done means the [definition of done](#definition-of-done) holds.

## Package layout (target)

```
src/fnirs_analyses/
  CLAUDE.md                    coding rules
  docs/                        spec.md, plan.md, ui.md
  core/                        types and bookkeeping; numpy only
    channels.py                  ChannelInfo, name parsing, pairs, measures, wavelengths, wavelength
                                 columns per pair
    history.py                   History: growable, append-only sample store; as_chunk, the shared
                                 chunk checks
    triggers.py                  Trigger, TriggerLog (time-ordered), label_at
    blocks.py                    Block, protocol_blocks: durations or the next later trigger
    json_files.py                format/version header, strict key and value checks, read/write JSON
    protocol.py                  Protocol, Role; load/save protocols/*.json
    baseline.py                  BaselineRule: FirstSeconds, ProtocolBaseline; resolve()
    montage.py                   Montage: positions, distances (mm); load/save montages/*.json
    recording.py                 Recording: a whole run in memory (what a file reader returns)
    provenance.py                file hashes, git commit
  formats/                     file formats; no other I/O
    conditions.py                trigger values from condition numbers and names (all formats)
    nirs.py                      read Homer .nirs
    snirf.py                     read SNIRF
    snirf_writer.py              incremental raw SNIRF writer
    ntc.py                       read Turbo-Satori's .ntc Hb exports (to compare with TS)
  sources/
    base.py                      Source protocol, Chunk, SourceInfo, ChunkFeed protocol
    file.py                      FileSource: paced replay, speed, pause, progress
    lsl.py                       LslSource, discover()
    reader.py                    SourceReader (thread + queue), SyncFeed (no thread, for tests/batch)
  processing/
    base.py                      Stage protocol, TapInfo, PipelineContext, StageUnavailable, units,
                                 domains, Method and Status
    params.py                    param() metadata, ParamSpec, params checks and strict JSON
    registry.py                  StageKind, STAGES: kinds, their domains and methods
    optical_density.py           standard OD
    beer_lambert.py              standard MBLL, extinction tables
    filters.py                   SosFilter, the standard Butterworth band-pass
    presets.py                   StageSettings, Preset (stage list, chain check), built-ins,
                                 presets/*.json
    preset_editing.py            pure preset edits for the Pipeline tab: insert, remove, move,
                                 enable, method, param, insertable kinds
    frequency_response.py        stage_gains, chain_gain: the filter stages' responses
    pipeline.py                  Pipeline: taps raw/od/hb/filtered
    per_sample.py                what the per-sample methods share (rate, gate, filtering after
                                 it; spec "Method rules"): optical_density_ts_implementation,
                                 beer_lambert_ts_implementation (+ gratzer.tsv), moving_average,
                                 exponential_moving_average, butterworth_dspfilters (a DSPFilters
                                 port), linear_detrend
  analysis/
    quality.py                   CV, SCI, cardiac share, thresholds, flags (pure)
    quality_tracker.py           QualityTracker, BaselineQuality
    response/                    later: hrf, design, glm, era
  classify/
    tasks.py                     Task, classes → protocol labels
    windows.py                   window grid, window slicing, labels at end − delay
    features.py                  FEATURES registry, FeatureInput, feature names, extraction
    feature_stream.py            the bundle's pipeline, the window grid and features, shared by
                                 training and live
    models.py                    MODEL_KINDS registry (sklearn pipelines; torch later)
    bundle.py                    BundleInfo, Bundle; save/load folder
    checks.py                    bundle checks against a session, channel use
    predictions.py               Predictions, PredictionLog
    scoring.py                   per-second and per-block scores, switch delay, behaviour
    live.py                      LiveModel
    runs.py                      PreparedRun: a recording on the session axis, its baseline
                                 and flags (shared by training and evaluation)
    training.py                  run features, fit a bundle, train a bundle from recordings
    evaluation.py                folds (EVALUATIONS: last_run_held_out), replay through LiveModel,
                                 per-run scores
  datasets/
    finger_tapping.py            run discovery, exceptions, label schemes
  session/
    intake.py                    session time axis, raw history, triggers, gaps
    view_pipeline.py             view pipeline and tap histories
    settings.py                  SessionSettings
    commands.py                  frozen command dataclasses (GUI → engine)
    snapshot.py                  frozen snapshot dataclasses (engine → GUI); re-exports for app/
    presets.py                   re-exports for app/: presets, the stage registry, preset
                                 editing and frequency responses
    session.py                   Session: one synchronous step()
    messages.py                  MessageLog
    stream_status.py             run state and stream status
    model_slot.py                bundle, checks, LiveModel and log in a session
    notes.py                     EventNotes: post changes once
    recording_slot.py            recorder lifecycle, history and append cursors
    status_line.py               one-line summary for headless runs
    pending.py                   drained chunks, received at most MAX_STEP_SECONDS per step
    runner.py                    SessionRunner: thread around a Session
    factory.py                   source specs and open_session: reader, session and runner wired
  recorder.py                  live recording (SNIRF + sidecars + predictions)
  batch/                       headless evaluation runs (no dataset knowledge: the launcher
                               passes runs and tasks)
    settings.py                  Candidate, BatchRun, BatchSettings
    inputs.py                    runs read and prepared once; settings.json's record
    runner.py                    run_batch: folds × candidates × seeds → output folder
    tables.py                    rows of features, folds, predictions and results; CSV writer
    summary.py                   summary.md from results rows
  app/                         Qt only here
    main.py                      MainWindow, snapshot timer, run_app
    theme.py                     tokens, QSS, data colors (pure, no Qt)
    selection.py                 SharedPairs: app-only selection shared across tabs
    saved_presets.py             SavedPresets: the preset files, shared by the header and Pipeline
    header.py                    source chip, protocol chip and view preset
    transport.py                 FileTransport and StreamTransport (freeze/reconnect)
    discovery.py                 StreamDiscovery: a daemon discovery thread
    montage_files.py             montage files and their errors
    protocol_files.py            protocols/*.json listed, read, saved and deleted (M6.4, M6.8)
    preset_files.py              presets/*.json listed, read, saved and deleted (M10.5)
    widgets/                     card, chip, status, tile, segmented, progress, seek_bar, table,
                                 definitions, icons, combo, message_bar, class_strip, responsive,
                                 plot, legend, pair_list, hover_box
    views/                       pure view models (no Qt): formatting, common, colors, header,
                                 messages, session/ (sidebar, protocol, draft, baseline, streams, montage,
                                 method_settings, recording),
                                 classify/ (sidebar, now, checks, strip, scores), pairs, plot,
                                 signals/ (choice, sidebar, plots, hover, triggers, stream),
                                 quality/ (sidebar, channels),
                                 pipeline/ (draft, sidebar, stages, response)
    tabs/                        base (TabContext, Tab, page layout), classify/, session/
                                 (protocol_card, protocol_editor, protocol_editing, cards,
                                 streams_card, montage_card, method_settings_card, recording_card),
                                 signals/ (sidebar, plots, cards), quality/ (sidebar),
                                 pipeline/ (editing, sidebar, stage_card); TABS
  analyses_app.py              launcher: the app          (EDIT THESE CONSTANTS)
  replay_headless.py           launcher: headless replay  (EDIT THESE CONSTANTS)
  train_bundle.py              launcher: train a bundle   (EDIT THESE CONSTANTS)
  batch_run.py                 launcher: batch            (EDIT THESE CONSTANTS)
  compare_presets.py           launcher: M10.4 preset comparison, workbook ages
  export_montage.py             launcher: recording positions to montage JSON
protocols/finger_tapping_2025.json   (repo root; user-supplied, versioned)
montages/finger_tapping_2025.json    (repo root; exported S01R1 positions, versioned)
presets/                             (repo root; saved presets, versioned)
bundles/                             (repo root; git-ignored)
recordings/                          (repo root; git-ignored)
tests/fnirs_analyses/                mirrors the package: core/test_history.py, ...
```

### Layers

A module may import only from layers above it in this table. `tests/fnirs_analyses/test_layers.py`
enforces it (M0.2).

| Layer | May import | Third-party |
|---|---|---|
| `core` | — | numpy, scipy |
| `formats` | core | scipy.io, h5py |
| `sources` | core, formats | mne_lsl |
| `processing` | core; the per-sample methods only `processing.base`, `processing.params` and `processing.per_sample` within it | numpy, scipy |
| `analysis` | core, processing | numpy, scipy |
| `classify` | core, processing, analysis | sklearn, xgboost, joblib; torch only inside the GRU adapter |
| `datasets` | core, formats | openpyxl |
| `session`, `recorder` | core, formats, sources, processing, analysis, classify | — |
| `batch` | all of the above, datasets | — |
| `app` | core, session. Anything else the GUI needs (checks, scores) reaches it through `session.snapshot`, and preset editing through `session.presets`; protocol, montage and preset files are read by the app, other files are opened by sending a command with the path | PySide6, pyqtgraph |
| launchers | anything | anything |

Never: `fnirs_offline`, `fnirs_streaming`, Qt outside `app/`, `datasets` from `app/` or `session/`.

### Threads and data flow

```
Source ──poll──> SourceReader thread ──queue──> Session.step() on the SessionRunner thread
                                                 │  raw History, TriggerLog, view Pipeline,
                                                 │  QualityTracker, LiveModel, Recorder
                                                 └─> Snapshot (frozen) ──> runner.latest
GUI thread: QTimer (~10 Hz) reads runner.latest → visible tab.update_view(snapshot)
GUI actions → runner.submit(Command) → applied at the start of the next step
```

- Stream discovery runs on a short-lived app daemon thread and emits a frozen result to Qt.
  Opening an already discovered stream uses the GUI thread with the wait cursor, as file opening does.
- `Session` is synchronous and has no threads; tests and batch call `step()` directly with a
  `SyncFeed`.
- Only the session thread changes engine state. The GUI never calls engine methods other than
  `submit()` and reading `latest`.
- `FileSource` transport controls (pause, speed) are thread-safe setters, since the source lives
  on the reader thread.

## Milestones

| | Milestone | You can run |
|---|---|---|
| M0 | Groundwork | `uv run pytest` with the new layout and layer test |
| M1 | Data in: core types, file formats, file source | read S01R1, replay it at any speed in a test |
| M2 | Processing | HbO/HbR of S01R1 with the Reference preset |
| M3 | Quality | baseline flags for S01R1 |
| M4 | Session engine | `replay_headless.py`: status line per second |
| M5 | Live classification, headless | train on S01R1, live-replay S01R2, print predictions and scores |
| M6 | Qt: shell, Classify, Session (file) | the app showing live classification of a file |
| M7 | Qt: Signals, Quality | the app as a signal viewer |
| M8 | LSL, recording, retire Textual | live runs from Aurora or a replay stream, recorded |
| M9 | Batch and evaluation | model comparison over S01–S24 |
| M10 | Pipeline tab and TS presets | preset editing; TS-inspired view |
| M11 | GRU, leave-one-run-out, TS comparison | |
| M12 | Response tab | GLM map and event averages |

### M0 Groundwork

- [x] **M0.1 Dependencies.** Add `pyside6-essentials`, `pyqtgraph`, `scikit-learn`, `xgboost` and
  `joblib` to the main dependencies (they resolve on Python 3.14: PySide6 6.12, pyqtgraph 0.14,
  sklearn 1.9). Add a `gru` extra with `torch`, and `pytest-qt` to the dev group. Use
  `pyside6-essentials`, not `pyside6`: the full package pulls in WebEngine. Set
  `QT_QPA_PLATFORM=offscreen` in CI. `uv lock`, then check that `import PySide6, pyqtgraph,
  sklearn, xgboost` works.
  - Done: xgboost stays at 2.1.4, because the `offline` extra caps it below 3.
- [x] **M0.2 Test layout and guards.**
  - `tests/fnirs_analyses/` mirroring the package; set `--import-mode=importlib` so equal file
    names in different folders work.
  - Register the markers `data` (needs the dataset; skipped when it is missing, so CI skips it),
    `qt` and `lsl`.
  - `conftest.py` fixtures: `s01_nirs(run)` (path or skip) and a seeded `rng`.
  - `helpers.py`: `synthetic_recording(...)` (intensities built from known ΔHbO/ΔHbR through the
    forward MBLL, with triggers) and `assert_chunk_invariant(make, times, values)`.
  - `test_layers.py`: parse every module with `ast` and check imports against the layer table.
    Done: M8.4 removed the legacy modules and their exemption.
  - `test_dataset_free.py`: no `thumb`, `finger` or `tapping` (case-insensitive) in `.py` files
    outside `datasets/` and the launchers.
  - Done: tests import helpers as `from tests.fnirs_analyses import helpers` (pytest
    `pythonpath = ["."]`). The layer test also limits heavy third-party packages to their layer
    (`RESTRICTED`) and fails on a top-level module that has no layer.
- [x] **M0.3 Skeleton and lint.**
  - Create the subpackages with a module docstring each: what the layer is for and what it may
    import.
  - Add `src/fnirs_analyses/ruff.toml` extending the root config with the `B` (bugbear) and `NPY`
    rules; fix or justify any hits.
  - Write `protocols/finger_tapping_2025.json` (spec "File formats" and "Dataset").
  - Add `bundles/` to `.gitignore`.
  - Done: B and NPY found nothing in the existing code. `ruff.toml` sets `src` so first-party
    imports resolve as they do at the root.

### M1 Data in

- [x] **M1.1 Channels, history, triggers.** Spec: Engine → Time, History. **interface**
  - `core/channels.py`: port `realtime/channels.py` with its own `S#_D# <measure>` parser (no
    `fnirs_streaming`); add `wavelengths()`.
  - `core/history.py`: `History(n_channels)`: `append`, `times`/`values` as read-only views,
    `slice(start, end)`, `index_at(t)`. Growth by doubling.
  - `core/triggers.py`: `TriggerLog` keeps time order on insert (late markers), `between`,
    `label_at(t)`.
  - Tests: views stay valid after growth; late insert; `label_at` before the first trigger is None.
  - Done: no legacy port. The API is new and the legacy tests are untouched. A name with an
    unknown measure (`S1_D1 dOD`) counts as unparsed. Intervals are half-open everywhere.
- [x] **M1.2 Protocol and baseline rules.** Spec: Decisions, File formats. **interface**
  - `core/protocol.py`: `Protocol` (entries by value, groups, `display(value)` → `"3 · thumb"` or
    `"3"`, `values_for(label_or_group)`), JSON load/save with version check.
  - `core/baseline.py`: `FirstSeconds(seconds)`, `ProtocolBaseline()`;
    `resolve(rule, first_time, triggers, protocol) -> Window | None` (None while incomplete).
  - Tests: the finger-tapping file round-trips; the protocol baseline resolves only once the next
    trigger exists; without a protocol, `ProtocolBaseline` never resolves.
  - Done:
    - The duration key is `duration_seconds`.
    - Unknown fields in a trigger entry are rejected, so a stale `duration_s` can't vanish
      silently.
    - `core/json_files.py` writes and checks the header for every JSON file.
    - `resolve` returns a `BaselineWindow`.
- [x] **M1.3 Montage, recording, file formats.** Spec: Decisions (Montage), File formats.
  - `core/montage.py`, `core/recording.py` (times, intensities `(n, channels)`, channels, rate,
    triggers, stim names, montage or None).
  - `formats/nirs.py` (scipy `loadmat`: `d`, `t`, `s`, `SD.MeasList`, `SD.Lambda`, positions and
    `SD.SpatialUnit`) and `formats/snirf.py` (reader).
  - Tests: a small synthetic file of each kind written in `tmp_path`. `data` tests: S01R1 `.nirs`
    gives 96 channels, 3.91 Hz, 33 triggers with values 1–8 and 349.7 s; the `.snirf` copy gives
    the same values and triggers.
  - Done:
    - SNIRF onsets are exact, while `.nirs` snaps them to samples (up to 0.128 s apart in S01R1).
    - `formats/conditions.py` turns condition names into trigger values for both formats.
    - An unknown length unit reads the file without positions, as a missing one does.
- [x] **M1.4 Sources and reader.** Spec: Input and buffering. **interface**
  - `sources/base.py`: `Source`, `Chunk` (times, values, marker times, marker values, arrival
    time), `SourceInfo`, `ChunkFeed` (`drain() -> list[Chunk]`).
  - `sources/file.py`: `FileSource(recording, speed, chunk_seconds, clock)`, with pause, resume,
    speed, progress and thread-safe setters.
  - `sources/reader.py`: `SourceReader` (thread; errors and queue length in its status) and
    `SyncFeed`.
  - Tests with a fake clock: pacing at 1× and 2×, pause stops time, max speed ends in one pass,
    every sample delivered exactly once.
  - Done:
    - Sources keep their own clock; the session (M4) subtracts the first sample time.
    - A packet is released once the replay position has passed its end.
    - Tests inject `helpers.FakeClock`.

### M2 Processing

The tasks were re-cut bottom-up, so each one stands alone and is testable: the old order needed
presets (then M2.3) to test the pipeline (then M2.1).

- [x] **M2.1 Stage interface, optical density, Beer–Lambert.** Spec: Processing, Causality rules.
  **interface**
  - `processing/base.py`: the `Stage` protocol, `TapInfo`, `PipelineContext` (channels, rate,
    montage, baseline window), `StageUnavailable` and the tap units.
  - `optical_density.py`: NaN until the baseline window is complete, including the samples inside
    it (rule 2; this changes the old behaviour).
  - `beer_lambert.py`: standard MBLL, Prahl rows for 760 and 850 nm.
  - Tests: chunk invariance; recover known ΔHbO/ΔHbR from `synthetic_recording`; match MNE's
    `beer_lambert_law` with matched parameters (an oracle in tests only).
  - Done:
    - Stage outputs are attributes, since a stage is built knowing its input.
    - Data gaps (no positions, an unknown wavelength, an uncovered pair) raise `StageUnavailable`,
      which makes a tap unavailable instead of failing the pipeline.
    - MNE's extinction table isn't Prahl's, so `BeerLambert` takes the table itself and the
      oracle passes it MNE's coefficients.
- [x] **M2.2 Band-pass.**
  - `filters.py`: `SosFilter` and the Butterworth band-pass, causal, each channel starting at its
    first finite sample with its steady state (rule 3).
  - Tests: gain ≈ 1 at 0.05 Hz and ≈ 0 at 1 Hz; no start transient; chunk invariance; NaN prefix
    and gaps.
  - Done: after its start, a filter skips non-finite samples and keeps its state, so one glitch
    doesn't end the channel.
- [x] **M2.3 Presets and pipeline.** **interface**
  - `presets.py`: settings dataclasses with `enabled`, `method` and params; the `STAGES` and
    `BEER_LAMBERT_METHODS` registries; `REFERENCE`; a `TS_INSPIRED` skeleton whose TS methods
    are placeholders; JSON load/save.
  - `pipeline.py`: `Pipeline.build(preset, context)`; `push(times, values)` returns the new rows
    per tap.
  - Tests: the taps' channels and units; wiring; chunk invariance per tap; missing taps; preset
    round-trip and validation; S01R1 Hb with `REFERENCE`.
  - Done:
    - No `replay`: to recompute, build a new pipeline and push the raw history once. `push`
      rejects times that don't increase, so a reused pipeline fails loudly.
    - Presets are strict: unknown keys and missing params are errors, since bundles keep a preset
      snapshot. The checks live in `core/json_files.py` for the other strict files.
    - A preset with an enabled placeholder method can't be built; `Preset.unimplemented()` lists
      them for the bundle check (M5.4).

### M3 Quality

The milestone is split so the metrics are checked on S01R1 before any streaming code exists.

- [x] **M3.1 Quality metrics and flags.** Spec: Quality. **interface**
  - `core/channels.py`: `wavelength_columns()`, each pair's channel per wavelength; Beer–Lambert
    uses it too.
  - `analysis/quality.py`: CV, SCI and cardiac share as pure functions of one window;
    `QualityMetrics`, `measure_quality()`, `QualityThresholds` and `flag_pairs()`.
  - Tests: CV and cardiac share of known signals; a shared cardiac sine gives SCI ≈ 1 and noise a
    low SCI; NaN channels and short windows; flag boundaries; threshold validation. `data` tests:
    S01R1's baseline has 47 good, 1 check (S3_D3) and 0 bad; S01R2's only non-good pair is S3_D3.
  - Done: Definitions pinned on S01R1, where they reproduce the design's numbers: zero-phase SCI
    on the window's own OD, cardiac share per wavelength from a Welch spectrum. A NaN metric flags
    the pair bad. Beer–Lambert pairs channels through `wavelength_columns`.
- [x] **M3.2 Quality tracker.** Spec: Quality. **interface**
  - `core/history.py`: `as_chunk()`, the chunk checks History, Pipeline and the tracker share.
  - `analysis/quality_tracker.py`: `QualityTracker` collects the baseline, freezes the flags
    (`BaselineQuality`) and computes "now" metrics over the last 60 s on request.
  - Tests: flags freeze at the baseline end and never change after; "now" and its cache; chunk
    invariance; rejected input; unavailable quality; short baselines. `data` test: S01R1 streamed
    gives the pure M3.1 result, chunked or not.
  - Done: Flags freeze at the first sample at or after the baseline end, with OD's reference. Data
    quality can't score raises `StageUnavailable`. No reset: to recompute, build a new tracker.
    History, Pipeline and the tracker share `as_chunk`.

### M4 Session engine

The milestone is split bottom-up, as M2 and M3 were: the intake and the view pipeline are tested
alone before the session joins them.

- [x] **M4.1 Intake and view pipeline.** Spec: Time, Input and buffering. **interface**
  - `session/intake.py`: `Intake` puts chunks on the session axis (raw `History`, `TriggerLog`),
    counts gaps and measures the received rate.
  - `session/view_pipeline.py`: `ViewPipeline` builds the pipeline, replays the raw history and
    keeps a `History` per processed tap.
  - Test helpers: `SYNTHETIC_PROTOCOL`, `recording_chunks`, `ScriptedFeed`, `recording_feed`.
  - Tests: the session axis; markers before the first sample; late markers; gaps across chunks;
    the received rate; the view pipeline equals `Pipeline.push`, chunked or not.
  - Done: Markers before the first sample wait for it. A gap is a step over 1.5 sample periods;
    the received rate comes from the last 10 s of sample times.
- [x] **M4.2 Session, commands, snapshot.** Spec: Program flow, Causality rules 5, Session.
  **interface**
  - `session/settings.py` (`SessionSettings`), `commands.py` (`SetProtocol`, `SetBaselineRule`,
    `SetViewPreset`, `Pause`, `Resume`, `SetSpeed`), `snapshot.py` (`Snapshot` and its parts) and
    `session.py` (`Session(feed, settings, transport=)` with `step(commands)`, `snapshot()` and
    `close()`).
  - Tests: end-to-end chunk invariance under both baseline rules; a protocol change keeps the
    pipeline; a source without markers runs; a late baseline marker recomputes to the on-time
    result; preset and rule changes; quality unavailable, flags and "now"; transport; stream
    status; stable snapshot views; messages. `data` test: S01R1 at max speed gives 47/1/0 and the
    oracle's taps exactly.
  - Done: Every tap equals the view pipeline with the current window over the raw history: a
    window change rebuilds the pipeline and the tracker, a preset change the pipeline only.
    Commands go in through `step(commands)`; refused ones become warnings. `snapshot.py`
    re-exports the types app/ needs. "Now" quality refreshes per second of data.
- [x] **M4.3 Runner and headless replay.** Spec: Session.
  - `session/runner.py`: `SessionRunner` with `start`, `stop`, `submit`, `latest`, `sequence`
    and `error`.
  - `session/status_line.py`: `status_line(snapshot)`.
  - `replay_headless.py`: replays S01R1 at a set speed and prints one status line per second.
  - Tests: the runner with a `FileSource` at max speed reaches the same final snapshot as direct
    `step()` calls; commands; errors; stopping; each status-line part. `data` test: the launcher
    at max speed ends with the milestone line.
  - Done: The runner keeps stepping after the source finishes, so settings can still change. One
    status line per wall-clock second.

### M5 Live classification, headless

Split bottom-up into six tasks, as M4 was: the classify modules are tested alone before the session
runs them.

- [x] **M5.1 Tasks, windows, features, feature stream.** Spec: Classification (Task, Windows,
  Features, Feature stream). **interface**
  - `classify/tasks.py` (`Task`, `ClassSpec`, `Classes`, `NO_CLASS`), `windows.py` (`WindowSpec`,
    the grid, window bounds, the class at `e − D`), `features.py` (`FEATURES`: mean, slope, peak,
    variance; `FeatureInput`; `extract`) and `feature_stream.py` (`FeatureStream`, shared by
    training and live).
  - Tests: grid start `b + W`; window edges `[e − W, e)`; labels with the delay; excluded labels;
    feature values on a known ramp; feature-stream chunk invariance and equality with the
    one-chunk oracle.
  - Done: `extract` works on C-ordered arrays, since numpy sums a Fortran-ordered column
    pairwise and a C-ordered one row by row; one layout keeps batch and live equal exactly.
- [x] **M5.2 Models and bundle.** Spec: Models, Bundle. **interface**
  - `classify/models.py` (`MODEL_KINDS` for lda, svm, logreg and xgboost; fixed seeds) and
    `classify/bundle.py` (`BundleInfo`, `Bundle`; save/load; version check).
  - Tests: each kind separates synthetic separable windows; NaN features are imputed; save → load
    gives identical probabilities.
  - Done: `svm` is `CalibratedClassifierCV(SVC(linear), cv=5, ensemble=False)`, sklearn 1.9's
    replacement for the deprecated `SVC(probability=True)`. `Bundle.predict_proba` predicts
    one window at a time, since BLAS rounds batches differently (found in M5.4).
- [x] **M5.3 Scoring.** Spec: Scoring. **interface**
  - `classify/predictions.py` (`Predictions`) and `classify/scoring.py`: pure functions of the
    predictions, triggers and classes, returning per-second and per-block scores and the
    behaviour without triggers.
  - Tests on hand-made sequences cover every rule: unscored seconds, block right or wrong,
    "already", "never", "pending", a switch found on the second step, the median over numeric
    delays only, and multi-class argmax.
  - Done: block ends are `[onset + D, next onset + D)`, matching the per-second rule; the
    switch search starts at `onset + D`. A running block's switch is "pending".
- [x] **M5.4 Checks and LiveModel.** Spec: Checks, Live model, Warm-up. **interface**
  - `core/baseline.py`: `describe()` per rule and window.
  - `classify/checks.py`: `check_bundle` returns six `Check(name, ok, text)`; `channel_use` gives
    the imputed and kept pairs.
  - `classify/predictions.py`: `PredictionLog`, append-only, never revised.
  - `classify/live.py`: `LiveModel(bundle, context, log=)`, with its own feature stream,
    predictions on the grid, imputed pairs and lag from arrival times.
  - Test helpers: a pulse in `synthetic_recording`, `classify_recording`, `synthetic_bundle`.
  - Tests: prediction chunk invariance; the first prediction at `b + W`; equality with the
    oracle; a bad-flagged pair's features are NaN before the imputer; lag; a rebuild with a log
    issues only later ends.
  - Done: a sixth check, Processing, blocks a bundle whose tap this source can't reach (Hb
    without positions). The prediction log survives LiveModel rebuilds.
- [x] **M5.5 Session: model commands, snapshot, lag.** Spec: Session. **interface**
  - `session/messages.py` and `session/stream_status.py` move out of `session.py`.
  - `session/intake.py` keeps arrival times; `Session` takes a `clock`.
  - `LoadBundle` and `StopModel` commands; `session/model_slot.py` (checks, channel use, the
    LiveModel and its log); `snapshot.model` (`ModelStatus`) with re-exports for app/.
  - Tests: end-to-end prediction chunk invariance; warm-up; a blocked bundle never predicts and
    unblocks on a rule change; a window change keeps issued predictions; bad pairs; scoring on
    and off; stop and load; lag.
  - Done: `session.py` is 334 lines. The model's messages go through the session's log, so they
    carry the newest sample time like the others. A build error (rare, since the Processing check
    runs first) blocks the model until the rule changes.
- [x] **M5.6 Training, launchers and the reference run.** Spec: Dataset, Training, Reference
  numbers.
  - `core/provenance.py`: file hashes and the git commit.
  - `datasets/finger_tapping.py`: run discovery with its quirks, exceptions, S25 excluded, label
    schemes.
  - `classify/training.py`: `TrainingSettings`, `run_windows`, `train_bundle`.
  - Launcher `train_bundle.py`; `replay_headless.py` gains a `BUNDLE` constant; the status line
    shows the prediction and scores.
  - `data` test: train LDA rest vs tapping on S01R1, replay S01R2 through `Session` and compare
    with the reference numbers within tolerance. Then freeze our own numbers as the regression
    test.
  - Done: at 215.0 s our run gives balanced accuracy 0.699 and 12 of 19 blocks, outside the
    prototype's tolerance (0.75 ± 0.05, 16 ± 2); the whole run gives 23 of 31 (25 ± 2). Measured
    rather than tuned (spec "Reference numbers"): trigger timing has the largest effect, and our
    numbers are frozen as the regression test. `replay_headless.py` loads the bundle before the
    first step, so a max-speed replay can't finish first. Training metrics hold window counts
    and the in-sample balanced accuracy.

### M6 Qt: shell, Classify, Session (file)

Read [ui.md](ui.md) first. Rules for every task:

- View models are pure functions `snapshot (+ inputs) -> frozen view` in `app/views/`: only str,
  numbers, bools, enums and tuples of views, every text formatted there. A widget's
  `update_view` returns at once when the view equals the last one.
- `app/theme.py` and `app/views/` import no Qt (`test_views_pure.py`). Colors come from the theme;
  geometry that needs a rule (the class strip) is a pure function in `app/views/`.
- The Session tab applies the protocol and the baseline rule live (`SetProtocol`,
  `SetBaselineRule`), and edits the protocol (JSON files only store and load protocols). Open…
  starts a new session at once, carrying the protocol, baseline rule, view preset, speed and
  bundle. Restart in the transport row replays the current file; the seek bar moves in time:
  forward processes every sample fast, back starts a new session that replays up to the position.

- [x] **M6.1 Shell.** **interface**
  - `session/factory.py`: `FileSpec(path, speed)`, `SourceSpec`, `file_session`, `open_session`
    (the bundle is loaded before the first step); `replay_headless.py` uses it.
  - `app/theme.py` (tokens, data colors, QSS); `app/views/` formatting, common, header, messages;
    `app/widgets/`; `app/header.py`.
  - `app/main.py`: `MainWindow` with a 100 ms timer that shows a new snapshot in the header, the
    message bar and the visible tab only; `open_source(spec | None)`; `run_app`.
  - `app/tabs/`: `AppFolders`, `TabContext`, `Tab`, `page_layout`, placeholders, `TABS`.
  - Launcher `analyses_app.py` with `FILE`, `PROTOCOL`, `BASELINE`, `BUNDLE`, `SPEED`.
  - Tests: the factory; the theme; pure views; the header and message views; `qt`: the window
    shows snapshots from a max-speed file session, a speed click, only the visible tab updates,
    opening a source (settings and bundle carried, a failure keeps the session), close stops the
    runner; the tab registry.
  - Done: a message bar shows the newest session message (ui.md "Changes from the design"). Fonts
    are set in code and colors in the QSS, on the Fusion style; the combo paints its own chevron.
    Offscreen Qt has no fonts: set `QT_QPA_FONTDIR=C:/Windows/Fonts` to render screenshots.
- [x] **M6.2 Classify tab.** ui.md: Classify. **interface:** `SecondScores.expected`.
  - `classify/scoring.py`: `SecondScores.expected`, the expected class per prediction.
  - `app/views/colors.py` (rest neutral, other classes take slots, "differs" the first free slot);
    `app/views/classify/`: sidebar, now (no model, warm-up, blocked, predicting), checks (failed
    first; bad, kept with SCI; lag; backlog), strip (cells and pure geometry), scores (tiles,
    confusion, blocks).
  - Widgets: `class_strip.py` (strip and legend), `responsive.py`; `app/tabs/classify/` with the
    sidebar (Load bundle…, Stop) and the Now, Checks, strip and Scores cards.
  - Tests: colors; the view in each state; the strip and its geometry; the reference run's view
    at 215 s (`data`); `qt`: each state renders, Load bundle… and Stop send commands, the strip
    paints at 400 and 1400 px.
  - Done: the reference run's setup moved to `helpers.reference_run`, shared with
    `test_reference_run.py`. Rendered at 215 s, the tab matches the artboard apart from the changes
    noted in ui.md (six checks, no batch footer, "about" warm-up times, measured lag).
- [x] **M6.3 Classify without triggers.** **interface:** `Behaviour` extras. Designed in planning;
  the layout stays as with triggers. When scoring is off (no marker stream, no protocol, or a
  protocol that can't score the task):
  - Strip rows: Triggers (raw values without a protocol; "no marker stream" without triggers),
    Time (10 px; each cell's hue is its own second on a 2-minute cycle), Predicted (26 px),
    Confidence (6 px; P(predicted) shaded from `bg_track` at chance to `text_secondary` at 1.00),
    Refers to (26 px; the hue of `e − D`, the Time row shifted by the label delay). The hue cycle
    is OKLCH at L 0.72, C 0.09, never used for classes.
  - Legend: the classes, a "confidence" gradient ("chance → P 1.00") and a "time" rainbow.
    Summary: "Prediction changed 6 times · mean P 0.93 · uncertain 4 of 120 s". Note: "Refers to:
    each prediction describes the moment 5 s before it (the label delay)".
  - Now card: "Refers to 210.0 s · 5 s label delay · ⟨why scoring is off⟩".
  - Scores: the off line, then a Behaviour section, which also follows the blocks table when
    scoring is on: tiles for switches per minute, median hold time and uncertain share
    (P(predicted) < 0.60), and a per-class table (share, mean P when predicted, median hold).
    Numbers only, no stuck or flicker warnings.
  - `classify/scoring.py`: `UNCERTAIN_PROBABILITY = 0.6`; `Behaviour` gains `mean_probability`
    (k,), `holds`, `median_hold_seconds`, `median_hold_by_class` (k,), `uncertain_share`. A hold
    is a run of one class ended by a switch; the running one is not counted.
  - `app/theme.py`: `time_color(seconds, period_seconds=120.0)` and `mix(a, b, fraction)`.
  - Tests: hand-made behaviour sequences; `time_color` is cyclic and gives 120 distinct colors;
    the no-scoring rows and the Refers-to shift; the Behaviour tiles; S01R2's Behaviour numbers at
    215 s, frozen once computed; the no-trigger tab renders.
  - Done: no `holds` field, as the holds are the switches. `UNCERTAIN_PROBABILITY` is re-exported
    from `session/snapshot.py` for the app. Table cells gained a `swatch` color for the per-class
    table; `ExpectedLine` gained a `term` ("Expected" or "Refers to"). S01R2 at 215 s: 6.8 switches
    per minute over 186 predictions, median hold 8.0 s over 21 holds, 3 % uncertain.
- [x] **M6.4 Session tab (file).** ui.md: Session.
  - `app/protocol_files.py`: `ProtocolFile(path, protocol, error)`, `find_protocols(folder)`,
    `read_protocol(path)`.
  - `app/views/session.py`: the sidebar (source kind, file, "What the source provides"), the
    protocol card (choices matched by value, a read-only table, unlabelled values), montage,
    baseline (protocol option with its window or why it is off, first N s), recording (not needed
    for a file) and restart.
  - `app/tabs/session.py`: choosing a protocol submits `SetProtocol` (a broken file shows its
    error and changes nothing); the baseline radio and spin box submit `SetBaselineRule`; Open…
    calls `open_source(FileSpec(path, speed))`; Restart calls `open_source(None)`.
  - Tests: protocol files; the session view; `qt`: the commands and `open_source` calls; opening
    S01R1 changes the source chip (`data`).
  - Done: the tab is a package like Classify's (`app/tabs/session/`: sidebar, protocol card, the
    other cards). N is sent when editing ends while "First N s" is chosen; the spin box uses the C
    locale, so it reads "20.0 s" like every other number. Under the protocol baseline a protocol
    change can move the baseline; spec "Program flow" now says so.
- [x] **M6.5 Model state while the baseline is unknown.** Found in M6.4: when the baseline window
  becomes unknown after predictions began (protocol baseline, then the protocol set to None or to
  one without a baseline trigger), `ModelSlot.state` stays RUNNING though nothing is predicted, so
  Classify shows the last prediction as current. Give the model a state for waiting on the
  baseline, and show it in the Now card and the sidebar.
  - Done: `ModelState.WAITING` ("waiting for the baseline") comes after blocked and before warming
    up; entering it posts one warning. The Now card reuses the warm-up layout without the bar and
    shows the last prediction; the status line gives `waiting for the baseline · last …`.
- [x] **M6.6 Restart in the transport row.** ui.md: Transport row.
  - `Header(submit, *, restart, seek)`: a restart icon button (`Icon.RESTART`, a circular arrow)
    8 px from pause, in its style, shown with a file transport; `MainWindow` passes
    `open_source(None)`. The Session tab loses "Restart session" and its note.
  - Tests: `qt`: the header's restart reopens the source at the current speed; it hides without a
    file transport.
  - Done: `open_source` shows the wait cursor for every new session (Open…, Restart, a seek
    back), so the Session tab no longer sets it.
- [x] **M6.7 Seek bar.** **interface:** `Seek`, `FileSource.seek`, `FileSpec.start_seconds`.
  - `sources/file.py`: `FileSource.seek(position_seconds)` catches up at most
    `SEEK_SECONDS_PER_POLL` (10 s) of file time per poll, whatever the speed or pause, with the
    clock waiting; forward only; `Progress.seek_to_seconds`.
  - `session/`: the `Seek` command; a step receives at most `MAX_STEP_SECONDS` (30 s), the rest
    waits in `PendingChunks` (`session/pending.py`); `Session.behind`; `RunState.SEEKING`; the
    runner skips its wait while behind; `FileSpec(path, speed, start_seconds, paused)` and
    `file_session(..., start_seconds, paused)` set both before the reader starts.
  - `app/`: `widgets/seek_bar.py` (drag previews, release seeks, Esc cancels, ←/→ 10 s, a tick at
    the target); `views/header.py` `seek_seconds`, `step_seconds`, `seek_text` and the SEEKING
    state; `MainWindow.seek()`: forward submits `Seek`, back (or after the session thread died)
    opens a new session at the position with the speed and pause state. Only a `FileSpec` seeks;
    a live stream has no seek bar (decided with the user: look back at a live run by opening its
    recording).
  - Tests: the source's catch-up; a seek equals playing through (synthetic, with a bundle); the
    step limit; the run state's order; the runner without waits; a factory session starting
    paused at a position; the views; `qt`: the seek bar, forward and back seeks, a dead runner, a
    non-file source; `data`: a seek to the 215 s split gives the frozen reference numbers.
  - Done: `FileTransportView` has no `can_seek` (the bar shows with a transport). A seek at or
    before the replay position posts a warning instead of doing nothing silently. The app drive
    on S01R2 caught up 213 s in about 0.5 s with the GUI's event loop never stalled over 31 ms.
    `session.py` is at about 360 lines.
- [x] **M6.8 Protocol editor.** ui.md: Session. **interface:** the draft and the protocol card's
  view.
  - `app/views/session/` (a package now): `draft.py` (`ProtocolDraft`, the edits, `check()` through
    core's constructors, `unsaved`), `protocol.py` (choices, `EditorView`, `ProtocolActions`, the
    state line), `baseline.py`; `session_view(snapshot, source, protocols, draft, error)`.
  - `app/protocol_files.py`: `save_protocol_file`, `delete_protocol_file`, `suggested_path`.
  - `app/tabs/session/`: `protocol_editor.py` (the grid), `protocol_card.py` (buttons, state,
    name, editor, add buttons, problems), `protocol_editing.py` (`ProtocolEditing` and the
    dialogs). `Tab.unsaved_changes()`; `MainWindow` asks before closing with unsaved changes.
  - Tests: the draft; the file helpers; the card's view in each state; `qt`: edits apply live, an
    invalid cell is marked and not sent, add, remove, add unlabelled, New, Save, Save as…, a failed
    save, Delete, Revert, discarding asks, the draft follows the session; closing asks.
  - Done: a choice of the protocol the session already has sends nothing. The combo lists a
    protocol in no file as "· not saved" (was "· in use"). The group column keeps the design's
    "Group" title and takes comma-separated names.

### M7 Qt: Signals and Quality

- [x] **M7.1 Signals: plots, pairs and window.** **interface**
  - **Done:** pure `PairSelection`, Qt `SharedPairs` in `TabContext`, and source following in
    `MainWindow`. Six initial pairs, stable lowest-free colour slots, grey context beyond eight,
    filtered All/None. A generic `PlotView` and themed pyqtgraph `Plot` with peak downsampling,
    clipping and linked axes; shared `Legend`. No legacy code or engine changes.
  - `views/signals/` retains signal/measure/window choices and falls back to the latest available
    tap. Window slices are views, include the preceding sample, and compare through a computation
    key so paused data do not redraw. Protocol marks and task bands use `core/blocks.py`.
- [x] **M7.2 Signals: hover, Triggers and Stream cards.**
  - **Done:** synchronized nearest-sample crosshairs/dots and floating hover table for coloured
    pairs. Newest ten triggers, provenance and earlier count; stream samples/rates/gaps/backlog/
    queue/baseline. S01R1 hover and trigger regressions are frozen (ui.md records artboard differences).
- [x] **M7.3 Quality tab.**
  - **Done:** frozen counts with status icons, baseline provenance and read-only frozen thresholds.
    Every pair is listed, NaN SCI first with stable ties, baseline SCI ascending (SCI now while
    pending). Registry columns expand CV and cardiac share per actual wavelength. Click or Enter
    toggles the shared selection while staying on Quality; “Change in Session” navigates to Session.
  - Synthetic, Qt and S01R1 regressions cover the tab states and shared controls. The scratch app
    drive in ignored `outputs/m7_validation/` exercises S01R1 at 2× then Max, captures both tabs,
    checks backward seek and protocol relabeling, and measures S01R2 at Max with all pairs and
    Whole run. Final measured longest event-loop gap: 11.4 ms (target < 50 ms).

### M8 LSL, recording, retire Textual

- [x] **M8.1 LSL source, stream sessions and freeze (interface).**
  - `LslStream`, discovery, same-host markers and `LslSource`; both inlets use clocksync only.
    No dejitter; non-increasing sample times and non-integer markers are dropped with warnings.
    Names come from the sender; unparsed names remain raw-only. Numeric regular data only.
  - `LslSpec`, `find_lsl_spec`, `lsl_session`, source labels and opening through the factory.
    Stream status includes idle time, STALLED after 5 s, and the reader's clock offset.
    `EventNotes` owns the reported-event state.
  - `FileTransport` moved out of Header. `StreamTransport` freezes/resumes the analysis display
    and reconnects with the same source. A frozen Snapshot stays valid while processing and
    recording continue. Session stays live (`Tab.freezes = False`). Opening a source unfreezes.
  - Launcher `STREAM` and `STREAM_TIMEOUT_SECONDS`; file replay remains the default.
  - Done: fake-inlet tests and real local outlets cover discovery, copies, ordering, int/text
    markers, clock refresh, reopening by source_id, factory input and freeze/reconnect.
- [x] **M8.2 Session tab (LSL) and montage files (interface).**
  - Enabled File | LSL, threaded Discover, the selectable stream table, same-host/picked/no
    markers and an explicit Connect/Reconnect button. Selecting a row changes the choice only.
  - `SessionInputs` bundles app inputs. Montage files list None and Other file?, report broken
    files, and show matching channel names. `SetMontage` rebuilds processing and rechecks/rebuilds
    the model, carrying over issued predictions; quality remains frozen. Source positions win.
  - `Montage.missing`, `montage_from_recording`, `export_montage.py`, and the versioned
    `montages/finger_tapping_2025.json` exported from S01R1. `AppFolders` includes montages and recordings.
  - Done: pure, Qt, tiny-file and reference-montage tests, including Hb restored exactly and a
    model unblocked by positions.
- [x] **M8.3 Recorder (interface).**
  - `SnirfWriter` stores float64 samples and session-axis times, late markers (one stim per value),
    the nominal rate and optional positions. Unparsed names cannot be recorded.
  - `Recorder` writes a unique timestamped folder with SNIRF, session.json v1, optional protocol,
    preset and montage sidecars, messages.csv and one model folder per loaded slot.
    `RecordingSlot` writes full history on start, then new samples, Counter-difference triggers,
    setting changes and predictions. Historical prediction baseline columns are empty.
  - Start/Stop commands, snapshot status, factory startup recording after bundle loading, and
    recording controls/status in Session and the live transport row. Reconnect carries the latest
    recording root, or stays off. A recording error stops only recording, with a visible reason.
  - Done: exact SNIRF and prediction round trips, mid-session history, late duplicate markers,
    changing sidecars, errors and the S01R2 reference numbers at 215 s.
- [x] **M8.4 Retire Textual.**
  - Qt covers pause/freeze, windows, signal kind, All/None/filter, quality, triggers, status,
    reconnect and single-pair raw plotting. Removed realtime/, monitor/, both launchers and their
    three legacy test files. Removed textual/textual-plotext and their unused dependencies.
  - Dropped the test exemption, updated layers and working rules; matplotlib stays for fnirs_offline.

**M8 verification:** Ruff is clean. The complete local suite passed 977 tests, including LSL,
data, layer, purity and dataset-free checks; the final formats/live-control checks passed 35.
The app drive runs the unmodified replay_stream.py as a separate hidden process, connects through
Session, applies the exported montage, starts recording at 5.1 s (including all earlier samples),
freezes at 35.1 s while live data reaches 38.1 s, resumes and stops at 42.2 s. All 166 samples
replay, and all 13 predictions match predictions.csv exactly. Session and transport screenshots
were visually checked. Maximum live event-loop gap: 49.4 ms (target < 50 ms), including the first
Signals render; screenshot capture and deliberate source opening are measured separately.
Connect took 1 037 ms: the installed mne-lsl open_stream pauses 0.5 s per inlet. It uses the planned
GUI wait cursor, so the < 50 ms live-update target does not apply during this deliberate action.

**Later seams:** Pipeline will set Tab.freezes=False when M10 adds editing. M12 maps read the
source montage or settings.montage. Recording model folders already cover successive slots;
simultaneous models, batch labels and Aurora metadata interpretation remain later work.

### M9 Batch and evaluation

**Label timing (decided in M9 planning, from the M5.6 note).** The old grid started at a trigger,
so a window's label time `e − D` fell on nominal trigger times and `.nirs` sample snapping decided
labels by chance (about 0.1 balanced accuracy on S01R2). Label times now sit half a step off the
baseline end, as a rule of the grid (spec Classification → Windows). Checked on all runs, not by
the score it gives; training keeps the `.nirs` onsets.

- [x] **M9.1 Label timing.** Spec: Classification → Windows; Reference numbers; Dataset.
  - `WindowSpec.first_end` puts label times at `b + (k + ½)·S`; the first end is the first with
    `e ≥ b + W` (30.5 s for a 20 s baseline). Classify's warm-up text uses it too.
  - `label_margins(triggers, ends, D)`: the distance from each label time to the nearest trigger.
  - The long initial rest is S19's, not S18's (the notes file is wrong); a `data` test checks it.
  - Reference numbers re-frozen with a note in spec.md: 0.784 over 185 s and 16 of 18 blocks at
    215 s, 29 of 31 over the whole run (before: 0.699, 12 of 19, 23 of 31). That is close to the
    earlier "exact trigger times" variant (0.795, 16 of 18, 29 of 31).
  - Tests: the first end for several W, S, D (labels half a step off); awkward floats; margins on
    hand-made triggers; `data`: every label time of all 67 runs is ≥ 0.3 s from a trigger
    (smallest 0.308 s).
- [x] **M9.2 Evaluation and batch.** Spec: Training, evaluation and batch.
  - `classify/runs.py` (`PreparedRun`, `prepare_run`); `training.py` in steps (`run_features`,
    `with_classes`, `fit_bundle`; `run_windows` and `train_bundle` chain them, same results);
    `classify/evaluation.py` (`Fold`, `last_run_held_out`, `EVALUATIONS`, `replay`, `RunScores`,
    `run_scores`); `prediction_columns`/`prediction_rows` shared by the recorder and batch;
    `git_dirty` and `package_versions` in `core/provenance.py`.
  - `batch/` (settings, inputs, runner, tables) and the `batch_run.py` launcher, with all output
    files. The batch knows no dataset: the launcher turns runs and label schemes into `BatchRun`s
    and tasks. Candidates (a model kind plus its input) leave room for presets, feature sets and
    the GRU.
  - Tests: `replay` equals a Session exactly, with a filled-in pair; a whole batch on synthetic
    SNIRF runs (every file and column, a left-out run, an error row, byte-identical reruns, a
    batch bundle in a Session giving the batch's predictions); `data`: the batch on S01 gives the
    Session's predictions and the reference numbers (0.826, 29 of 31).
  - S01–S03 (10 runs, 2 schemes, 4 candidates) takes about 10 s; reruns are byte-identical.
    Rest vs tapping, balanced accuracy: LDA 0.83, 0.83, 0.57 (S01–S03); SVM 0.75, 0.77, 0.59;
    logistic regression 0.76, 0.81, 0.65; XGBoost 0.88, 0.84, 0.56. Which finger (chance 0.20):
    0.29–0.49.
- [x] **M9.3 Comparison report.** Spec: Training, evaluation and batch → Summary.
  - `batch/summary.py`: `summary_markdown(rows, record)` and `summarize(folder)`; `run_batch`
    writes `summary.md` last. Seeds averaged per group; mean ± SD per candidate with chance;
    paired differences against the reference (better / equal / worse, Wilcoxon p from 6 groups,
    exploratory); errors listed. `METRICS` is the extension point (TS joins in M11.2).
  - Tests on hand-made rows: means, SD, seed averaging, paired differences over shared groups,
    lower-is-better metrics, the p rule, no reference, errors, empty values, regenerating from a
    folder.
  - Full run over S01–S24 (67 runs, 22 folds; S15 and S23 have no fold; S25 excluded): 176
    results, no errors, 86 s, 123 MB in `outputs/` (not committed). Smallest label margin 0.308 s.
    Two bundles from it, loaded in a headless Session on their test runs, gave exactly the
    balanced accuracy and blocks right of their results rows (S07 with 20 filled-in pairs).
  - Rest vs tapping, balanced accuracy, mean ± SD over 22 subjects: LDA 0.729 ± 0.126, SVM
    0.705 ± 0.125, logistic regression 0.724 ± 0.118, XGBoost 0.723 ± 0.126 (range 0.51–0.91).
    Against the SVM: LDA +0.024 (15 better, 7 worse, p 0.046), logistic regression +0.020 (18 / 4,
    p 0.003), XGBoost +0.018 (13 / 9, p 0.42); blocks right 0.75 (SVM) to 0.80 (LDA, XGBoost).
  - Which finger (chance 0.20): LDA 0.309 ± 0.131, SVM 0.315 ± 0.164, logistic regression
    0.315 ± 0.158, XGBoost 0.272 ± 0.137 (range 0.03–0.64); only XGBoost differs from the SVM
    (−0.043, 5 better, 17 worse, p 0.039).

**M9 verification:** Ruff is clean; the whole suite passes, `data` tests included. The S01 batch
equals the Session's predictions and the re-frozen reference numbers; a synthetic batch bundle in
a Session gives the batch's predictions exactly; reruns give byte-identical tables. The app GUI
was not driven: the Session it runs on was checked instead (above).

**Later seams:** `Candidate.preset` compares presets once M10's TS methods exist;
`MODEL_KINDS` plus a raw-window input on `Candidate` adds the GRU (M11.1); `leave_one_run_out`
is one `EVALUATIONS` entry and TS's per-trial predictions a summary candidate (M11.2); GLM betas
are a `FEATURES` entry (M12.3); a recording's `recording.snirf` can be a `BatchRun`; nested tuning
splits `Fold.train`.

### M10 Pipeline tab and TS presets

The plan was made with the user, who looked up how Turbo-Satori 2.2.2 (TS) computes each step and
exported TS's output for every filter setting (`data/comparison-data/`, spec "Method rules"). TS's
methods compute exactly what TS computes; TS's deliberate behaviour is reproduced, a TS bug only as
a separate method the user asks for. Naming (user, 2026-10-29): the TS name only where we follow TS
and our own method differs (`ts_implementation`, `<kind>_ts_implementation.py`) and for
`TS_INSPIRED`; TS's only algorithm for a kind is its `standard` method, and only the docs say it is
TS's (spec "Turbo-Satori" decision). No `processing/ts/` directory. Order: M10.1 → M10.4, then the
Pipeline tab (M10.5, M10.6), then M10.7.

- [x] **M10.1 Stage architecture.** **interface**
  - `processing/base.py`: `Domain`, `Status`, `StageFactory`, `GainFunction`, `Method`;
    `PipelineContext` gains `participant_age_years` and `processing_sample_rate_hz`.
  - `processing/params.py` (field metadata, `ParamSpec`, checks, strict JSON) and
    `processing/registry.py` (`StageKind`, `STAGES`).
  - `presets.py`: `StageSettings(kind, method, params, enabled)`; `Preset(name, stages,
    copied_from)` walks the domains; JSON v2, v1 refused. `REFERENCE` as before, bit for bit.
  - `pipeline.py`: three segments, up to Beer–Lambert (`od`), Beer–Lambert (`hb`), the rest
    (`filtered`).
  - `processing/per_sample.py` (`processing_rate`, `first_ready_index`, the gate) and the import
    rule; placeholders for M10.7 with TS's settings as params.
  - Done:
    - `GainFunction` takes the context instead of the rate: a per-sample filter's response needs the
      processing rate (for its coefficients) and the source's (for the frequency axis).
    - Causality rule 4 (linear detrend) moved into rule 1; rule 4 is now the per-sample exception
      (zeros before the baseline), so the numbers of rules 5 and 6 stay.
    - Tests use test-only kinds (`helpers.TEST_KINDS`): a placeholder, a doubling stage for the
      tap meaning and an always-unavailable stage.
- [x] **M10.2 Session settings, TS optical density and Beer–Lambert, the `.ntc` reader.**
  - Session settings `participant_age_years` and `processing_sample_rate_hz`: commands
    `SetParticipantAge` and `SetProcessingSampleRate`, the Session tab's "Method settings" card,
    session.json v2; batch (`BatchRun.participant_age_years`,
    `BatchSettings.processing_sample_rate_hz`,
    settings.json v2), `prepare_run` and `train_bundle` take them from the launchers.
  - `processing/optical_density_ts_implementation.py`,
    `processing/beer_lambert_ts_implementation.py` with `gratzer.tsv` (omlc.org, verbatim);
    `formats/ntc.py`; the `ts_source` and `ts_export` fixtures.
  - Done: `none/_TSI.ntc` matches to 5.3 × 10⁻¹⁵ (values up to 9.3), with 203 leading zeros. A model
    is checked and rebuilt when the age or the processing sample rate changes, as for a montage.
- [x] **M10.3 Moving average.**
  - `processing/moving_average.py`: TS's window length, boxcars in series, both parts fed the
    input, the `+ 10` offsets, the baseline gate; exact `gain`.
  - Done: `ma-lp`, `ma-hp` and `default` match to 1.2 × 10⁻¹⁴, 3.6 × 10⁻¹³ and 3.6 × 10⁻¹³.
    The boxcars sum their kept history oldest first: `lfilter` with a carried state wasn't
    chunk-invariant to the last bit. `TS_INSPIRED` can be built now.
- [x] **M10.4 TS-inspired end to end.**
  - `data` tests use `NIRS-FingerTappingDataset_Published2025` and `data/ts-exports/`, as
    requested by the user (not the earlier Sport2/BIDS source or comparison-data exports).
    S01R1's archived age-30 `TS_INSPIRED` output equals its filtered NTC from sample 78;
    S03R1's no-filter exports at ages 30/34/50 verify the age-dependent conversion.
  - An S01R1 → S01R2 classifier run with `TS_INSPIRED`, session equal to batch. The finger
    tapping dataset's ages come from `datasets.finger_tapping.read_ages(root, subjects)`:
    `openpyxl` reads `SubjectDemographics.xlsx` without modifying it. Missing, duplicate or
    invalid requested ages fail; no implicit age default. S01's classifier uses age 32.
  - Batch: REFERENCE against TS_INSPIRED (four model kinds, S01–S24); the numbers in a note here.
  - Done (2026-10-30): all ten supplied NTC exports match; the full preset at workbook age is
    exactly chunk-invariant. The saved S01R1 LDA model on S01R2 has identical probabilities
    and window ends in batch and headless Session for whole input, single samples, chunks of 7,
    random/empty chunks and a prefix plus the rest; every intermediate prediction prefix is
    checked. Age 32: balanced accuracy 0.7870967741935484, 320 predictions, 305 scored seconds,
    confusion `[[120, 35], [30, 120]]`.
  - Reproduce with `uv run python src/fnirs_analyses/compare_presets.py`. Output:
    `outputs/analyses/2026-10-30_13-29-02_m10-4-presets/` (settings, input hashes and ages,
    features, folds, predictions, results, 352 bundles, overall and per-model paired summaries).
    67 inputs, none rejected; 22 held-out subjects; S15/S23 lack a second run and S25 is excluded.
    352/352 model evaluations succeeded; all 112,224 saved prediction rows and 352 saved bundles
    were checked for completeness. Seed 0, both label schemes, protocol baselines,
    10 s windows / 1 s steps / 5 s delay, mean and slope of filtered HbO/HbR.
  - Mean ± sample SD of balanced accuracy over 22 subjects, in percent. Differences are paired
    TS_INSPIRED minus REFERENCE in percentage points; chance is 50% / 20%. These compare the
    complete presets, not age alone. One seed, no tuning or claim of universal superiority.

    | Task | Model | REFERENCE | TS_INSPIRED | Paired difference |
    | --- | --- | ---: | ---: | ---: |
    | rest vs tapping | LDA | 72.91 ± 12.64 | 71.82 ± 11.19 | −1.09 ± 3.82 |
    | rest vs tapping | SVM | 70.47 ± 12.48 | 70.49 ± 10.30 | +0.02 ± 3.63 |
    | rest vs tapping | Logistic regression | 72.43 ± 11.80 | 71.38 ± 10.98 | −1.05 ± 3.69 |
    | rest vs tapping | XGBoost | 72.30 ± 12.63 | 70.75 ± 12.62 | −1.55 ± 4.89 |
    | which finger | LDA | 30.88 ± 13.08 | 29.27 ± 10.77 | −1.61 ± 9.69 |
    | which finger | SVM | 31.48 ± 16.44 | 27.94 ± 13.52 | −3.55 ± 6.11 |
    | which finger | Logistic regression | 31.45 ± 15.77 | 27.64 ± 13.12 | −3.82 ± 6.15 |
    | which finger | XGBoost | 27.15 ± 13.66 | 25.64 ± 13.38 | −1.52 ± 8.85 |

  - Validation: ruff clean; 1,247 tests verified (full suite including data, plus the final
    frozen-score regression). Five environment-dependent failures
    (local LSL blocked by the sandbox; provenance tests need temporary folders outside Git)
    passed when rerun with normal network/temp access. No processing-engine changes required.
- [x] **M10.5 Pipeline tab, engine side.** **interface**
  - `processing/preset_editing.py` (insert, remove, move, enable, method, param;
    `insertable_kinds`), `processing/frequency_response.py` (`stage_gains`, `chain_gain`),
    `session/presets.py` re-exports, `app/preset_files.py`, the header's "Saved" group.
  - Done (2026-10-30). The user asked for M10.5–M10.7 in one go, so the interface followed the
    approved M10 plan without a separate proposal.
    - `preset_editing.py` also has `domain_at`, `can_move`, `rename_preset` and `copy_preset`.
      Every edit returns a new preset, and a change that breaks the chain raises `ValueError`.
    - `frequency_response.py`: `StageGain` per enabled filter stage. Optical density and
      Beer–Lambert act on each sample alone and aren't listed. A stage without a `gain` (the
      linear detrend, a placeholder) or with a band above Nyquist gets a reason, and the chain
      leaves it out.
    - `app/saved_presets.py` (`SavedPresets`) holds the preset files for the header and the
      Pipeline tab (`TabContext.presets`, from `AppFolders.presets`; the launcher's `presets/`).
      `header_view(…, saved=…)` lists them under "Saved", and a change refreshes the header
      without waiting for a snapshot.
- [x] **M10.6 Pipeline tab UI.** **interface**
  - `app/views/pipeline/`, `app/tabs/pipeline/` per ui.md and `Pipeline.dc.html`, without the
    GLM card: presets, stage cards with generic parameters, status badges and assumed parts,
    "+ Add stage", the frequency response, Revert, Save as…, Save, "Apply and recompute". No
    stage-order note and no "Open in TS" box (user, 2026-10-29).
  - Done (2026-10-30).
    - Views: `draft` (`PresetDraft`, the edits, field problems, parameter text), `sidebar`,
      `stages`, `response` and `pipeline_view`. Tabs: `editing` (`PresetEditing`), `sidebar`
      and `stage_card`. `PlotView.log_x` and `Curve.dashed` were added for the response.
    - Behaviour (ui.md "Pipeline"): the draft starts as the view preset. Editing a built-in makes
      an unsaved copy ("TS-inspired copy"); New has optical density and Beer–Lambert only.
      Nothing reaches the session until "Apply and recompute" or "Use as view preset".
    - Driven on S01R1 (offscreen, age 32, processing rate 3.90625 Hz): TS-inspired viewed; a
      copy with a Butterworth low-pass (TS implementation, 0.15 Hz) applied and recomputed 1,367
      samples; saved to a scratch presets folder and listed, selected, under "Saved" in the
      header; Signals showed the copy's filtered Hb. Screenshots checked.
- [x] **M10.7 EMA, Butterworth and linear detrend.**
  - `exponential_moving_average.py`, `butterworth_dspfilters.py` (`ts_implementation` and
    `dspfilters`, a port of DSPFilters), `linear_detrend.py` (exact causal least squares,
    `unverified`, unit tests only),
    each per spec "Method rules".
  - `data` tests: `ema-lp`, `ema-hp`, `ema-lphp`, `bw-lp`, `bw-lp3`, `bw-hp`, `bw-lphp`, `ma_bw` and
    `bw-bp` (`ts_implementation`), from sample 203, within `1e−12 · max|value|`; Butterworth low-
    and high-pass `1e−10 · max|value|`, `bw-bp` `1e−6 · max|value|`.
  - Done (2026-10-30). Every export matches: `ema-lp` 4.9 × 10⁻¹⁵, `ema-hp` and `ema-lphp`
    2.8 × 10⁻¹², `bw-lp` 2.4 × 10⁻¹⁴, `bw-lp3` 2.1 × 10⁻¹⁴, `bw-hp` 3.5 × 10⁻¹¹, `bw-lphp`
    5.2 × 10⁻¹¹, `ma_bw` 1.2 × 10⁻¹³, `bw-bp` 3.3 × 10⁻⁸ (values up to 0.94).
    - The EMA is `verified`; Butterworth's `ts_implementation` too (the low-pass and high-pass
      exports also run with `dspfilters`, whose band-pass has no export: `unverified`).
    - The port was checked against the DSPFilters sources (fetched 2026-10-30): it equals scipy's
      bilinear `butter` for the low-pass, the band-pass and an even-order high-pass. An odd-order
      high-pass is sign-inverted, as DSPFilters' `setOnePole` writes it; the user chose to port
      it as is (2026-10-30), listed as assumed.
    - TS's band-pass: the second section of each pole pair has `b = a` and passes its input, so
      it is left out; the output is the same up to rounding, whatever its values (D7's
      `(1, 1, 0.5)` or the pole pair's).
    - The recursion of each section runs in `lfilter`; the output follows TS's order.
      `per_sample.filter_after_baseline` (the gate, missing samples) is shared by the moving
      average, the EMA, Butterworth and the detrend.
    - Linear detrend: running sums carried into one `cumsum`, so the chunking never changes the
      result; `unverified`, unit tests against a per-prefix `polyfit`.
- [x] **Check that TS's raw-wavelength linear detrend and moving average leave Hb and the filtered
  output unchanged** (2026-10-30). Compared the user-supplied `none-with-raw` export with `none`:
  - `_TSI.ntc` is byte-identical, including its zero baseline prefix. The filtered NTC differs
    only at sample indices 0–202; all HbO, HbR and HbT values from index 203 onward are exactly
    equal (5,734 samples, 20 pairs). No numerical tolerance is needed.
  - Filtered output also equals unfiltered Hb after baseline in both exports. Settings text,
    `.sri`, GLM results, AR orders and protocol are byte-identical.
  - The exports support the code reading that these options affect only the raw display, not
    Beer–Lambert or processed Hb. They cannot independently prove the raw controls took effect:
    the saved settings do not record them. The filtered pre-baseline display values are outside
    this claim; no raw-domain stage is needed. Regression test in
    `processing/test_beer_lambert_ts_implementation.py`.

### M11 GRU, leave-one-run-out, TS comparison

- [ ] **M11.1** Raw-window input spec, resampling to the bundle rate, GRU adapter (`torch` imported
  lazily), architecture registry.
- [ ] **M11.2** `leave_one_run_out`; scoring against `ts_predictions.csv`.

### M12 Response tab

- [ ] **M12.1** HRF, design matrix and GLM (spec: Response); synthetic AR(1) validation.
- [ ] **M12.2** Event average; the Response tab with an empty state when events or a protocol are
  missing.
  - Reuse `core/blocks.py` for boxcars/event windows, `SharedPairs` for the selected pair and
    `PlotView`/`Plot` for fits and event averages (add fills for ± SE when needed). Add Signals'
    “Top response” action to the pair picker.
- [ ] **M12.3** Single-trial GLM betas as features.

### Appearance refresh

- [x] **Firefox-inspired dark theme.** Apply the approved `Main.dc.html` appearance throughout
  the app: cool neutral surfaces, thin violet-to-peach active outlines, static header/progress
  fades and faint checked-pair highlights. Keep data/status colours and interactions unchanged.
  - Extend the pure theme tokens and generated QSS; apply a matching dark Qt palette. Retain
    native tabs/buttons and existing widget interfaces; no dependencies or settings migration.
  - Verify active, focused and disabled rendering and geometry; run the existing app tests and
    full suite. Review all six tabs and control states at 100%, 150% and 200% display scaling.
  - Verified: Ruff clean; 1099 tests pass, including data and local LSL tests (outside the
    network sandbox, with temporary files outside the repository). Offscreen S01R2 screenshots
    and control-state reviews at all three scales are under ignored `outputs/theme-review/`.
    Tabs reserve a 36 px body for the 18 px radius; disabled checks remain distinguishable.

- [x] **Channel palette and outline follow-up.** Fix segmented border gradients by painting
  one path in full control coordinates; give channels their own balanced OKLCH palette without
  changing class/status meanings. Record measured spacing findings for judgement rather than
  applying unreviewed layout changes. Evidence: `appearance-review.md` and ignored review images.
  - Verified: 1103 tests pass, including data and local LSL tests; Ruff clean. Outline
    regression checks pass at 100%, 150% and 200% scaling, including custom theme stops.
    Spacing proposals remain unapplied for the user's judgement.
  - Synchronised the Signals HTML preview's six channel slots with the app palette, including
    both plots, channel swatches, legends and hover details; data and geometry are unchanged.
  - Increased Signals trace widths by 25% (2.5 px coloured, 1.25 px context), with matching
    preview traces. Hover dots, crosshairs and trigger markers retain their existing sizes.
    Verified the rendered plots, 14 Signals checks and the full 1103-test suite; Ruff is clean.

## Definition of done

For every task:

1. Code and tests; `uv run ruff check .` and `uv run pytest` pass. Run the `data` tests locally;
   CI skips them.
2. Every public module, class and function has a docstring; units are in names or docstrings.
3. Behaviour or format changed → spec.md updated in the same commit. New launcher or user-visible
   change → README updated.
4. The task is ticked here, with a one-line note if something was decided or deferred.
5. Ready as one commit (made when the user asks), message in the repo's style: imperative,
   sentence case, no prefix, no period ("Add the window grid and feature extraction").
