# Module layout from the implementation plan

This detailed layout records the M0–M12 implementation design, including modules that
may still be planned. It is not a claim that every listed module exists. The current
[architecture and enforced layers](../../program/architecture.md) are separate.
The old package-local `docs/` entry has been replaced by repository-level `docs/program/`
and `docs/development/`. Training and batch paths below are the pre-migration locations;
the [completed code separation](code-separation.md) maps those paths to `tools/`. This historical
tree is retained as design evidence; use that map and the architecture for current paths.

## Package layout (target)

```
src/fnirs_analyses/
  CLAUDE.md                    coding rules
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
