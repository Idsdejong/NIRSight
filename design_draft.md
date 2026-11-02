# Dataset-owned BIDS experiments in NIRsight

* **Author:** Codex, with the project owner
* **Status:** Draft — Overview, Problem, Goals, and Non-Goals accepted; Technical Plan proposed for section approval
* **Date:** 2026-11-02
* **Predecessor:** [Approved concepts brief](concepts_brief.md)
* **Review:** DeepSeek will review the completed design. No formal Goldfish review has been performed.

## Overview

Make a dataset directory the home of an experiment in NIRsight. Each working experiment under `data/bids/<dataset>/` contains its BIDS recordings and acquisition metadata, one readable `nirsight.json` for application settings, descriptively named trained models, and analysis outputs. Preserve original datasets under `data/raw/<dataset>/`.

Prepare existing datasets once through conversion/curation. When loading a new file, a GUI form asks whether it belongs to a new or existing BIDS dataset. On dataset creation, choose one run per subject or multiple runs allowed per subject; persist this application policy as `run_mode` (`single` or `multiple`) in `nirsight.json`. For a single-run dataset, the recording identity form asks for the participant/patient identifier only; for a multi-run dataset it also asks for the run number. “Experiment number” means this BIDS run index, not session or task. Prefill identifiers available from BIDS metadata, while leaving the user in control of destination and identity. Import a non-BIDS `.snirf` or `.nirs` as a copy into the selected dataset under `data/bids/`, converting to SNIRF where needed. The user configures supported settings in the program, which saves them to BIDS files and `nirsight.json`. The original file is untouched. Reopening the imported recording does not repeat conversion.

Creating a dataset initializes its configuration. Adding a recording to an existing dataset preserves that dataset's configuration, models, other recordings, and results. If the selected file already belongs to the chosen dataset under the same identifiers, open that recording without duplicating it. Do not silently overwrite a conflicting destination or participant record. This form assigns dataset membership and recording identity; it is not a review of all loaded processing settings.

For newly created recordings, use `sub-01_task-tapping_nirs.snirf` in single-run mode and `sub-01_task-tapping_run-01_nirs.snirf` in multi-run mode. Both live under `sub-01/nirs/`; `run` changes the filename, not the subject directory. BIDS permits an optional run entity and requires it to distinguish repeated acquisitions with otherwise identical entities. It does not define the application's dataset-wide single/multiple policy. Task remains required acquisition metadata supplied by the dataset setup; retain session/task/acquisition entities when reading existing BIDS rather than conflating them with run. [BIDS run entity](https://bids-specification.readthedocs.io/en/stable/appendices/entities.html#run), [NIRS entity table](https://bids-specification.readthedocs.io/en/stable/appendices/entity-table.html#near-infrared-spectroscopy-nirs)

Single-run mode allows at most one raw NIRS recording per subject across the dataset; importing or recording a second acquisition for that subject must fail without overwriting the first. Multiple-run mode allows subjects with different numbers of runs, including only one. Preserve existing BIDS filenames and identities, including an explicit run index on a subject's sole recording. Do not infer dataset intent from the absence of run entities or from today's recording counts: adopting a dataset without this setting requires choosing its policy before adding recordings. Check the chosen policy against its contents. Changing policy must not silently rename recordings or invalidate saved references; any needed restructuring is explicit curation. Apply the same identity/policy checks to LSL recording setup.

Model training and held-out evaluation must use different recordings. Store the complete BIDS identities and dataset-relative paths of training inputs in each model record; a run number alone is not a unique recording identity. The dataset mode controls entry and layout, not proof of a valid evaluation split. A multi-run subject can support training on one run and evaluation on another only if the selected evaluation run was excluded from fitting and tuning. With only one run, that subject cannot provide a within-subject held-out run; use held-out subjects or collect another run. Splitting windows from the same run does not satisfy this project's separate-run requirement. Ordinary replay/inference on training data may remain available, but must not be reported as held-out evaluation. Preserve this constraint in the model/result contract for future training tools; rebuilding the old trainer is still out of scope.

BIDS experiments are the only working context. LSL also runs within an experiment and records into it. There is no parallel standalone-file session or legacy configuration system. Each dataset remains editable and can gain recordings, model artifacts, and analysis results without being regenerated from its originals.

Use MNE-BIDS for supported BIDS import/export operations, with small adapters for the application's recording types and demonstrated metadata gaps. Reuse the existing processing engine, settings serializers, inference checks, and incremental SNIRF recorder. Apply loaded settings directly in the existing controls. Experienced users can edit advanced configuration and run curation or retry scripts themselves.

Cleanup is part of this change. Remove separate montage/protocol sections, global configuration-directory dependencies, the global bundle workflow, and incompatible tools such as the old training code. Old controls and configuration APIs do not have to survive. The new program configures the experiment through its dataset settings. A trained model has a descriptive name within its dataset and retains the metadata required for inference. Rebuilding a training tool later is separate from this rework.

## The Problem

The application can read recording samples and replay LSL-like streams, but experiment setup is spread across unrelated paths and file conventions. The launcher in [analyses_app.py](src/fnirs_analyses/analyses_app.py) selects a published-dataset recording, protocol, baseline, and classifier bundle through hard-coded defaults. [AppFolders](src/fnirs_analyses/app/tabs/base.py) exposes separate protocol, bundle, montage, recording, and preset locations. This makes a dataset insufficient on its own to explain or reproduce a run.

The file-loading path does not resolve the surrounding BIDS metadata into a session setup. Meanwhile, opening another source in [app/main.py](src/fnirs_analyses/app/main.py) carries the current settings and model forward. Adding automatic import without changing that behavior would mix the new recording's metadata with settings belonging to a previous experiment.

The current model artifact contains useful inference information, but the bundle-directory abstraction separates its ownership from the dataset. The new design must preserve feature definitions, class order, processing requirements, training information, and compatibility checks while simplifying how models are named, stored, and selected.

Sport2 also demonstrates why source preparation and application loading must be separate. Its local copy has BIDS-style directories, but all 20 inspected subjects have one placeholder sidecar event and 52 embedded events. Channel tables label the optical measurements as `MISC`. Earlier trigger repairs changed the recordings while leaving those sidecars unchanged. The dataset needs explicit curation using authoritative timing evidence; the loader should not contain a Sport2 exception or repair it on every open.

Supporting both standalone sessions and dataset sessions would preserve the old complexity. The new boundary is import: non-BIDS files are inputs to a copy/conversion operation, not an alternative runtime mode. After import, configuration, processing, model selection, and saving all use the same experiment. LSL uses incoming triggers within that experiment; the BIDS event representation can be written when the recording is finalized.

Existing training and batch tools also depend on the old dataset/bundle conventions. Keeping those tools working is not a success criterion. Delete incompatible tooling and its obsolete tests/documented commands rather than require a second compatibility architecture. Keep runtime inference and useful tests independent of those deleted toolchains.

The [concepts brief](concepts_brief.md) contains the detailed local audit and documented MNE-BIDS limitations. Those checks establish design constraints; they do not constitute a successful local library round trip or an official validation of Sport2.

## Goals

1. **Make the experiment directory self-contained.** Keep working recordings, acquisition metadata, application configuration, models, and results under `data/bids/<dataset>/`. Use dataset-relative references where possible. A new LSL experiment can start there without requiring an original dataset under `data/raw/`.

2. **Assign and import once.** When loading a new file, let the user choose a new or existing dataset in the GUI. Dataset creation specifies single-run or multi-run policy in `nirsight.json`; entry requires subject identity and, only in multi-run mode, run number. Existing datasets such as Sport2 and the published finger-tapping data must be curated to BIDS before native loading, or their selected files imported as copies into the chosen dataset. Preserve original files and repair history. Adding a run must preserve the existing dataset, enforce its run policy, and reject identifier/path collisions. Reopening the imported recording must not reconvert it. Migrate useful artifacts explicitly where worthwhile, without guaranteeing compatibility with all old formats/tools.

3. **Load and save experiment settings.** Populate supported acquisition, participant, channel, geometry, and event information. Let users configure imported experiments in the program and save standard metadata to BIDS files and application-specific choices to `nirsight.json`. Retain read metadata without an editor as ordinary data. Use fixed precedence: defaults, supported BIDS values, then explicit application overrides. No loaded-settings review screen is required. If import lacks required acquisition metadata, identify what remains incomplete instead of inventing values or claiming full compliance prematurely.

4. **Keep trigger and sidecar paths available.** Use applicable BIDS events by default when present, otherwise embedded/incoming triggers. Let the user explicitly select the event source. Consume one timeline, without automatic merging or reconciliation. Preserve onsets, known durations, unknown durations, and channel/time alignment through the application boundary.

5. **Use one runtime path.** Treat `.snirf` and `.nirs` outside a valid BIDS dataset as import sources. After copying/conversion, open the new dataset-owned recording. Keep format readers only where needed by import, BIDS adaptation, or capture verification. LSL requires a selected or newly created experiment and uses that experiment's settings and output location.

6. **Remove obsolete setup and tool workflows.** Eliminate separate montage/protocol sections, global `montages/`, `protocols/`, and `bundles/` dependencies, the standalone-session path, and incompatible old training code. Remove dependent legacy tools where they no longer fit; update or remove their tests and documented commands. Consolidate application choices in `nirsight.json` and acquisition geometry in BIDS metadata. No old control, serialization format, or helper is retained solely for backward compatibility.

7. **Make models belong to their dataset.** Store descriptively named artifacts under the dataset's `derivatives/nirsight/models/`, with model records in `nirsight.json`. Discovery, selection, loading, and the contract used by future training scripts are dataset-owned. Changing datasets must not carry a model across silently. Preserve inference metadata/checks and prevent replacement of a model referenced by saved results. Retain training recording identities so evaluation can reject overlap with fitting/tuning inputs; a single/multiple run policy alone cannot establish independence. Porting or replacing the old training workflow is not required.

8. **Record new runs into the experiment.** Reuse incremental SNIRF capture and add a callable finalization step that produces the BIDS recording and metadata. Preserve sample and marker timing. Keep capture files on finalization failure so an experienced user can correct metadata and retry, without a recovery service.

9. **Record enough configuration to rerun an analysis.** Save the effective settings, selected event source, model/source references, and software versions for each saved run/result. Preserve earlier records when editing the active setup. Record analysis-relevant live setting changes with their effective times using a plain list. Retain original inputs; a settings snapshot alone cannot reproduce changed data.

10. **Keep the implementation small.** Reuse existing code where it fits and delete incompatible code rather than wrap it. Supplement only verified library gaps. Focus tests on import, supported metadata, dataset switching, saved settings/model contracts, and capture/export/reload behavior. Preserve data-integrity checks rather than replace them with silent guesses.

Success requires that native BIDS and imported copies converge on the same experiment workflow; that settings, recordings, model references, and analyses survive reopening without reconversion; that LSL operates within an experiment; and that old global libraries and incompatible tools are unnecessary.

## Non-Goals

* A general experiment-management platform: no setup catalogue, configuration inheritance system, history/diff browser, rollback service, global model registry, or automatic cross-dataset model sharing.
* A general BIDS implementation: no replacement for MNE-BIDS, support for every modality/derivative type, or arbitrary lossless rewriting of all metadata formats.
* A complete optode or metadata editor in the first version. Reading, retaining, and using geometry is required; users can edit advanced configuration directly until dedicated editing is justified.
* Automatic scientific repair of dataset content, repeated conversion of an already imported recording, or a dual system for old and new settings. Importing a file into a user-selected new or existing dataset is explicitly in scope.
* A mandatory loaded-settings review, conflict-resolution wizard, or routine comparison of embedded and sidecar event timelines. The requested GUI form for dataset membership and recording identifiers is in scope.
* Standalone-file runtime operation or `.nirs` plus neighboring BIDS-sidecar compatibility. Non-BIDS files enter through copy/conversion into an experiment.
* Automatic spreadsheet import from `NIRS-FingerTappingDataset_Published2025`, including `SubjectDemographics.xlsx`.
* Preserving or rewriting the old training and incompatible batch/experiment tools merely to keep them running. Training scripts can be written later against the dataset/model contract.
* New signal-processing methods, classifier algorithms, or automatic selection of scientific analysis policies. Existing methods and compatibility checks are retained unless a specific defect is demonstrated.
* A full validator run on each file open, flush, or save. Use focused operation checks and an explicit dataset-validation command for preparation/release.
* Deleting preserved sources or rewriting past results when current configuration changes.

## Technical Plan (Architecture)

### Component boundaries

Keep the existing layered runtime and introduce a dataset context at the session boundary. A dataset is a directory plus configuration, not a new service, database, or plugin system. The processing engine continues to consume recording arrays and events; it does not understand BIDS filenames or MNE objects.

```mermaid
flowchart TD
    GUI[GUI: dataset, subject, run and settings] --> Ops[session/dataset.py: dataset operations]
    Ops --> BIDS[formats/bids: MNE-BIDS adapter]
    Ops --> Config[formats/nirsight.py: JSON persistence]
    External[External SNIRF or NIRS] --> Import[Copy or convert once in staging]
    Import --> BIDS
    BIDS --> Disk[Living BIDS dataset]
    Config --> Disk
    Disk --> Load[BIDS load and metadata supplements]
    Load --> Factory[session/factory.py: dataset session]
    Factory --> Engine[Existing processing, analysis and inference]
    LSL[LSL samples and markers] --> Engine
    Engine --> Capture[recorder.py: incremental SNIRF capture]
    Capture --> Finalize[Finalize with the same staged BIDS writer]
    Finalize --> Disk
    Engine --> Results[Dataset-owned results and effective settings]
    Results --> Disk
```

The following module names are proposed boundaries, not an exhaustive file-change list; the Detailed Implementation section will enumerate dependent changes.

| Location | Responsibility and API direction |
|---|---|
| `core/dataset.py` (new) | Small immutable recording identity and metadata types. No disk discovery, MNE, application settings, or model imports. |
| `core/recording.py`, `core/channels.py`, `core/triggers.py`, `core/montage.py` | Preserve explicit channel identity, original sample timing, event duration and labels, and geometry frame/units. Keep numerical engine types independent of persistence. |
| `formats/bids/` (new, small package) | Resolve paths and applicable metadata; load via MNE-BIDS; adapt to core types; prepare staged exports; supplement demonstrated gaps. Separate read, write, and metadata helpers only as their size warrants. |
| `formats/nirsight.py` (new) | Read/write the versioned root JSON as ordinary dictionaries, validate its outer structure, preserve unrecognized extension data, and perform atomic file replacement. It cannot import `SessionSettings` or classifier types. |
| `formats/nirs.py`, `formats/snirf.py`, `formats/snirf_writer.py` | External decoding, the narrow SNIRF fidelity supplement, and incremental capture/conversion. They are not alternative standalone session factories. |
| `session/dataset.py` (new) | Own the active `DatasetContext`; turn JSON into settings/model records using their serializers; orchestrate import, settings saves, identity checks and finalization. This is the GUI/headless entry point. |
| `session/factory.py`, commands and snapshots | Require dataset context for file and LSL sessions, resolve effective settings and model names, and expose immutable dataset/recording state to the GUI. |
| `classify/model.py` (replaces `classify/bundle.py`) | Model metadata, artifact loading and inference compatibility. Accept an artifact path and parsed model record from the session layer; do not discover global directories or read the entire dataset config. |
| `recorder.py` and recording slot | Capture samples/markers and immutable run snapshots; return a completed capture to the session-level finalizer. Do not import `session` from `recorder`. |
| `app/` | Dataset selection/import form, normal experiment settings, model names, and inline errors. All filesystem operations go through `session`; remove direct protocol/montage/preset library file operations. |

Update the architecture table and layer test together: allow `mne` and `mne_bids` only in `formats`, retain `h5py` there, and keep `app -> core/session` and the runtime ban on `tools`. No new top-level runtime layer is necessary. The installed application includes the adapter and JSON persistence; optional curation scripts remain outside runtime.

### Dataset contents and configuration ownership

```text
data/
  raw/<original-dataset>/                 preserved source material
  bids/<experiment>/                     one BIDS dataset root
    dataset_description.json
    participants.tsv
    participants.json                    when descriptions/units are needed
    nirsight.json                        application extension
    .bidsignore                          exact application-extension exclusions
    sub-01/
      nirs/
        sub-01_task-tapping_run-01_nirs.snirf
        sub-01_task-tapping_run-01_nirs.json
        sub-01_task-tapping_run-01_channels.tsv
        sub-01_task-tapping_run-01_events.tsv
        sub-01_optodes.tsv
        sub-01_coordsystem.json
    sourcedata/nirsight/                  incomplete imports/captures and retained evidence
    derivatives/nirsight/
      dataset_description.json
      models/rest-vs-tapping-lda.joblib
      analyses/<result-id>/              tables, predictions and figures
```

This example has no session or acquisition entity. Preserve them when present, with paths generated through `BIDSPath`. Geometry sidecars use the applicable BIDS scope, not a made-up run suffix. The optode example is shared across the subject's recordings; differing geometries require appropriate acquisition/session metadata rather than overwriting that shared geometry.

`nirsight.json` has one schema version and the following conceptual fields. This is a schema outline, not implementation code or a second copy of all BIDS metadata.

| Field | Content |
|---|---|
| `schema_version` | Application format version; unsupported versions fail with an actionable error. |
| `run_mode` | `single` or `multiple`, selected on creation/adoption and enforced on additions. |
| `acquisition` | Defaults for new recordings that cannot yet be attached to a completed run: task, optional session/acquisition, and a recipe for supported hardware/geometry metadata. Export standard fields to their BIDS files when creating a recording. Editing this recipe never changes earlier acquisitions. |
| `settings` | One active application setup: processing, baseline, quality limits, trigger interpretation, classifier groups and explicit `event_source` if selected. No named preset/protocol library. |
| `selected_model` | Descriptive model name in this dataset, or null. |
| `models` | Map from descriptive names to relative artifact paths and complete inference/training metadata. |
| `recordings` | Records keyed by dataset-relative raw SNIRF path: full entities, import/capture origin, completion state, and original run settings where available. Native BIDS discovery remains filesystem-based; this is not a required catalogue of every native file. |
| `analyses` | Saved result IDs, relative source/model/output references, effective settings, selected events, software versions and relevant setting changes. These are records of executions, not templates. |
| `pending` | Minimal entries for incomplete import/capture/finalization: staging location, intended identity, missing metadata or error, and files involved in publication. No retry daemon or recovery UI. |

Participant age belongs to the participant metadata, not a dataset-wide active age that would leak into the next subject. Load supported finite fractional ages with declared units converted to years; retain the original row/units. Missing age stays unknown and processing methods that require it report that requirement. Do not silently use zero as a measured age. A processing sample-rate override remains application configuration and never rewrites the acquired timestamps or declared acquisition rate.

Settings precedence remains defaults -> supported BIDS values -> explicit application overrides. An absent override leaves the loaded value in effect; null clears only fields that support an unknown/unset state. Use existing serializers where they fit. Do not introduce a general inheritance engine for application settings or combine other datasets' configurations.

Standard metadata edits write to their proper scope: participant edits update that row, recording-specific JSON edits use a recording-level sidecar rather than altering an inherited file affecting other runs, and shared geometry changes require explicit curation of the affected recordings. Preserve unrelated JSON keys and TSV rows/columns. Acquisition defaults for the next LSL run may live in the application recipe while no raw recording exists; a completed recording's acquisition facts are read from BIDS, not from the current recipe.

All persisted artifact references are relative to the owning dataset and resolved within it; reject traversal and paths escaping through links. Original external import paths are informational provenance only. Serialize dataset mutations through one session-level owner. Use a short-lived exclusive write lock for each operation, plus a last-read revision check before saving to avoid overwriting external JSON edits. Reject competing writes rather than implement collaborative merging. JSON writes use a sibling temporary file and atomic replacement; this alone is not a transaction across all BIDS files.

Custom config, model binaries and application result tables are intentional extensions. Add narrowly scoped validator exclusions for those exact paths as needed and document them; never ignore raw `sub-*` trees or suppress raw-data errors to obtain a pass. Include derivative dataset description/generator metadata. A clean standard-data validation and a valid application schema are separate checks; neither turns the custom model format into a standard BIDS derivative format.

### Identity, dataset selection and one-time import

Use `RecordingIdentity(subject, session, task, acquisition, run)` with the raw datatype/suffix fixed to NIRS/SNIRF in this workflow. Keep subject labels as strings, preserving leading zeros. Compare run indices numerically for collision checks (`01` and `1` are the same index), while retaining existing filename spelling. The identity is always scoped to its dataset and full BIDS context. Do not use a bare subject/run tuple as a globally unique key or confuse a BIDS session with the application's runtime session.

Expose small session-level operations with ordinary input/result dataclasses: `inspect_file(path)`, `open_dataset(root)`, `create_dataset(request)`, `import_recording(request)`, `load_recording(dataset, identity)`, `save_settings(dataset, settings)`, `save_metadata(dataset, edit)`, and `finalize_capture(dataset, capture_id)`. `inspect_file` and the GUI placement form are read-only until submission. None of these operations accepts a model bundle folder or a global protocol directory.

1. Inspect the selected file and its ancestors. Resolve a genuine BIDS root from its dataset description and recording entities; a BIDS-looking filename alone is insufficient. Do not auto-select raw recordings from `sourcedata` or `derivatives`.
2. Present new/existing destination selection and subject input. Creation includes run mode and required experiment metadata such as task. Multi-run mode additionally requires a run index; single-run mode hides that field and uses no run entity for new files. For existing BIDS inputs retain/prefill known session/task/acquisition entities and require explicit resolution of conflicts with the destination setup. Reopening a known dataset recording bypasses the import form.
3. Preflight the destination, run policy, participant consistency and all output paths. Single mode counts raw NIRS acquisitions across that subject's tasks/sessions; derivatives and staged files do not count. Multiple mode permits unequal run counts. Same dataset/file/identity means open; a different input with an occupied identity means an error, never overwrite or append samples to that run.
4. Stage a copied SNIRF, or convert a supported `.nirs` to SNIRF, under the destination's `sourcedata/nirsight/`. Preserve inputs. A new dataset may exist with pending data/configuration but is not advertised as a completed compliant acquisition. Cancellation before submission writes nothing; failures after import starts retain the staged copy and a useful pending record.
5. Complete missing acquisition information through the ordinary dataset controls. A pending import can expose decoded metadata and configuration but cannot masquerade as an open native BIDS recording. Do not fabricate hardware, coordinate frames, measurement dates, or participant values to satisfy the writer. Retry the existing staged conversion when metadata becomes sufficient, rather than converting again.
6. Use MNE-BIDS to generate a temporary BIDS export, then merge only the intended files/metadata into the destination. Check existing shared participants/scans/geometry metadata; preserve existing values and unknown columns, append new rows only where appropriate, and reject inconsistent shared values. Never aim an unrestricted `overwrite=True` writer at a living dataset.
7. Validate the staged recording and its resolved metadata, publish the checked files, mark completion in `nirsight.json` last, and open through the same native loader used on subsequent visits. Record the source identity/path and conversion details. Adding to an existing dataset does not reset its active configuration, selected model or results.

Multi-file publication is explicitly not assumed atomic. Retain the staged files and a short planned/installed file list in the pending record until completion. If interrupted, exclude that pending acquisition from normal selection; manual retry verifies existing outputs before continuing and refuses conflicting bytes/metadata. Keep pre-edit copies of shared metadata during publication. Do not delete previous dataset contents on failure. This is a bounded import/finalization operation, not a general rollback/history service.

Importing a native BIDS run into a different dataset also requires its effective inherited sidecars and participant metadata; copying the SNIRF alone loses context. Materialize necessary recording-level metadata and merge shared metadata explicitly. An external BIDS directory is prepared/copied under `data/bids/` once before it becomes a mutable working experiment. Never mutate originals under `data/raw/` just because they are BIDS compliant.

### Native loading and the MNE-BIDS boundary

Use public MNE-BIDS APIs for BIDS path handling, native reading and export. The current reader applies event/channel sidecars; channel mismatch should remain an error rather than automatic positional renaming. The writer copies an existing supported recording and combines supplied events with annotations, so export must provide only one selected event representation. Do not assume in-memory changes to annotations or geometry rewrite the copied SNIRF. [Reader API](https://mne.tools/mne-bids/stable/generated/mne_bids.read_raw_bids.html), [writer API](https://mne.tools/mne-bids/stable/generated/mne_bids.write_raw_bids.html)

The adapter returns a `LoadedRecording` containing the core `Recording`, its identity, retained metadata dictionaries/tables, original and effective geometry, the selected events, available event-source indicators, and actionable diagnostics. Do not expose MNE `Raw`, `Info`, or `BIDSPath` to processing, session snapshots or widgets. Convert arrays once and release the MNE object after loading.

Supplement only the following demonstrated or fidelity-critical gaps:

* Read original SNIRF sample timestamps and measurement-list identities, normalizing supported compact time representations without inventing a uniform time axis. Verify data-column/sample alignment with the MNE result before substitution. Reject unsupported nonuniform data if the library cannot load it faithfully; do not silently resample it to obtain a successful load.
* Retain embedded stimuli separately before the BIDS event path can replace annotations. Preserve the original BIDS event table too: annotation conversion alone must not erase unknown duration, nonnumeric labels, missing values, or additional columns.
* Read applicable optode/coordinate metadata and preserve frame, units, descriptions, original dimensionality and measured/template status where available. Current MNE-BIDS sidecar attachment does not supply the needed NIRS optode-table handling. Do not infer a coordinate transform from a unit conversion.
* Preserve participant rows directly, including fractional age; MNE's date/birthday representation is not a lossless substitute. Retain extra acquisition JSON fields as ordinary data. [MNE-BIDS reader implementation](https://mne.tools/mne-bids/stable/_modules/mne_bids/read.html)

Use public sidecar/path utilities where sufficient. Any small supplement must implement entity matching and BIDS inheritance for the files it supports: merge inherited JSON values, choose the most specific applicable table, and reject ambiguity. Do not concatenate multiple event tables or assume a same-stem file is the only applicable sidecar.

Build optical channel identity from source/detector/wavelength indices and measurement type, keeping display names separate. Apply channel status/labels only after identity/order checks. The runtime can select supported raw amplitude channels without deleting auxiliary or unsupported channels from the stored recording. Copy SNIRF intact whenever possible. The `.nirs` converter must preserve supported stimulus, timestamp, geometry and auxiliary content, or identify unsupported conversion before publishing; rebuilding from the existing intensity-only `Recording` object is not a sufficient lossless conversion strategy.

For effective geometry, use applicable BIDS geometry when available, otherwise usable embedded geometry, while retaining both. Expose disagreements and unsupported frames explicitly. The geometry value contains source/detector IDs, positions, units, frame and description; derived distances require compatible units/frame. Source positions no longer automatically veto an explicit dataset setting. A future geometry editor can submit a typed edit through `save_metadata`; this first version does not require a universal editor or silently rewrite historical acquisition geometry.

### Events and duration semantics

Extend the core event representation rather than add a second analysis engine. Each event carries onset seconds, the internal integer code, optional duration (`None` for unknown; zero for a point), original label/value, and stable ordering. Carry these fields through source chunks, intake/history, snapshots, replay/seek, blocks and export. Numeric codes are an application representation; preserve original textual/missing BIDS values in metadata and store deterministic label-to-code mappings with the execution settings.

Resolve one event source per file session. With no explicit override, choose applicable BIDS events if present, otherwise embedded triggers. A present empty events table is still a present source. An explicit unavailable choice errors. LSL always consumes incoming markers; a saved sidecar preference must not cause a silent live switch—show the incompatibility and require the trigger choice before starting. Finalization writes BIDS events from the captured marker timeline. Event source affects event loading only, not participant/channel/geometry metadata.

The proposed duration rule for this architecture is: a known event duration wins; otherwise use the configured condition duration; otherwise infer a block end from the next strictly later trigger where that interpretation applies. Unknown final live blocks stay open. Zero is known and must not become a configured positive duration. Preserve the raw duration and the effective duration/origin separately in saved execution metadata. A scientific correction to known source durations is an explicit dataset edit/curation, not an implicit processing override. This resolves the predecessor's tentative duration rule and remains subject to this section's approval.

Onsets share a recording-relative axis whose zero is the first stored sample; retain the original file/LSL clock origin in provenance. Preserve negative events and overlaps in the loaded timeline. A consumer requiring one class label must treat incompatible overlapping labels as ambiguous/excluded instead of silently choosing the latest event. Point events stay points; consumer-specific impulse handling must not turn them into sustained blocks by accident. Keep this focused on faithful representation and existing consumers rather than introducing new analysis algorithms.

### Runtime state, settings and GUI flow

`DatasetContext` in `session` owns the root, parsed application config and write operations. `DatasetRecordingSpec` replaces the standalone `FileSpec(path)` API: it carries dataset plus recording identity and existing playback parameters. `LslSpec` requires dataset plus intended recording identity and stream/marker selection; arbitrary `record_to` roots disappear. Headless launchers call the same APIs.

Opening a different recording rebuilds settings from its dataset and metadata, clears participant/geometry/event state from the previous source, and rechecks the dataset-selected model. Switching datasets clears the previous model immediately; within the same dataset the configured model may be reloaded after compatibility checks. Replaying/seeking the same recording preserves its current effective settings. Do not copy `latest.settings` and `latest.model.path` unconditionally as `app/main.py` currently does.

Prepare file imports/loads on a bounded worker and return immutable results to the GUI. Keep the active session usable if preparation fails. Before activating a replacement source, stop/finalize the previous recording and stop its reader; only then start the new source. Do not start two live readers/captures through the current factory's eager-reader behavior. Long conversion/finalization does not run inside the sample-processing loop or block the Qt event loop. No background job service is needed.

Keep one active mutation owner: GUI controls submit settings commands; the session validates and applies them, persists the accepted setup, and reports save errors in snapshots. Show unsaved state if persistence fails rather than implying success or discarding a live change. Acquisition identity and geometry affecting capture are fixed for that recording; change those between recordings. Processing/event-interpretation changes during acquisition append effective-time snapshots. Changing the event source for a file restarts/recomputes analysis on that source.

The GUI has a dataset selector with create/import actions, one recording identity form, normal experiment settings, and a dataset-scoped model selector. Delete library browsing/saving for protocols, montages, presets and bundles. Trigger interpretation and geometry data may use new controls or advanced JSON editing; no compatibility requirement keeps the old widgets. Acquisition completeness appears inline with specific missing fields, without a separate review-all-settings page.

### Dataset-owned model and result contract

Replace `BundleInfo`/bundle-directory loading with `ModelInfo` and `load_model(artifact_path, info)`. Keep features, channel requirements, class order, windowing, preprocessing, baseline, sample-rate/wavelength expectations, algorithm identifier, training metrics, seed and code/package versions. Store the full event interpretation used for training rather than a global protocol filename/name. The owning dataset stores the record and selects the descriptive name; the classifier only validates and loads that record/artifact.

Model records distinguish fitting inputs, tuning/validation inputs and held-out evaluation inputs, each with complete BIDS identity and dataset-relative path. Retain existing training-file checksums and recorded import origins where available, so a known copy/rename does not become an independent run. Do not claim that BIDS labels prove independent acquisitions. Unknown training provenance permits ordinary inference if otherwise compatible, but cannot establish held-out status.

When saving an evaluation result, check its recording identity and known origin against fitting/tuning inputs and record the split unit. Within-subject evaluation requires a different acquisition excluded from both fitting and tuning. Cross-subject evaluation excludes that subject from both sets. Dataset `run_mode` does not choose a split automatically, and random windows from the same run are not independent held-out runs under this project's policy. In-sample replay remains labeled as such. These are checks/contracts for surviving scoring paths and future training scripts; the old trainer is deleted.

Save a new model artifact under a new descriptive name, validate it, then add its metadata entry. Never replace an artifact/record used by prior results. Keep model records stable; changing active settings changes neither their inference recipe nor historical results. Resolve artifact paths within the dataset. No global model search, bundle compatibility loader, or model registry remains.

Each saved run/result records the full effective setup, recording/model references, event source and mapping, metadata used by processing, code/package versions, and output paths. Append timestamped complete settings snapshots for relevant live changes using the sample-clock relationship, not only wall-clock display time. Save immutable result records; edits to current configuration do not update them. This reproduces the recorded execution only while its referenced inputs/artifacts remain available and unchanged.

### LSL capture and BIDS finalization

Before capture, choose/create the dataset and subject/run identity, enforce its run mode/collisions, and validate enough hardware/channel metadata to write meaningful samples. The recorder writes incremental SNIRF into a pending capture area under `sourcedata/nirsight/`; it uses the selected subject identity rather than the stream name. Capture original sample timestamps, marker timestamps, clock mapping and gaps. Keep stream names as provenance. Do not rewrite marker onset-only information as known zero-duration events.

On stop, close/flush capture, retain its effective-settings history, and call `finalize_capture`. Reopen the file, complete required acquisition metadata, generate the selected BIDS event table with known/configured/unknown durations represented honestly, prepare the MNE-BIDS export, and publish through the same checked path as file import. Native reload of the finalized run is the completion check. If a faithful SNIRF representation cannot carry an unknown marker duration directly, preserve that uncertainty in the capture metadata and exported BIDS table; do not infer certainty from the container's placeholder.

MNE-BIDS packages the completed SNIRF; it does not replace the incremental writer. Geometry or identity updates that must also be present inside SNIRF are applied to the staged copy before packaging and checked against sidecars. No blanket uniform-time reconstruction or automatic resampling is allowed. Missing metadata or export failure leaves the capture/pending entry available for manual correction and a repeat call to the same finalizer. An interrupted capture is not advertised as a completed BIDS run.

### Cleanup and preparation boundaries

Remove old global library paths from `AppFolders`, launcher hard-coded datasets/protocols/models, standalone session factory paths, arbitrary bundle-folder commands, and recorder-specific `session.json`/protocol/preset/montage output conventions. Preserve processing/inference implementations and useful serializer logic only where they serve the new contract. Names such as `Protocol` may remain as internal event-interpretation types if useful; they do not imply a surviving file library.

Delete `tools/training/` and obsolete training tests. Delete incompatible dependent batch/experiment code instead of porting it merely to keep imports working. Replace runtime tests' use of training tools with small deterministic estimator fixtures. Audit launchers, helpers, packaging, documentation and tool boundary tests for dangling imports/commands. The exhaustive deletion/change manifest belongs to Detailed Implementation; no source files are deleted during this design phase.

Keep one-time dataset curation outside the loader. Sport2 preparation must use the authoritative trigger timing evidence, reconcile the previous repair manifest, fix event/channel/coordinate inconsistencies, and validate the copied dataset. Its current BIDS organization is evidence for the adapter, not proof of compliance. The published non-BIDS dataset enters only explicit conversion/import; its demographics workbook is never discovered by application loading. Preserve originals and useful historical outputs; no recurring migration on open.

### Verification and remaining technical evidence

Before replacing runtime entry points, prove the proposed library boundary with a small valid SNIRF fixture under the project's Python/MNE environment. Add and lock a compatible MNE-BIDS version after that check; the documentation inspected is 0.20.0, not proof of local compatibility. Verify file samples, timestamps, events/durations, channel order/types, participant values and geometry after export/reload. A failed fidelity case must result in an explicit supported-input restriction or a narrow documented adapter, not an unplanned second BIDS implementation.

| Boundary | Required evidence |
|---|---|
| Dataset identity | New/existing destination flows; leading-zero subject labels; run index collisions; single-mode second-acquisition rejection; unequal multi-run counts; existing sessions/tasks retained. |
| Import | Original unchanged; SNIRF copy and NIRS conversion; native cross-dataset metadata transfer; canceled form has no writes; incomplete metadata stays pending; retry does not overwrite existing settings/files. |
| Loading | Inherited JSON/TSV, exact participant matching, fractional age, explicit channels, timestamps/gaps, optodes/frame/units and unknown metadata retention. |
| Events | Both sources, explicit unavailable choice, empty sidecar, unknown/zero/positive duration, equal onsets, negative events, overlaps and replay consistency. |
| Persistence | Save/reopen, external-edit conflict, staged publication failure, old results unchanged, per-recording acquisition edits do not change sibling runs. |
| Runtime/GUI | Dataset switch clears stale state/model; same-recording seek preserves setup; no overlapping live readers; conditional run field; usable inline failures. |
| Models | Dataset-only names, full inference contract, independent fixtures, no artifact replacement, fitting/tuning overlap cannot be labeled held-out. |
| LSL | Incremental samples/late markers, clock mapping/gaps, settings changes, failed finalization retained, retry and faithful native reload. |
| Cleanup | Layer tests, surviving import graph and focused runtime tests pass; deleted tooling is not required by app/tests; docs/launchers no longer depend on old directories. |

Run focused application checks during ordinary operations and a full version-aware BIDS Validator during curation/release. Verify the exact custom-file ignore patterns with that validator version. Still outstanding before implementation readiness: the local library round trip, the authoritative Sport2 timing input, and the detailed file/deletion inventory. These are explicit evidence/tasks, not claims already satisfied by writing this plan.

*Drafted with EGM. Alternatives, the exhaustive implementation manifest and final reconciliation/review handoff follow technical-plan approval. Production code and datasets have not been changed by this draft.*
