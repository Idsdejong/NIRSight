# Implementation tasks and history

The order in which [program specifications](../../program/specification.md) gets built. Each task is sized for one Claude Code session
and one commit. Tick the box when a task is done; add a line under it if something was decided
or deferred.

**Priority:** live classification results first (M0–M6), then the other views, LSL and research
tooling. Every milestone ends with something you can run.

This is the preserved M0–M15 task record. Completed tasks describe their implementation
at that milestone; later tasks can supersede an earlier API, number or format version.
Use [program docs](../../program/overview.md) for current behavior.
Tool paths in this record now follow the completed code separation.
See the [roadmap](../roadmap.md) for current status, and [contributing](../contributing.md#how-to-work-through-this-plan)
for the workflow and [definition of done](../contributing.md#definition-of-done).

Cross-reference key: spec/Engine → [runtime specification](../../program/specification.md);
Processing/Quality/Method rules → [methods](../../program/methods.md);
Decisions → [decisions](../../program/decisions.md); File formats → [formats](../../program/formats.md);
Dataset → [dataset notes](../datasets/finger-tapping-2025.md); Training/evaluation/batch →
[tools](../tools.md); Reference numbers → [reference report](../experiments/reference-run.md);
Response → [M12 plan](response.md). These replace the former sections of `spec.md`.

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
| M12 | Response tab and positions | live event averages, the GLM map and channel table; choose and edit a subject's positions |
| M13 | Dataset-owned BIDS experiments | import a file or capture LSL into a BIDS dataset; replay equals live |
| M14 | Experiment tab | show a run's cues and send its triggers to Aurora and the capture |
| M15 | One recording flow | rehearse a recording against an Aurora simulator with the steps of the real one |

### M0 Groundwork

- [x] **M0.1 Dependencies.** Add `pyside6-essentials`, `pyqtgraph`, `scikit-learn`, `xgboost` and
  `joblib` to the main dependencies (they resolve on Python 3.14: PySide6 6.12, pyqtgraph 0.14,
  sklearn 1.9). Add a `gru` extra with `torch`, and `pytest-qt` to the dev group. Use
  `pyside6-essentials`, not `pyside6`: the full package pulls in WebEngine. Set
  `QT_QPA_PLATFORM=offscreen` in CI. `uv lock`, then check that `import PySide6, pyqtgraph,
  sklearn, xgboost` works.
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
    outside `tools/datasets/` and the launchers.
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
  - `tools/training/models.py` (`MODEL_KINDS` factories for lda, svm, logreg and xgboost;
    fixed seeds; supported identifiers and the inference contract remain in `classify/models.py`) and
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
  - `tools/datasets/finger_tapping.py`: run discovery with its quirks, exceptions, S25 excluded, label
    schemes.
  - `tools/training/training.py`: `TrainingSettings`, `run_windows`, `train_bundle`.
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

Read [UI guide](../../program/ui.md) first. Rules for every task:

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
  - Done: a message bar shows the newest session message. Fonts
    are set in code and colors in the QSS, on the Fusion style; the combo paints its own chevron.
    Offscreen Qt has no fonts: set `QT_QPA_FONTDIR=C:/Windows/Fonts` to render screenshots.
- [x] **M6.2 Classify tab.** `docs/program/ui.md`: Classify. **interface:** `SecondScores.expected`.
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
    noted at the time (six checks, no batch footer, "about" warm-up times, measured lag).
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
- [x] **M6.4 Session tab (file).** `docs/program/ui.md`: Session.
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
- [x] **M6.6 Restart in the transport row.** `docs/program/ui.md`: Transport row.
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
- [x] **M6.8 Protocol editor.** `docs/program/ui.md`: Session. **interface:** the draft and the protocol card's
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
    queue/baseline. S01R1 hover and trigger regressions are frozen (the [reference report](../experiments/reference-run.md#signals-and-quality-ui-regression) records artboard differences).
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
  - Dropped the test exemption and updated layers and working rules.

**Later seams:** Pipeline will set Tab.freezes=False when M10 adds editing. M12 maps read the
source montage (`SourceInfo.montage`; `settings.montage` went in M13.11). Recording model folders
already cover successive slots; simultaneous models, batch labels and Aurora metadata
interpretation remain later work.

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
  - Reference numbers re-frozen with a note in the former specification: 0.784 over 185 s and 16 of 18 blocks at
    215 s, 29 of 31 over the whole run (before: 0.699, 12 of 19, 23 of 31). That is close to the
    earlier "exact trigger times" variant (0.795, 16 of 18, 29 of 31).
  - Tests: the first end for several W, S, D (labels half a step off); awkward floats; margins on
    hand-made triggers; `data`: every label time of all 67 runs is ≥ 0.3 s from a trigger
    (smallest 0.308 s).
- [x] **M9.2 Evaluation and batch.** Spec: Training, evaluation and batch.
  - `tools/training/runs.py` (`PreparedRun`, `prepare_run`); `training.py` in steps (`run_features`,
    `with_classes`, `fit_bundle`; `run_windows` and `train_bundle` chain them, same results);
    `tools/batch/evaluation.py` (`Fold`, `last_run_held_out`, `EVALUATIONS`, `replay`, `RunScores`,
    `run_scores`); `prediction_columns`/`prediction_rows` shared by the recorder and batch;
    `git_dirty` and `package_versions` in `core/provenance.py`.
  - `tools/batch/` (settings, inputs, runner, tables) and the `batch_run.py` launcher, with all output
    files. The batch knows no dataset: the launcher turns runs and label schemes into `BatchRun`s
    and tasks. Candidates (a model kind plus its input) leave room for presets, feature sets and
    the GRU.
  - Tests: `replay` equals a Session exactly, with a filled-in pair; a whole batch on synthetic
    SNIRF runs (every file and column, a left-out run, an error row, byte-identical reruns, a
    batch bundle in a Session giving the batch's predictions); `data`: the batch on S01 gives the
    Session's predictions and the reference numbers (0.826, 29 of 31).
  M9 experiment results and validation are in the [classifier comparison report](../experiments/classifier-comparison.md).

- [x] **M9.3 Comparison report.** Spec: Training, evaluation and batch → Summary.
  - `tools/batch/summary.py`: `summary_markdown(rows, record)` and `summarize(folder)`; `run_batch`
    writes `summary.md` last. Seeds averaged per group; mean ± SD per candidate with chance;
    paired differences against the reference (better / equal / worse, Wilcoxon p from 6 groups,
    exploratory); errors listed. `METRICS` is the extension point (TS joins in M11.2).
  - Tests on hand-made rows: means, SD, seed averaging, paired differences over shared groups,
    lower-is-better metrics, the p rule, no reference, errors, empty values, regenerating from a
    folder.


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
- [x] **M10.4 TS-inspired end to end.** Completed 2026-10-30.
  The [experiment report](../experiments/preset-comparison.md) preserves the task, all export
  checks, regression numbers, reproduction command, full result table and validation scope.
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
  - `app/views/pipeline/`, `app/tabs/pipeline/` per `docs/program/ui.md` and `Pipeline.dc.html`, without the
    GLM card: presets, stage cards with generic parameters, status badges and assumed parts,
    "+ Add stage", the frequency response, Revert, Save as…, Save, "Apply and recompute". No
    stage-order note and no "Open in TS" box (user, 2026-10-29).
  - Done (2026-10-30).
    - Views: `draft` (`PresetDraft`, the edits, field problems, parameter text), `sidebar`,
      `stages`, `response` and `pipeline_view`. Tabs: `editing` (`PresetEditing`), `sidebar`
      and `stage_card`. `PlotView.log_x` and `Curve.dashed` were added for the response.
    - Behaviour (`docs/program/ui.md` "Pipeline"): the draft starts as the view preset. Editing a built-in makes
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

The planned model file is `model.pt`: a `state_dict` plus an architecture name, loaded with
`weights_only=True`. This is a proposed extension to the current sklearn/joblib bundle contract.

- [ ] **M11.1** Raw-window input spec, resampling to the bundle rate, GRU adapter (`torch` imported
  lazily), architecture registry.
- [ ] **M11.2** `leave_one_run_out`; scoring against `ts_predictions.csv`.

### M12 Response tab and positions

Design: [Response and positions plan](response.md), re-planned with the user on 2026-11-03 after
M13; it replaces the earlier M12.1–M12.3. Each task is one commit and leaves `ruff`, `pytest` and
the app working. TS-dependent details follow contributing's "don't guess Turbo-Satori": they stay
open until the export comparison or the user settles them (M12.4).

- [x] **M12.0 Record the design.**
  - [response.md](response.md) rewritten; these tasks; the roadmap row; the Response evidence
    and open questions in [TS replication](../turbosatori/replication.md#response-m12).
  - Done (2026-11-03). New evidence while planning: TS's GLM results and AR orders change with
    its Hb filters, so its GLM reads the filtered signal.
- [x] **M12.1 Epochs.** **interface**
  - `core/epochs.py`: windows from onsets, nearest-sample alignment, pre-onset baseline, complete
    and excluded trials, the live trial, ROI pooling, mean with SD or SE.
  - Tests on synthetic responses: a known amplitude recovered, NaN and excluded trials, the live
    trial, late markers, a window before the first sample.
  - Done (2026-11-03): `EpochWindow`, `epochs`, `pooled`, `average`; the condition rule as
    `core.events.conditions` and `onsets`, shared with the GLM. A trial whose window starts in the
    baseline is excluded ("has missing values"), since Hb is NaN there.
- [x] **M12.2 Response tab: event averages.**
  - `app/tabs/response/` and `app/views/response/` (choice, sidebar, averages, channels): the
    event-averages card, the Channels card with ROI toggles (statistic columns come in M12.5), the
    empty states.
  - `PlotView.fills` and `y_range`; HbO, HbR and HbT theme tokens.
  - Pipeline's `ResponseView`/`ResponseCard` become `FrequencyResponseView`/`FrequencyResponseCard`
    to free the name.
  - Replace the placeholder and its test (`tests/fnirs_analyses/app/tabs/test_tabs.py`); ui.md's
    Response section.
  - Done (2026-11-03). The sidebar has the event-average choices only; the statistic, contrast and
    GLM controls come with M12.5–M12.6. `PlaceholderTab` went with the last placeholder. Until
    M12.5's Map + Channels row, the Channels card sat below the averages: with S01's 48 pairs the
    full-height table pushed them off the page. M12.5 caps its height.
- [x] **M12.3 GLM engine.** **interface**
  - `analysis/response/`: HRF, design (conditions, constant, linear, high-pass set), Burg AR with
    BIC, the prewhitened fit, contrast pages; TS-dependent parameters as settings or constants
    marked unverified.
  - `ResponseSettings` in `SessionSettings`, `SetResponse`, `nirsight.json` `"response"` (schema
    and formats.md), the worker-thread tracker (contributing's thread list), `ResponseStatus` on
    the snapshot.
  - Synthetic validation: known betas recovered; under AR(1) and AR(2) null noise, about 5% of
    channels pass p < 0.05; a condition without onsets stays NaN.
  - Done (2026-11-03). A condition without a block so far has no column (rather than a NaN
    column), so `ResponseStatus.conditions` lists the fitted ones. `"response"` is optional in
    `nirsight.json`, so pre-M12 files still load. `Session(background_fits=False)` fits inside
    `step()` for tests.
- [x] **M12.4 TS GLM comparison.**
  - Decode the export's 15 predictor columns per channel (its protocol has 7 conditions and
    `ProtocolIncludesRest: 0`) and its empty contrast section.
  - A `data` test fitting sport2 `sub-Sub1` Motor run-1 with the export's settings for `none` and
    `default`, against `_GLMResults_TSI.txt` and `_AROrders_TSI.txt`.
  - Settle the open GLM questions from the comparison, asking the user what it can't show; record
    them in TS replication and mark the GLM verified or say what differs.
  - Done (2026-11-03): `tools/turbosatori/glm_exports.py`, `tools.turbosatori.compare_glm` and
    the `data` test. Settled: the 15 columns (7 conditions, 8 confounds); every AR order equals
    TS's (120 of 120). Open and asked: HbR's opposite sign and the export-dependent beta scale;
    the GLM stays unverified ([evidence](../turbosatori/replication.md#response-m12)).
- [x] **M12.5 Map and statistics.**
  - `app/views/montage.py` (patches, projection) with tests; `app/widgets/montage_map.py`.
  - `views/response/statistics.py`: Beta, t, Ch.-Corr., Anti-Corr., conjunction, the corrections
    and the colour scale, with tests (Bonferroni and FDR on known p-values).
  - The Map card, the Channels table's statistic columns, and the sidebar's statistic,
    chromophore, threshold and correction.
  - Done (2026-11-03). The Map and Channels cards share a row above the averages; the table
    scrolls beyond 10 rows (`Table(max_rows=…)`). A correction sets t's minimum to the passing
    channels' smallest |t|. `ResponseStatus.revision` counts fits, so the view can tell two fits
    of the same length apart. The map's `ChannelMark` labels and highlights wait for the editor
    (M12.8). On noise-free synthetic data AR prewhitening has only the model's misfit to whiten,
    so the view tests fit without serial correlation.
- [x] **M12.6 Contrasts.** The conditions table (show; +, −, off), contrast pages and conjunction,
  sending `SetResponse`.
  - Done (2026-11-03): `views/response/conditions.py` (the table and its pure edits of the
    pages), `tabs/response/conditions.py` (the conditions and GLM sections). The GLM settings
    came with it. The tab shows sent settings until a snapshot carries them, or until other
    settings replace them. Rest values can be shown as averages; hidden task conditions drop
    their panels only, not their predictors.
- [x] **M12.7 Positions: card, presets, From file.** **interface**
  - A replace path for the subject's optode files (`formats/bids/write.py`, `session/dataset.py`)
    with the coverage check; `AppFolders.montages`; `tools/datasets/export_montages.py`.
  - `SetPositions` with the recompute; the Positions card with the map and From file….
  - Remove the optode-file row from the import and Connect forms (`TargetFields`,
    `LslSpec.optodes`, `import_file`, `open_capture`).
  - Tests: write and read back; a file that doesn't cover the source is refused and nothing is
    written; the recompute changes Hb; finalising a capture keeps the saved file.
  - ui.md Session section, formats.md, bids-datasets.md's note on the editor.
  - Done (2026-11-03). `formats.bids.write.write_positions` replaces the files that apply (else
    writes the subject's); `read.check_optodes` refuses a file that misses pairs, has gaps or no
    units, naming why (the reader's silent `None` stays for opening a recording).
    `session.dataset.save_positions` checks, writes and reads back; `positions_facts` says what a
    recording's dataset holds. `Session.info` now carries the positions `SetPositions` set, and a
    capture's SNIRF probe follows them (`Capture.set_montage`). The optode argument went from
    `import_recording`, `finalize_capture` and `complete_recording` too; `sport2_to_bids` writes
    the original optode files with `write_positions` after the import. The card sits below the
    cards row; Edit on map… comes with M12.8.
- [x] **M12.8 Edit on map.**
  - `core/montage.py` `with_distance` and `scaled`, tested: the exact distance after a move, the
    knock-on distances, the median after scaling.
  - The editor dialog: channel distance field, move toggle, knock-on preview, table, Scale all.
  - decisions.md (positions editable as distances; the presets folder; the GLM model).
  - Done (2026-11-03). `core.montage` also gained `patches` (the map's layout uses it),
    `other_channels` and `default_end`. The editor's state and view are pure
    (`views/session/positions_editor.py`); a row click in the table chooses the channel, and the
    distance is typed in the field below (the table itself isn't editable). Save goes through
    M12.7's `save_positions` and `SetPositions`.
- **Later:** single-trial GLM betas as features, re-planned with M11.

### M13 Dataset-owned BIDS experiments

Design: [dataset-owned BIDS experiments](bids-datasets.md), accepted 2026-11-02 after two review
rounds. The main aim is a smaller codebase: code nothing replaces is deleted first (M13.3–M13.6),
so later tasks rework less. Each task is one commit and leaves `ruff`, `pytest` and the app
working. M11 and M12 were planned against the bundle, protocol, block and training contracts this
milestone removes; re-plan them after M13.

- [x] **M13.1 Record the design and the plan.**
  - `design_draft.md` became [bids-datasets.md](bids-datasets.md), with the implementation
    decisions folded in and the `.ntc` open point closed. These tasks and a roadmap row added.
  - Done (2026-11-02). The concepts brief stays at the repository root as the design's
    predecessor.
- [x] **M13.2 Move the `.ntc` reader to `tools/turbosatori/`.**
  - `formats/ntc.py` → `tools/turbosatori/ntc.py`, its test → `tests/tools/turbosatori/`.
    Users updated: `verify_exports.py`, `tests/fnirs_analyses/helpers.py`,
    `test_published_ts_exports.py`. The runtime never reads TS exports.
  - Done (2026-11-02), ahead of the deletions at the user's request.
- [x] **M13.3 Delete training, batch, experiments and provenance.**
  - Delete `tools/training/`, `tools/batch/`, `tools/experiments/`,
    `tools/diagnostics/m7_validation.py` and `m8_validation.py`, `tests/tools/training/`,
    `tests/tools/batch/`, `core/provenance.py` and its test, `finger_tapping.LABEL_SCHEMES` and its
    tests, and the boundary test that matches `MODEL_KINDS` to training factories.
  - `tests/fnirs_analyses/helpers.py`: `synthetic_bundle` fits with a test-only function of about
    30 lines (features through `classify.feature_stream.FeatureStream`, labels through
    `classify.windows.expected_classes`, then `SimpleImputer → StandardScaler → LDA`) and saves
    through `save_bundle`. `reference_run` goes.
  - Suspend, with a dated note in [reference-run](../experiments/reference-run.md):
    `app/views/test_classify_reference.py`,
    `session/test_live_session.py::test_reference_recorded_replay_is_exact_at_215_seconds` and the
    training test in `test_replay_headless.py`. The user re-adds training and its tests later.
  - Update `tests/tools/test_imports.py` and `test_boundaries.py`; `render_review.py` drops
    `BUNDLE`.
  - Docs: `tools/README.md`, [tools](../tools.md), the README commands, the tool-layer table in
    [architecture](../../program/architecture.md), the "Model kind" recipe in
    [contributing](../contributing.md).
  - Done (2026-11-02). The suspended tests were deleted rather than skipped, since they import the
    removed tools; `0ccb1cf` holds them and the removed tools. `tools.md` now records where they
    went. The test fit reproduces the old LDA bundle exactly (the synthetic view numbers held).
- [x] **M13.4 The recorder writes only SNIRF.** Before M13.5, because the recorder uses
  `save_preset`.
  - `recorder.py` drops `session.json`, `messages.csv`, the protocol/preset/montage sidecars and
    the `model_<n>_<bundle>/` folders with `predictions.csv`. `RecordingSlot` drops its message,
    prediction and model arguments, and `Session._recording_snapshot` goes.
  - `classify/predictions.prediction_columns` and `prediction_rows` go if nothing else uses them.
    `StartRecording` and the late start stay until M13.13.
  - Tests: `test_recorder.py`, the recording tests in `test_live_session.py`. Docs: spec
    "Recording", "Recording folders" in formats.
  - Done (2026-11-02). The recorder takes the raw history, triggers and montage instead of a
    snapshot; `prediction_columns`/`prediction_rows`, the session's list of every model loaded
    and `MessageLog.history` (kept only for `messages.csv`) went too.
- [x] **M13.5 Delete the preset catalogue.**
  - Delete `app/preset_files.py`, `app/saved_presets.py` and their tests, `AppFolders.presets`,
    the header preset combo, the Pipeline sidebar's preset list and New/Rename/Delete/Save/Save
    as… with their dialogs, `PresetDraft.path`/`.saved`/`.built_in`, `new_draft`, `file_draft`,
    `unique_name`, `load_preset`/`save_preset`, `copy_preset`/`rename_preset`,
    `Preset.copied_from`, `Snapshot.presets` and the matching re-exports in `session/presets.py`.
  - The Pipeline tab edits a draft of the session's view preset: stage edits, **Apply**
    (`SetViewPreset`), **Revert**, and **Start from** Reference or TS-inspired (`BUILT_IN_PRESETS`
    re-exported by `session/presets.py`).
  - Docs: the Preset section of formats (embedded only), the Pipeline section of ui, the
    `presets/` lines in usage.
  - Done (2026-11-02). The sidebar became "Start from"; the first edit that changes a built-in's
    stages names it "<name> (edited)", since presets can no longer be renamed. Starting from a
    built-in replaces the draft without asking: nothing is saved to lose. The Pipeline tab no
    longer reports unsaved changes on close.
- [x] **M13.6 Delete the processing defaults.**
  - `beer_lambert_ts_implementation.py`: delete `distance_source`, `fixed_distance_cm` and the
    fixed branch. A missing age raises `StageUnavailable` naming it, instead of `or 0`.
  - Update the "unknown, taken as 0" texts (`session.py`, `views/session/method_settings.py`) and
    the `processing/base.py` docstring.
  - Tests: the TS tests pass an age; `test_session.py` and `test_model_slot.py` expect
    unavailable taps until an age is set. Docs: methods, the TS choices in decisions, overview.
  - Done (2026-11-02). Without an age a TS model is blocked by the bundle checks, naming the
    missing age; `synthetic_bundle` takes an age for TS presets. Old bundles whose preset holds
    `distance_source` no longer load; M13.8 replaces the format anyway.
- [x] **M13.7 Markers and blocks.** **interface**
  - Add `core/events.py`: `Marker(time, value: str)`; `MarkerLog` (`add(times, values)`, a cached
    `markers` tuple whose identity holds until a change, which the model slot's cache relies on);
    `Block(start, end | None, value)` and `blocks(markers, end)`, the one block rule; `Role`,
    `MarkerEntry(value, name, role)` and `MarkerMap` (`entry`, `name`, `role`, `display`,
    `values_with_role`, `translate`, `to_dict`/`from_dict` as
    `{"3": {"name": "thumb", "role": "task"}}`).
  - Delete `core/triggers.py`, `core/blocks.py`, `core/protocol.py`, `app/protocol_files.py` and
    `protocols/`.
  - `core/baseline.py`: `ProtocolBaseline` → `BaselineMarkers` (`baseline_markers`), ending at the
    first strictly later non-baseline marker; `resolve(rule, first_time, markers, marker_map)`.
  - String values end to end: `Chunk.marker_values` (including `empty()`), `sources/file.py`,
    `sources/lsl.py` (string and numeric streams: whole numbers as `"3"`, others `repr(float)`),
    `session/intake.py` (`MarkerLog`, attribute `markers`), `Recording.markers` (stable sort,
    `stim_names` goes), `formats/conditions.py` (name else number), `nirs.py`, `snirf.py`,
    `snirf_writer.add_markers` (one stim group per value), `recording_slot.py` until M13.13.
  - `SessionSettings.protocol` → `markers: MarkerMap`; `SetProtocol` → `SetMarkers`.
  - Classify: `tasks.py` keeps only `Classes` as `(name, labels)` with `index_of(label: str)`;
    `expected_classes`, `trigger_in_force` and scoring take translated markers; `score_blocks`
    uses `core.events.blocks`; the model slot turns scoring off with a message when no marker
    translates to a class label; `bundle.json` gets `classes: [{name, labels}]` and loses
    `protocol_name`.
  - App: the Protocol card becomes a **Markers** card (value · name · role grid, unmapped values
    seen in the recording, add/remove row; a valid edit sends `SetMarkers` at once). The file
    combo, file buttons, Duration and Group columns and unsaved-changes prompts go. Update
    `formatting`, `colors.py`, the classify views (`now.py` keeps the warm-up estimate only for
    `FirstSeconds`), signal shading with `blocks(markers, end=newest)`, the session views and the
    header chip.
  - The data tests import `MARKERS` from `tools/datasets/finger_tapping.py`; `analyses_app.py`
    and `replay_headless.py` hold an inline `MARKERS` until M13.11.
  - Tests: `core/test_events.py` (block rule, translate, dict round trip); baseline cases
    (consecutive baseline markers, a later baseline marker after a task marker, a same-time
    non-baseline marker); named conditions and LSL text markers; **chunk-size invariance** over a
    synthetic recording with the test model in packets of 1 sample, 0.25 s and the whole file
    (taps, quality, predictions and scores identical).
  - Docs: formats (marker map, condition rule), spec (settings, commands, task and classes,
    blocks), overview, the data-agnostic rule in contributing.
  - Done (2026-11-02). The Session tab's card is "Markers", and with nothing left to save the
    window no longer asks before closing (`unsaved_changes` and `confirm_close` went). Two values
    may share a name. Scoring no longer needs a marker stream: markers already named like a class
    label score without a map. The Signals trigger card, the strip row and the header chip are
    "Markers"; `marker_in_force` replaces `trigger_in_force`. `bundle.json` is version 2.
- [x] **M13.8 Models.** **interface**
  - Add `classify/model.py` (about 120 lines): `ModelInfo` (header; `name`, `classes`,
    `algorithm`, `feature_input`, `window`, `sfreq`, `wavelengths_nm`, `preset`, `baseline_rule`,
    `training_recordings`), `Classes`, `Model(info, estimator).predict_proba` (one row, feature
    count checked), `load_model(json_path)` (`<stem>.json` + `<stem>.joblib`) and
    `save_model(json_path, model)`, which refuses an existing file.
  - Delete `classify/bundle.py`, `tasks.py`, `models.py` and `MODEL_KINDS`; `TrainingFile`,
    metrics, seed, `git_commit`, `created`, `protocol_name`.
  - `LoadBundle` → `LoadModel(path)`; factory `bundle=` → `model=`; `check_bundle` →
    `check_model` (same six checks); `live.py`, `model_slot.py`, `ModelStatus` (`info`, `path`),
    `status_line.py`. "Load model…" opens a `*.json` until M13.11.
  - Tests: `helpers.fixture_model` uses `save_model`; `test_bundle.py` → `test_model.py`. Docs:
    Bundle → Model in formats, spec checks and messages, Classify in ui.
  - Done (2026-11-02). `expected_classes` moved to `scoring.py` (it needs `Classes`, and
    `model.py` needs `WindowSpec`). The sidebar shows the algorithm; the messages are "Model ⟨name⟩
    loaded: rest vs task, lda" and "Model checks pass". The launchers' `MODEL` points at
    `models/<name>.json`, and `models/` is ignored by git until M13.11 moves models into datasets.
- [x] **M13.9 BIDS reader and writer.** **interface** `formats/bids/`, not wired into the app yet;
  only `core`, the SNIRF/`.nirs` formats and the standard library.
  - `paths.py`: entity parse/build (`sub`, `ses`, `task`, `acq`, `run`; new runs as `run-NN`),
    `dataset_root`, `recording_path`, `capture_path`, `next_run`, `list_recordings`, and
    `find_sidecar` (walks every ancestor to the root; first folder with an applicable file wins;
    two in one folder raise `ValueError`; no JSON merging).
  - `read.py`: `read_bids_recording(path)`: samples from `snirf.py`; markers from `events.tsv`
    (`onset`, `value`; no `value` column raises naming the file) at `first sample time + onset`;
    the montage from `optodes.tsv`/`coordsystem.json` in mm; the age from `participants.tsv`
    (`n/a` → `None`). `Recording` gains `participant_age_years`.
  - `write.py`: `create_dataset` (description, participants files, `.bidsignore`, derivatives
    description); `import_recording(source, target, *, age, optodes, names)` and
    `finalize_capture(capture, *, age, optodes, names)`: refuse an existing SNIRF, write the
    missing sidecars, put the SNIRF in place last (copy, `.nirs` conversion, or move);
    `complete_recording` writes whichever of `events.tsv`/`.json`, `channels.tsv`, the subject's
    optode files and the participant row is missing. `events.tsv`: `onset` with `repr`,
    `duration` by `blocks()`, `trial_type` = `names.get(value, value)`, `value`.
  - Validator: the official one as a dev dependency (`bids-validator-deno`; check it installs on
    Windows with Python 3.14, else `deno run -A jsr:@bids/validator`). Its test, skipped without
    the executable, runs on a SNIRF import with positions and a `.nirs` import.
  - Tests: `formats/bids/test_{paths,read,write}.py`; round trip of samples, markers, montage and
    age, including a recording whose first sample is at 100 s; a finalize that fails while writing
    sidecars leaves the capture, and a retry completes it; never overwrite; `find_sidecar`
    doesn't shadow a shared file; `next_run`; no `value` column rejected.
  - Docs: a "BIDS dataset" section in formats in place of recording folders.
  - Done (2026-11-02). `bids-validator-deno` 2.4.1 installs on Windows with Python 3.14; on the
    test dataset it reports no errors, only recommended fields. Also `tsv.py` for the TSV files.
    `read_bids_recording` completes the missing files itself, and `complete_recording` also writes
    `nirs.json` (a required file), so a recording placed in a dataset by hand reads and validates;
    import and finalize add only the `scans.tsv` row (acq_time from the SNIRF tags). A given
    optode file is copied with its `coordsystem.json`, so fields like landmarks survive.
    `SnirfWriter` accepts no creation time (`unknown`, for converted `.nirs` files), and
    `snirf.read_measurement_time` reads it back. SNIRF keeps one stim group per value, so markers
    at one time come back grouped by value. The recording-folder section stays until the capture
    replaces the recorder (M13.13). `helpers.write_nirs` moved out of `test_nirs.py`.
- [x] **M13.10 Sport2 through the importer.**
  - `tools/datasets/sport2_to_bids.py` (constants: source and target): `create_dataset`, then
    import each subject's SNIRF with that subject's `optodes.tsv`/`coordsystem.json` and the
    names from `finger_tapping.MARKERS`. Carry over `participants.tsv`/`.json` whole, the
    `dataset_description.json` fields, `optodes.json`, extra `nirs.json` keys, `scans.tsv`
    `acq_time`, `sourcedata/` and the in-folder `.nirs` exports. Print a loss report of every
    original file's destination and every missing JSON key or TSV column.
  - Run until the report shows no unexplained loss, run the validator, then move the original
    to `data/raw/Sport2FingerTapping` by hand. Point `TS_SOURCE` in `tests/conftest.py` at it;
    delete `tools/turbosatori/audit_sport2.py`.
  - Done (2026-11-02). The run carried every original file and lost no JSON key or TSV column;
    the validator reports no errors (705 warnings: recommended fields, and the original
    `optodes.json` redefining x, y and z). The original numbers each subject's only run by the
    subject (`sub-Sub9` has `run-9`), so runs are numbered per subject from `run-01`. Its
    `events.tsv` holds one row of zeros and is written again from the stim groups; null
    `participants.json` descriptions are filled. A test converts a one-subject dataset shaped like
    Sport2. Moving the original to `data/raw/` is left to you; until then the 17 data tests that
    read `TS_SOURCE` skip.
- [x] **M13.11 Dataset context.** **interface**
  - Add `session/dataset.py`: `DatasetConfig(task, settings, model)` ↔ `nirsight.json`
    (`schema_version` 1, `task`, `markers`, `baseline`, `processing: {pipeline,
    sample_rate_hz}`, `quality`, `model`); `load_config` (missing file written with defaults,
    unknown version an error), `save_config` (temp file + replace), `list_datasets`, `models`,
    `model_path`, re-exports of the `formats.bids` functions the app needs.
  - `open_session(FileSpec)` uses `read_bids_recording`. `SourceInfo` gains
    `participant_age_years`; `FileSource` fills montage and age; `Session._context()` reads both
    from `info`. `SessionSettings` loses `montage` and `participant_age_years`; `SetMontage`,
    `SetParticipantAge` and the montage precedence go.
  - App: one data root with `bids/`; dataset combo, "New dataset…", recording list and Open in
    the Session sidebar; Method settings keeps only the processing rate; the model combo lists
    `derivatives/nirsight/models/*.json` plus None; the header shows dataset and recording.
    `MainWindow` saves `nirsight.json` when `snapshot.settings` (by identity) or the model path
    changes, and once more before closing or switching datasets.
  - Launchers keep only `DATASET` and `RECORDING`.
  - Delete `montages/`, the launchers' `MARKERS`, `export_montage.py` and its test,
    `app/montage_files.py`, the montage card and view, the montage JSON format and name, the SNIRF
    montage tags, `formats.montage_from_recording`, the age field and `AGE_UNSET_NOTE`, the
    `bundles/` paths and stale `.gitignore` entries.
  - Tests: `session/test_dataset.py`; the factory opens a recording from a temporary dataset;
    `app/conftest.py` builds a temporary dataset with `import_recording`.
  - Docs: usage, overview, Session in ui, spec "Factory", the app row in architecture.
  - Done (2026-11-03). `open_session(FileSpec)` refuses a file in no dataset (`ValueError`), and
    `read_bids_recording` refuses a name that isn't `…_nirs.snirf`; tests and tools replay a
    `Recording` with `file_session`. The model combo replaces "Load model…" (None stops a running
    model), lists `derivatives/nirsight/models/*.json` again each time it opens, and is off for a
    source in no dataset. The Session sidebar keeps **Open file…** for a dataset file elsewhere;
    outside files wait for the import form (M13.12). The window derives the dataset from the
    recording's path, skips saving the first snapshot of a session (what was loaded), and keeps
    the task from the loaded config. `replay_headless.py` keeps `SPEED` besides `DATASET` and
    `RECORDING` (it has no transport row); both default to `data/bids/finger-tapping-2025`
    (S01R2), imported from the published `.nirs` files as usage describes. The participant's age
    shows in "What the source provides". `AppFolders` is the data root (`bids` under it) and the
    recordings root. `import_recording`, `finalize_capture` and `complete_recording` take relative
    targets (a bug found on the first real import). Until M13.13 a stream has no positions.
    `models/` and `bundles/` left `.gitignore`; models live in datasets under `data/`.
- [x] **M13.12 Import form.**
  - Opening a file outside `data/bids/` shows a dialog: dataset (or "New dataset…"), subject, run
    (`next_run`), age, and an optode file only when neither the subject nor the SNIRF has
    positions. **Import** calls `session.dataset.import_file`, then opens the new recording; an
    existing target shows an error in the message bar.
  - Add `app/views/session/import_form.py` (pure view model) and
    `app/tabs/session/import_dialog.py`. Tests: the view model and a `qt` smoke test. Docs: usage,
    ui.
  - Done (2026-11-03). **Open file…** (starting in `data`) opens a recording of a dataset under
    `data/bids` directly and imports any other file, including a dataset file elsewhere. The
    fields of a new recording (subject, run, age, optode file, the recording's name and what is
    missing) are `app/tabs/session/target_fields.py` over the pure `target_view`, so the stream
    capture (M13.13) reuses them. `session.dataset` gained `SubjectFacts`/`subject_facts` (task,
    runs taken, subject positions, participant row and age), `has_positions` and `import_file`;
    `formats.bids` gained `taken_runs` and `read_participant`, `MarkerMap` gained `names()`. A
    known participant's age is shown and kept; a taken run keeps Import off and names the free
    one. `TabContext.report` puts the app's errors in the message bar.
- [x] **M13.13 LSL capture.** **interface**
  - `LslSpec(stream, markers, recording, age, optodes)`; `record_to` goes; an existing target is
    refused. `LslSource.open(..., montage=, participant_age_years=)` fills `SourceInfo`.
  - Add `session/capture.py` (about 50 lines) in place of `recorder.py` and
    `session/recording_slot.py`: a `SnirfWriter` at `capture_path(recording)` with the subject as
    `SubjectID`; each step writes new raw rows and the markers `Intake.receive` returns; flushes
    every second of data; reports path, seconds, samples and markers; write errors propagate.
  - `session/runner.py`: `_run` closes the session when a step raises and keeps the error;
    `Session.close` is idempotent.
  - Delete `StartRecording`, `StopRecording`, late start and backfill, the recording card and
    view, Reconnect, and the `recorder` row in `test_layers.py`.
  - App: subject, run, age and optode fields on the streams card (Connect disabled without
    dataset, subject and run); **Stop** (close, `finalize_capture`) and **Discard** (close,
    delete). Closing the app or opening another source while capturing counts as Stop.
  - Tests: **LSL → BIDS → replay** with a scripted `"lsl"` feed and the test model (identical raw
    samples, markers, taps and predictions; replaces
    `test_recording_replay_predictions_are_exact`); an `lsl`-marked variant with a real outlet;
    Discard; an existing target refused; a failing capture writer stops the run, closes reader
    and writer, keeps the error and leaves a partial file that can be opened and discarded; the
    validator test covers a finalized capture.
  - Docs: spec "Recording" → "Capture", Live input in usage, Session LSL in ui.
  - Done (2026-11-03). `LslSpec(stream, markers, recording, age=None, optodes=None)`;
    `factory.open_capture` refuses an existing recording or capture before opening the stream,
    then sets the montage and age on the opened source's `SourceInfo` (the montage needs the
    stream's channel names, so `LslSource.open` itself stays unchanged) and creates the
    `Capture`; a writer error closes the stream. `Intake.receive` returns the markers it added.
    `find_lsl_spec` went (no user since the launchers lost `STREAM`), and so did
    `AppFolders.recordings` and the `recordings/` ignore entry. `session.dataset` gained
    `finish_capture` and `discard_capture`; the window finalizes on Stop, on opening another
    source and on close, opens the finalized recording at its end, and keeps Stop and Discard
    enabled after a failed run. The dataset combo shows for both source kinds; the streams card
    reuses `TargetFields` from M13.12. The validator test now finalizes a capture written by
    `Capture` (with a negative onset).
- [x] **M13.14 Final sweep.**
  - Grep for `bundle`, `protocol`, `montage file`, `preset file`, `record_to`, `StartRecording`,
    `trigger` (as a name) and `duration_seconds`; fix code and wording.
  - Docs: architecture (components, layers, flow), contributing (rules, recipes, "never commit …
    models"), `src/fnirs_analyses/CLAUDE.md`, `README.md`, `docs/README.md`,
    roadmap. Check `ALLOWED`/`RESTRICTED` in `test_layers.py`.
  - End to end: Sport2 with mapped markers and Hb available; import S01R1 `.nirs` (never S25)
    into a new dataset and validate; capture a `fnirs_streaming` replay stream, Stop, and compare
    replay with live; Discard leaves no files and keeps the run number free.
  - Done (2026-11-03). The originals moved to `data/raw/` (the published `.nirs` set and its
    SNIRF copies, the TS exports, Sport2), so the test paths, `verify_exports`, `render_review`,
    `fnirs_streaming`'s replay stream and the docs point there; all 44 `data` tests run again.
    Leftover words renamed: "trigger" in runtime comments and test names, "protocol" and
    "bundle" in two test strings and two doc sentences; `Protocol` (typing), the refused old
    format names in tests and `Recording.duration_seconds` stay. `bundles/` (a pre-M13.8 bundle
    committed by accident after M13.11 dropped its ignore entry) is untracked and ignored again.
    Contributing gained BIDS-file and source-kind recipes. End to end, by script against the
    real data: Sport2 sub-Sub1 with the finger-tapping marker map (1 as baseline) has 20 pairs
    with positions and an Hb tap, baseline 0–30 s; S01R1 imported into a new dataset validates
    with 0 errors (37 warnings) and replays to the reference status line; 40 s of
    `fnirs_streaming`'s replay of S01R1 captured into run 2, stopped and replayed gives identical
    taps, markers and baseline flags, and the validator still finds 0 errors; a discarded capture
    leaves no file and run 3 stays free. The app starts offscreen on the launcher's recording.

### M14 Experiment tab

The stimulus screen for the own recording ([protocol](../../../reports/own-recording-protocol.md)):
a setup screen and a cue screen that sends a trigger to LSL on every change, with the run design
as data in the dataset. The interface (the three questions, the files and signatures) was agreed
in plan mode before any code, and the user asked for M14 in one go, a commit per task. Behaviour:
[specification](../../program/specification.md#stimulus), [UI](../../program/ui.md#experiment-m14),
[formats](../../program/formats.md#file-formats).

- [x] **M14.1 Run designs and the draw** (`core/stimulus.py`): `Phase`, `Gap`, `RunDesign`,
  `StimulusConfig` (JSON with format and version), `Step`, `draw_run`, `onsets`, `due_steps`,
  `pair_counts`, `balanced_seed`.
  - Done (2026-11-16). Gaps are whole steps (1 s) between their bounds, uniform: the label timing
    decision needs markers on whole steps after the baseline, and the protocol said only
    "uniform". About 1 seed in 120 balances a session of three random runs, so the seed is
    searched, not redrawn by hand.
- [x] **M14.2 Trigger outlet, designs file and run log** (`sources/trigger_outlet.py`,
  `session/stimulus.py`).
  - Done (2026-11-16). Same-host marker selection now skips streams of more than one channel:
    Aurora's two-column echo (`NIRStarTriggers`) could be picked and every marker dropped
    without a visible error. `.bidsignore` lists `stimulus.json`. A trigger looped back through
    the session's marker inlet arrives at the time `send` returned, within the clock
    correction's microseconds.
- [x] **M14.3 The own NIRSport2 dataset** (`tools/datasets/failed_attempt_own.py`): the marker map
  (2 pause, ignore; 9 rest, the cued rest trials, rest) and the designs (random, pilot, fixed
  order, resting state).
  - Done (2026-11-16).
- [x] **M14.4 Theme tokens and the view model** (`stimulus_bg`, `stimulus_text`, `stimulus_px`;
  `app/views/experiment.py`).
  - Done (2026-11-16).
- [x] **M14.5 The tab** (`app/tabs/experiment/`): the setup page and sidebar, the cue panel in the
  tab or full screen on a monitor, the run player, the `TABS` entry.
  - Done (2026-11-16). The plan's "if time allows" items are in: after a run, "the session
    received 49 of 49" (the growth of the session's markers against the triggers sent, while the
    capture is the same), and a balance line on the setup screen instead of a pair-count table.
    The tab module was split (designs, pages, run, screen, sidebar) to stay near 300 lines.
    Dry run without the device, by script (offscreen, a synthetic 10 Hz `S1_D1` stream for the
    data, the tab's real outlet as the session's marker stream, one capture per design): the
    pilot (25 steps) and the fixed-order run (33 steps) completed, every trigger reached
    `events.tsv` with its value and at its LSL time, and each went out at most 6 ms after its
    planned onset. Not checked there: the second monitor and Esc's question, which need a
    display (the unit tests cover abort).
- [x] **M14.6 Shuffled rounds.** `RunDesign.shuffle` becomes `order` (`TrialOrder`: listed,
  rounds, shuffled); "rounds" shuffles each round of the listed order on its own, so every
  condition comes once before any comes again. `required_pairs` sets the balance rule: a
  condition after itself counts only for "shuffled" with `max_in_a_row` 2 or more. The setup
  summary names the order. `stimulus.json` and the stimulus log go to version 2, with no reader
  for version 1.
  - Done (2026-11-16). Asked for on the recording day, after the question whether every finger
    comes once a round. The own dataset's random and pilot designs use rounds with
    `max_in_a_row` 1 (never the same cue twice in a row); its version 1 `stimulus.json`, unedited
    and with no recording yet, was deleted and written again by the tool. A test pins the
    "shuffled" draw, which is unchanged. For three rounds runs 114 of 1000 seeds balance (seed 10
    is the first from 1).

### M15 One recording flow

A rehearsal on the recording day showed the flow around M14 was fragile: the trigger stream had
to be opened before Discover, "same host" could pick the replay's `Aurora Triggers`, a wrong
marker stream cost a Discard and a new Connect, the replay needed edited constants and Enter, and
Aurora's documented layout (a frame counter, HbO and HbR beside the raw columns) would fail the
capture's channel check. Decided with the user in plan mode: the replay becomes an Aurora
simulator, the trigger stream opens by itself, Start is blocked rather than asked about, and the
reader takes Aurora's layout last.

- [x] **M15.1 The trigger stream opens by itself** (`app/triggers.py`, `TabContext.triggers`):
  one outlet for the app; the Experiment tab opens it once the dataset has run designs (the
  Open button goes); the marker mode "Experiment tab's triggers", the default for such a
  dataset, opens it and Connect reads it without a discovery (`TriggerOutlet.stream`).
- [x] **M15.2 Start is blocked** while a capture runs that doesn't read the trigger stream; the
  note says to Discard and Connect again. Without a capture a dry run starts.
  - Done (2026-11-16), with M15.1 in one commit.
- [x] **M15.3 Aurora's layout** (`core/channels.py`, `sources/lsl.py`): `S1-D1:760` and
  `S1 - D1 760` parse; a stream that mixes raw wavelength columns with others is read as its raw
  columns only, and the rest is counted as ignored.
  - Done (2026-11-16). The rule is generic, not Aurora's: any stream with some raw wavelength
    columns. Aurora's real labels are still unobserved; the lab record says what to check first.
- [x] **M15.4 The Aurora simulator** (`fnirs_streaming/replay_stream.py`): Aurora's data stream
  layout, Trigger In, the `NIRStarTriggers` echo and a trigger file; starts at once.
  - Done (2026-11-16). By script, without the GUI: the simulator on 20 s of the Sport2 file
    (81 columns), the program's `LslSource` on it with its own trigger outlet as the markers. The
    source kept 40 columns and ignored 41; four triggers reached the session at their send
    times and the simulator at frames within 0.041 s of them. Two programs with the same stream
    name on one computer (an app and a test both opening `Trigger`) make a reader pick either;
    usage says to run one copy of each.

### Found along the way

- [x] **A flaky seek test.** `test_factory.py::test_a_session_can_start_paused_at_a_position`
  failed now and then with `newest_time` at 39.75 s where 59.75 s is expected.
  - Done (2026-11-04). A bug in the snapshot, not the test: a step read the feed status early but
    the snapshot read the progress at its end, so while the step processed, the reader could finish
    the seek and the snapshot showed a seek that was over with no backlog, samples short. The step
    now reads the progress and then the feed status together (`stream_status` takes a `Progress`),
    and the reader polls and queues under one lock, which closes the same gap between its poll and
    its queue. The app could show "Paused" instead of "Seeking" for one tick; nothing else read it.
