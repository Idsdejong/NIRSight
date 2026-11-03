# Dataset-owned BIDS experiments in NIRsight

* **Author:** Claude, with the project owner
* **Status:** Accepted on 2026-11-02; implemented as [M13](implementation.md#m13-dataset-owned-bids-experiments), complete on 2026-11-03. One deviation: `LslSource.open` takes no positions or age; the factory sets them on the opened source's `SourceInfo`, since the pairs need the stream's channel names (M13.13).
* **Date:** 2026-11-02
* **Predecessor:** [Concepts brief](../../../concepts_brief.md)

## Overview

NIRsight is a live analysis program for experienced researchers. This rework makes a BIDS dataset under `data/bids/<dataset>/` the only place the program works in. It uses the change to remove the old global libraries (montages, protocols, presets, bundles) and the code built around them. **The main aim is a smaller, simpler codebase.**

Data enters from a file or from an LSL stream. Both produce the same samples and events and go through the same processing, so replaying a recording gives the same output as the live run that produced it.

A file from outside `data/bids/` is copied into a new or existing dataset. The user picks the dataset, subject and run. The program writes the SNIRF and its BIDS files and opens the recording from there. Settings are adjusted in the program afterwards.

## Decisions

| Question | Decision |
|---|---|
| Where configuration lives | A fact about a subject or recording lives in the BIDS file the format defines for it. It is set when a recording is added or a stream connected, and read back from there. `nirsight.json` holds only program settings that BIDS has no place for. No arbitrary defaults fill gaps: a missing fact makes the feature that needs it unavailable. |
| Run numbering | Every new recording gets `run-NN`, prefilled with the next free index for that subject and task. No dataset-wide run policy. |
| Settings history | None. A dataset keeps its current program settings in `nirsight.json`, overwritten on change. No per-run snapshots, no result records. Researchers who need reproducibility note their changes themselves. |
| Live outputs | Only the recording (SNIRF + BIDS files) is saved. Predictions, scores and quality appear live and aren't stored. |
| Marker meaning | Events are stored as raw marker values. The dataset's marker mapping (value → name, role), edited in session settings as today, translates a value whenever it's used. A mapping change applies at once to every marker, old and new. |
| Event durations | None configured. Every marker lasts until the next marker begins; the last lasts until the recording ends (live: still running). Shading, baseline, scoring and views all use this one rule. Durations in SNIRF stimuli or `events.tsv` are ignored. |
| Missing BIDS files | BIDS wins. If a BIDS file is missing but the SNIRF or LSL stream holds the information, it is written to BIDS once, and the program always reads from BIDS. This applies to events and optodes alike. |
| Optode positions | From the BIDS optode files. If none exist: positions embedded in the SNIRF, else a BIDS `optodes.tsv` + `coordsystem.json` the user provides in the import/Connect form. No fixed-distance default. Without positions, Hb conversion is unavailable and optical density and quality still work. A position editor comes later. *Since M12.7 the forms no longer ask for a file: Session's Positions card sets positions from a file or preset, and M12.8 edits them as distances ([positions plan](response.md#positions-session)).* |
| Participant age | An optional field in the import/Connect form, written to `participants.tsv` and read from that row. Never a program setting. |
| BIDS reading and writing | The project's own small reader and writers; no MNE-BIDS. The official BIDS validator, run in a test, is the authority on whether the output is valid. |
| Outside files | Import treats every file from outside `data/bids/` as raw: BIDS sidecars around it are ignored. A valid BIDS dataset is used by placing it under `data/bids/`. |
| Models | `derivatives/nirsight/models/<name>.joblib` with a `<name>.json` sidecar; the model selector lists that folder. |
| Error handling | Users are experienced. Check what prevents data loss (never overwrite an existing recording, stop a capture whose writes fail). Leave the rest to plain exceptions shown in the message bar. No recovery flows, locks or transactions. |
| Existing data | Sport2 is converted into `data/bids/sport2/` with the normal importer, through a launcher that carries over everything the dataset supplies (positions, participants, sidecar fields, source data) and reports anything not carried over. The published `.nirs` set is out of scope and will later go through the normal import. |
| Turbo-Satori `.ntc` exports | The runtime never reads them. The reader lives in `tools/turbosatori/ntc.py`, next to the audits and tests that compare with Turbo-Satori. |

## Goals

1. **One data path for file and LSL.** Both sources emit the same `Chunk` of samples and events, on the source clock. Everything after the source is shared.
2. **Replay equals live.** The same samples, events and settings produce the same output, however the samples are chunked.
3. **The dataset is the working context.** Recordings, BIDS metadata, program settings and models live under `data/bids/<dataset>/`.
4. **Read and write BIDS.** Load existing BIDS datasets, and write valid BIDS recordings from imports and LSL captures.
5. **Simple import.** Copy or convert an outside file into a dataset once; then it's an ordinary recording.
6. **Smaller codebase.** Delete the old libraries, the protocol system, the preset catalogue, the late-start recording path, arbitrary processing defaults and incompatible tools. Where an existing abstraction fits (`FileSpec`, `SourceInfo`), no new one is added.

## Non-goals

* Reproducible experiment records: settings snapshots, analysis/result records, provenance enforcement or held-out evaluation checks.
* Recovery machinery: staging transactions, pending-import state, write locks, revision checks or retry flows.
* General BIDS support: only NIRS, and only the BIDS files the program reads (see [BIDS boundary](#bids-boundary)).
* Carrying BIDS metadata over from outside files on import.
* An optode position editor in this version.
* Configured event durations, or editing events in the program.
* BIDS datasets whose `events.tsv` has no `value` column.
* The published finger-tapping dataset and its demographics workbook.
* Rebuilding a training tool. Models are produced outside the program for now; training code and its tests will be re-added later.

## Technical plan

### One data path

The current code already has the right shape: `Source.poll() -> Chunk`, a `ChunkFeed` that hands chunks to the session, and an `Intake` that puts them on the session time axis. Processing is causal and the classifier's window grid follows sample time, so chunk size doesn't change the output. The rework keeps this, including how markers work today: they're stored raw and translated when used.

```mermaid
flowchart LR
    LSL[LslSource: stream markers] --> C[Chunk: samples + markers]
    File[FileSource: onset + value from events.tsv] --> C
    C --> Intake --> Session[Processing · quality · model]
    Map[marker mapping in nirsight.json] -.translates when used.-> Session
    Intake -->|LSL only| Cap[Capture: SNIRF with embedded markers]
    Cap -->|Stop| Fin[finalize into BIDS, writes events.tsv]
    Cap -->|Discard| Del[delete capture]
```

* **A marker is time + value**, as a trigger is today. Values become strings, because LSL markers can be text. A numeric LSL marker that is a whole number is written without a decimal part (`3`, not `3.0`); any other number as Python's `repr` of the float.
* **One events module.** `core/events.py` replaces `core/triggers.py`, `core/blocks.py` and `core/protocol.py`. It holds `Marker`, a time-ordered `MarkerLog`, `Block` with the block rule, and the marker mapping (`MarkerMap`, replacing `Protocol`).
* **The mapping translates at use time.** Each entry is `value -> {name, role}` with the existing roles: baseline (for the `baseline_markers` baseline), rest and task (colouring and task shading), and ignore. Views, baseline and scoring look a value up when they need it. An unmapped value is shown as its raw value and has no role.
* **One block rule**, in `core/events.py`: a marker's block runs from its onset to the next strictly later marker of any value. Markers at the same time share that end. The last block runs to the end of the recording, or stays open while live. Shading, baseline, scoring and the classify views all use this function; nothing reads a duration.
* **SNIRF and `.nirs` conditions.** A condition's marker value is its **name** when it has one, else its number, as a string. A captured text marker (`rest`) therefore comes back as `rest` after finalization and replay, and numeric names (`"3"`) give the same values as today.
* **`FileSource` replays `events.tsv`.** It reads `onset` and `value` through the BIDS reader and releases each marker with the packet that contains its onset. It never reads embedded stimuli itself.
* **The capture embeds the raw markers in the capture SNIRF**, one stim group per value, through `snirf_writer`. `events.tsv` is written once, at finalization.

**What guarantees replay = live:**

1. Sample timestamps are stored and read back as received, never regenerated from the nominal rate. Samples are read with `formats/snirf.py`, not through MNE's evenly spaced `Raw`.
2. Live and replay deliver the same raw markers (time + value), and both are translated with the same mapping by the same code.
3. Marker times are read back on the file's clock (`first sample time + onset`), as sample times are, so the intake's origin subtraction treats both alike. `events.tsv` onsets are written with `repr()` and read back bit-identical.
4. Processing, windowing and blocks depend on sample and marker times only (already true for processing; keep it).
5. Two tests lock this in. The first runs the session over a recording with packet sizes of 1 sample, 0.25 s and the whole file, and asserts identical processed signals, quality, predictions and scores. The second captures a scripted LSL feed, finalizes it, replays the BIDS recording and compares outputs.

Settings changed during a run take effect from that moment and aren't recorded, so an edited live run won't replay identically. That's accepted.

### Dataset layout

```text
data/
  raw/<original>/                 untouched originals
  bids/<dataset>/
    dataset_description.json
    participants.tsv              subject labels and age
    participants.json             column descriptions (age in years)
    nirsight.json                 program settings for this dataset
    .bidsignore                   nirsight.json
    sub-01/nirs/
      sub-01_task-tapping_run-01_nirs.snirf
      sub-01_task-tapping_run-01_nirs.json
      sub-01_task-tapping_run-01_channels.tsv
      sub-01_task-tapping_run-01_events.tsv
      sub-01_task-tapping_run-01_events.json
      sub-01_optodes.tsv
      sub-01_coordsystem.json
      sub-01_scans.tsv
    sourcedata/nirsight/          LSL captures before finalization
    derivatives/nirsight/
      dataset_description.json
      models/rest-vs-tapping-lda.joblib
      models/rest-vs-tapping-lda.json
```

BIDS names optodes and coordinate system files by subject (and optionally session/acquisition), not by task or run, so a subject's recordings share them. The first recording for a subject that has positions writes them; later recordings read the existing files and don't overwrite them. Session and acquisition entities are kept when an existing dataset has them; new recordings use subject, task and run.

### `nirsight.json`

The program's current settings for the dataset. The app reads it when a dataset is opened, and rewrites it (temp file + replace) when the session's settings or the loaded model change, and once more before it closes or switches datasets. The session itself stays dataset-free, so headless replay and tests need no dataset.

| Field | Content |
|---|---|
| `schema_version` | Integer, 1; an unknown version is an error. |
| `task` | Task label for new recordings. |
| `markers` | The marker mapping: `{"3": {"name": "thumb", "role": "task"}}`. No durations. |
| `baseline` | `first_seconds: N`, the first N seconds from the first sample; or `baseline_markers`, from the first baseline-role marker until the first strictly later marker that isn't baseline-role (so consecutive baseline markers form one baseline, and a non-baseline marker at the same time doesn't end it). |
| `processing` | `{pipeline, sample_rate_hz}`: the active pipeline (existing serializer) and the processing sample rate. |
| `quality` | Existing quality thresholds. |
| `model` | Name of the selected model in `derivatives/nirsight/models/`, or null. |

That's all. No participant or geometry fields (those are BIDS), no recordings catalogue, no analyses, no pending entries. A missing file is written with defaults, the task taken from the first recording.

### BIDS boundary

**Rule:** read from BIDS. If no applicable BIDS file exists, derive it from the recording and write it. This happens on import, on LSL finalization, and on the first open of a recording inside `data/bids/` that lacks one. **Opening a recording can therefore write files into its dataset**; this is why originals live under `data/raw/` and never get opened in place.

The program reads only these BIDS files:

| File | Read for | Written from, when missing |
|---|---|---|
| `events.tsv` / `events.json` | Markers: `onset` and `value` only | Embedded SNIRF stimuli (values by the condition rule above) or the capture's embedded LSL markers. |
| `optodes.tsv` / `coordsystem.json` | Positions, converted to mm with the `NIRSCoordinateUnits` of `coordsystem.json` | The file given in the form, else SNIRF probe positions. Not written when neither exists. *Since M12.7: SNIRF probe positions only; Session's Positions card replaces them (`write_positions`).* |
| `participants.tsv` | Age (`n/a` means unknown) | Subject label and age from the form; age `n/a` when left empty. Columns the program doesn't know are filled with `n/a`. |

`channels.tsv` (from the SNIRF measurement list), `nirs.json`, `scans.tsv` and `dataset_description.json` are written when a recording or dataset is created, never read: the rate, channels and channel count come from the SNIRF. Nothing in the program uses channel status yet.

**`events.tsv` columns:** the program writes one row per marker:

- `onset`: seconds from the first sample, written with `repr()`.
- `duration`: until the next marker, by the block rule; the last row until the recording ends.
- `trial_type`: the mapped name, or the raw value when unmapped.
- `value`: the raw marker.

`events.json` documents `value` and lists each `trial_type`. On reading, the program uses only `onset` and `value`; `duration` and `trial_type` are there for other BIDS tools. An `events.tsv` without a `value` column is rejected with an error naming the file. After a mapping edit, the `trial_type` columns already written stay as they were; the program doesn't read them.

**Finding an applicable file:** `find_sidecar(recording, suffix)` walks from the recording folder up through every ancestor to the dataset root, so `ses-` folders are covered. A file applies when its entities are a subset of the recording's; the first folder with an applicable file wins, and two applicable files in one folder raise `ValueError`. This prevents writing a recording-level file that would shadow a shared one (for example a dataset-level `task-tapping_events.tsv`). There's no JSON merging: the only JSON value the program reads is `NIRSCoordinateUnits`. About 20 lines; no general inheritance resolver.

**Code** in `formats/bids/`, using only `core`, the existing SNIRF and `.nirs` formats and the standard library:

* **`paths.py`:** builds BIDS filenames from entities (`sub`, `ses`, `task`, `acq`, `run`) and parses them back; finds the dataset root, the next free run and the recordings in a dataset; `find_sidecar`; and the capture path `sourcedata/nirsight/<file name>` for a target recording.
* **`read.py`:** samples, times and the montage source through `formats/snirf.py`; markers, positions and age from the files above as plain TSV/JSON. `Recording` gains `participant_age_years`.
* **`write.py`:** dataset creation, `import_recording`, `finalize_capture` and the sidecar writers, each a few dozen lines. A `.nirs` import is converted to SNIRF with `formats/nirs.py` and `formats/snirf_writer.py`.
* **Validation:** a test runs the official BIDS validator on one imported SNIRF, one imported `.nirs` and one finalized LSL capture. This is a dev dependency, not a runtime one; the test is skipped when the validator is missing.

**The SNIRF is the commit point.** `import_recording` refuses a target whose SNIRF already exists. It writes the missing sidecars from the source where it is, and puts the SNIRF in place last, by copy or `.nirs` conversion. A failure before that leaves no SNIRF at the target, and a retry writes only the sidecars still missing. `finalize_capture` is the same sequence with a move as the last step, so until the move succeeds the capture stays in `sourcedata/nirsight/` and the function can be called again.

No MNE objects or MNE-BIDS in this layer.

### Import

1. **Open a file.** If it's inside a dataset under `data/bids/`, open it directly.
2. **Otherwise, show the form.** Any BIDS sidecars around the file are ignored. The form asks for:
   - dataset (existing, or new with a name and task)
   - subject label
   - run, prefilled with the next free index for that subject and task
   - age (optional)
   - optode file (asked only when neither the subject's BIDS files nor the SNIRF has positions; optional)
3. **Write** the recording and its BIDS files as above, with `trial_type` from the dataset's marker mapping.
4. **If the target recording already exists, raise an error.** Never overwrite.
5. **Open** the new recording through the normal reader.

A failure partway leaves whatever was written and shows the exception. The user deletes leftovers by hand, or imports again to complete them.

### LSL capture

1. **Before Connect:** dataset, subject and run (prefilled) are required, and the Connect button stays disabled without them. Age and an optode file are optional. Positions come from the subject's existing optode files, else the given file, else none (Hb unavailable). The age comes from `participants.tsv`, else the form.
2. **Connect starts the capture.** `LslSpec` carries the *target* recording path. The capture (`session/capture.py`, replacing `recorder.py` and the recording slot) writes incremental SNIRF to `sourcedata/nirsight/<target file name>`, fed directly from intake: raw samples before processing, and the markers each step receives as embedded stimuli. There's no connected-but-not-recording state and no backfill. A stream whose channels aren't named `S#_D# λ` fails at Connect with the writer's error.
3. **A write error stops the run.** When a step raises, the session runner closes the session (stream reader and capture writer) and keeps the original error; the partial files stay.
4. **Stop** closes the stream and calls `finalize_capture(capture)`, which recovers the identity from the file name. It writes `events.tsv` from the embedded markers, the participant row and optode files if they're new, and moves the SNIRF into place (see the commit point above). If finalization fails, the files stay in `sourcedata/nirsight/` and the function can be called again from a script. Closing the app or opening another source while capturing counts as Stop.
5. **Discard** closes the stream and deletes the capture, so a quick signal check doesn't use up a run number.

The stream controls are Connect, Stop and Discard; Reconnect goes, since it would be an undefined third flow. Freeze stays.

### Session and settings

* `FileSpec(path)` stays and means a recording inside a dataset: the path already gives the dataset (walk up to `dataset_description.json`) and the entities. `open_session` reads it with the BIDS reader, which completes missing BIDS files first.
* `LslSpec(stream, markers, recording, age, optodes)` replaces the arbitrary `record_to` with the target recording, and refuses a target that exists.
* **Age and positions travel in `SourceInfo`**, the acquisition description: it gains `participant_age_years` next to the existing `montage`. The file source fills both from the recording, the LSL source from the Connect form and the subject's BIDS files, and the session passes them to processing.
* `SessionSettings` loses `montage` and `participant_age_years`; `protocol` becomes `markers`, the mapping. `SetMontage` and `SetParticipantAge` go, and `SetProtocol` becomes `SetMarkers`.
* Opening another recording in the same dataset keeps the dataset's settings and model. Switching datasets loads that dataset's `nirsight.json` and selected model.
* Settings edits in the GUI go through session commands as now. The pipeline stage editor stays; it edits a draft of the dataset's one pipeline (Apply, Revert, and Start from a built-in pipeline) instead of named presets.
* `analyses_app.py` keeps only its `DATASET` and `RECORDING` constants: the app needs a session to start, settings and model come from `nirsight.json`, and LSL needs the Connect form.

### Processing defaults

* **Distances:** the `fixed` distance mode and its 3 cm default go from the Turbo-Satori Beer–Lambert stage. Distances always come from positions; without positions the stage reports itself unavailable through `StageUnavailable`, as the standard stage already does.
* **Age:** the Turbo-Satori stage's DPF no longer treats unknown age as 0. Without an age it reports itself unavailable and names the missing `participants.tsv` value.

Both make the Turbo-Satori stage differ from Turbo-Satori's own live behaviour. That's accepted: comparisons use recordings with positions and age.

### Models

* `classify/model.py` replaces `classify/bundle.py`, `classify/tasks.py` and `classify/models.py`: `ModelInfo`, `Classes`, `Model`, and `load_model`/`save_model`. `save_model` refuses an existing file; the test fixtures use it, and so will the training code when it returns.
* The JSON sidecar keeps what inference needs: the classes, features, windowing, sample-rate/wavelength expectations, the frozen preprocessing pipeline and the baseline rule. It also names the algorithm and lists the training recordings, both informational only: there's no list of supported model kinds any more.
* Each class lists the marker names it accepts: `classes: [{name: rest, labels: [rest]}, {name: tapping, labels: [thumb, index, middle, ring, little]}]`. Markers whose name is in no class (`initial rest`, `final rest`) are left out of training and scoring. This replaces protocol groups: the grouping belongs to the model, not the dataset. Scoring translates markers with the dataset mapping and compares the names with the model's classes, using the shared block rule for where each label applies. `Task.resolve(protocol)`, protocol groups and trigger-number lookup go away.
* Scoring runs whenever the markers translate to names the model knows, whatever the source. When none do, scoring is off with a message saying so.
* The model's preprocessing is separate from the display pipeline; editing the display pipeline never changes model inputs.

### Removed

| Area | Removed |
|---|---|
| Global libraries | `montages/`, `protocols/`, `bundles/` directories; library paths in `AppFolders`; the launcher's hard-coded protocol, baseline, bundle and stream in `analyses_app.py`. |
| Protocol system | `core/protocol.py` (its mapping moves into `core/events.py` as `value -> {name, role}`), protocol files and their header, groups, durations, `Task.resolve`; `app/protocol_files.py`; the protocol editor keeps only value, name and role columns. `formats/conditions.py` keeps its condition rule but returns strings. |
| Triggers | `core/triggers.py` (`Trigger`, `TriggerLog`) → `core/events.py` (`Marker`, `MarkerLog`, string values); `stim_names`. |
| Durations and blocks | `duration_seconds` everywhere; `core/blocks.py` (its next-marker rule moves into `core/events.py`, without the duration branch); duration-based window starts in `app/views/classify/now.py`; the duration column in the session draft. `ProtocolBaseline` becomes `BaselineMarkers` (`baseline_markers`). |
| Montages | `app/montage_files.py`, the montage card, `export_montage.py`, the montage JSON format and name, the non-standard SNIRF `MontageName`/`MontagePairs` tags, `SessionSettings.montage` and the `source.montage or settings.montage` precedence. |
| Settings | `SessionSettings.protocol`, `montage` and `participant_age_years`; age and montage fields in the session settings UI. |
| Processing defaults | Fixed-distance mode (`distance_source`, `fixed_distance_cm`) and the age-0 fallback in `processing/beer_lambert_ts_implementation.py`. |
| Presets | `app/preset_files.py`, `app/saved_presets.py`, the preset catalogue UI, `load_preset`/`save_preset`, `copy_preset`/`rename_preset` and `Preset.copied_from`. The serializer stays: `nirsight.json` and the model JSON embed the dict. |
| Recording | `recorder.py` and `session/recording_slot.py` (replaced by `session/capture.py`); `StartRecording`, `StopRecording`, late start and backfill; the recording card; recorder CSVs for predictions/messages and its `session.json`/protocol/preset/montage outputs; LSL Reconnect. |
| Models | `classify/bundle.py`, `classify/tasks.py`, `classify/models.py` and `MODEL_KINDS`; bundle-folder commands. |
| Provenance | `core/provenance.py` (only used by the deleted tools and its own test). |
| Tools | `tools/training/`, `tools/batch/`, `tools/experiments/`, the M7/M8 validation drives, the finger-tapping label schemes and `tools/turbosatori/audit_sport2.py`, with their tests and documented commands. Runtime tests get a small test-only fitted model instead. Reference-run tests that need the trained bundle's numbers are suspended until training returns. |

`core/json_files.py` stays; the remaining settings serializers use it.

### Order of work

The [M13 tasks](implementation.md#m13-dataset-owned-bids-experiments) hold the full plan, one commit per task, each leaving the program working:

1. Record this design and the plan; move the `.ntc` reader into `tools/turbosatori/`.
2. Delete what nothing replaces: training, batch and experiment tools and provenance; the recorder's extra outputs; the preset catalogue; the processing defaults.
3. Markers and blocks, with the chunk-size invariance test.
4. Models.
5. The BIDS reader and writer, with the validator test.
6. Sport2 through the importer.
7. Dataset context: `nirsight.json`, the dataset selector, age and positions from BIDS; delete the global libraries and the montage fallback.
8. The import form.
9. LSL capture, with the LSL → BIDS → replay test.
10. A final sweep of names, docs and layer tests.
