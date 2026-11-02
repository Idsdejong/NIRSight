# BIDS dataset workspace, recording import, and LSL export

* **Author:** Codex, with project owner
* **Date:** 2026-11-02
* **Status:** Owner-directed concept, revised to require a BIDS-only experiment workflow, copy/import of non-BIDS files, and removal of incompatible tooling. Codex is drafting `design_draft.md`; DeepSeek will review the completed design. No implementation or migration has been performed.

## Overview

Use MNE-BIDS as the primary integration and make BIDS experiments the only working context. When loading a new file, a GUI form collects new/existing destination dataset and participant/patient identifier, plus run number for a multi-run dataset, prefilling known information. Dataset creation chooses one run per subject or multiple runs allowed per subject, saved in `nirsight.json`. Import a non-BIDS `.snirf` or `.nirs` as a copy into the selected experiment under `data/bids/`, converting to SNIRF where needed without modifying the original. A native BIDS recording already in the chosen location can open without copying. Configure the experiment in the program; save standard metadata to BIDS files and application settings to `nirsight.json`, initializing it for a new dataset while preserving an existing setup. LSL also uses a selected or new experiment. There is no standalone-file runtime or obligation to preserve old configuration APIs.

BIDS standardizes acquisition and experiment metadata. Store all additional program configuration in one versioned `nirsight.json` at each working dataset's root. This is an intentional application extension for reproducing experiments, including presets, trigger interpretation, classifier groups, baseline rules, and saved run/analysis settings. Other BIDS tools can use the standard data without understanding this file.

The user-selected storage layout is `data/raw/<dataset>/` for preserved original datasets and `data/bids/<dataset>/` for working BIDS datasets, whether imported, corrected, converted, or newly recorded through LSL. Each directory below `data/bids/` is a separate dataset root. New experiments do not need a matching original under `data/raw/`.

Conversion happens once when preparing a source dataset or importing a non-BIDS file. After that, the BIDS directory is the living experiment: edit settings, add recordings and model artifacts, and save analyses there. Opening or saving the imported experiment must not regenerate it from the source. Remove montage/protocol sections, global bundles, and incompatible tooling, including the old training workflow. No compatibility obligation requires retaining those paths. A replacement training script can be written later against the new dataset/model contract.

The current application opens local paths with a Qt file picker. This proposal assumes that meaning of “upload.” A detached uploaded file cannot expose its original siblings or parent directories; a future upload interface would also need the dataset folder or an archive.

### Simpler implementation for experienced users

The plan had grown into a general experiment-management system. The first version can be a small BIDS adapter, one readable configuration file, and an export command integrated with the existing recorder. An experienced user can edit JSON and fix an invalid dataset with a script. That removes the need for configuration-management UI, automatic repair, and a general migration framework; it does not remove timing, channel, or geometry consistency checks.

The user has approved the following simplifications as requirements for the design:

| Simplify | Keep in the first version | Tradeoff |
|---|---|---|
| Configuration | One `nirsight.json`, one active setup, existing settings serializers, a schema version | Reuse a setup by copying/editing the file; no named-template catalogue or setup inheritance |
| Loading | Defaults, then BIDS values for supported fields, then explicit application overrides; GUI edits change the effective settings | No per-field source-tracking framework, review screen, or conflict-resolution UI; errors still identify the file and field |
| Events | Convert embedded/LSL triggers to persisted BIDS events at ingestion; use one event representation for graphs and analysis | No runtime trigger-versus-sidecar switch, duplicate renderer, routine reconciliation or merging; existing sidecars remain authoritative |
| Metadata | A few typed fields needed by processing, including geometry, plus ordinary dictionaries/tables for other read metadata | No universal editable BIDS object model or promise to interpret every field |
| Reproduction | Plain effective-settings records per saved run/result, relative source paths, and code/package versions | No configuration-diff engine, history browser, automatic rollback, or exhaustive all-input hash catalogue |
| Import and preparation | Explicit dataset curation, plus a copy/conversion importer for non-BIDS files; preserve originals | No standalone runtime, dual configuration system, or scientific repair by guesswork |
| Dataset ownership | One living dataset setup with descriptively named models and inline configuration | No global montage/protocol/bundle libraries or model registry |
| LSL export | Existing incremental SNIRF capture followed by one callable finalization routine | On failure retain capture files and let the user rerun the routine; no recovery wizard or background retry service |
| Validation | Focused checks at load/save, plus a documented validator command for curation and release | No full-dataset validator run on each file open or every recording flush |

Geometry, channel order, sampling/time alignment, and event durations still need faithful handling. These are prerequisites for interpreting data, not conveniences for inexperienced users. Preserve unknown metadata already on disk by leaving the source files alone; retain associated metadata when copying a run, and update only fields intentionally changed. Do not build a generic metadata round-trip engine before a concrete import/export case requires it.

The owner subsequently authorized adding genuine architectural simplifications directly, with a structured question only for material behavioral tradeoffs. Adopt the following code-review findings in the technical plan:

* **Direct event labels:** model class definitions map canonical event labels to estimator class indices. Remove `Task.resolve(protocol)`, duplicate unresolved/resolved class metadata and runtime trigger-code lookup. Raw marker values remain ingestion/provenance data; unlabeled events remain visible without invented class ground truth.
* **Shared intervals:** graph shading, event-based baseline and scoring use the same event onset/duration queries. Remove separate next-trigger searches. Keep the first-seconds baseline option; event-based baseline selects the first qualifying finite positive interval by label. Preserve unknown durations/points and exclude ambiguous overlap from single-label scoring.
* **Source-independent scoring:** usable event labels determine whether scoring is possible, rather than marker-stream or protocol presence. Held-out eligibility is checked separately from label availability.
* **One acquisition lifecycle:** dataset/subject/run selection -> Connect and capture -> Stop and finalize. Remove normal connected-but-unrecorded mode, late StartRecording, historical backfill and recapture of file replay. Replay saves only new derivatives referencing the existing acquisition.
* **Direct capture inputs:** pass accepted raw batches, event revisions, setting changes and new predictions to capture as they occur. Remove snapshot reconstruction, full-history trigger counters and settings polling. Use direct calls, ordered sample offsets and stable in-memory event row revisions; do not introduce a message bus or merge legitimate repeated markers.
* **One resolved acquisition description:** resolve channels, geometry, participant information, rate and clock metadata once at load/connection. Consumers reuse it; remove repeated source-versus-settings precedence and identity parsing from display names. Transport status stays separate.
* **Dataset pipeline editing:** retain the stage editor and settings serializers, remove `SavedPresets`, preset-file discovery/catalogue and Save As/Delete workflows. Save the active setup in `nirsight.json`; each model's frozen preprocessing remains separate from the editable display setup.

The recording-failure tradeoff is resolved: if acquisition sample/event persistence fails, stop the run, retain partial files and show the underlying error. The owner explicitly rejected drive-full-specific handling or mitigation as overengineering. No capacity monitoring, alternative destinations, automatic retries or specialized recovery UI. Normal export/metadata correction after capture can still use the previously agreed explicit finalization call.

The latest clarification supersedes the earlier standalone-format plan: `.nirs` is accepted only as an import/conversion source. Native processing works on the resulting dataset-owned SNIRF. Do not implement `.nirs` companion-sidecar matching. Original datasets such as Sport2 and the published finger-tapping dataset must be curated to compliant BIDS for native loading, or selected files must enter through the copy/import path. Missing required metadata is completed through experiment settings; do not label an incomplete import fully compliant or fabricate acquisition facts.

## Analysis

### Sport2 verification

**Verdict: Sport2 is BIDS-organized, but the local copy is not a trustworthy example of fully compliant, internally consistent BIDS.** Its root `dataset_description.json` declares BIDS 1.10.0. It has 20 subject directories, `participants.tsv`, and recording, event, channel, optode, and coordinate sidecars. A read-only inspection of all 20 subject-level SNIRFs and their channel/event tables found:

| Evidence | Finding | Consequence |
|---|---|---|
| `participants.tsv` | 20 participants; `sub-Sub1` has age 18 | Subject matching can populate age without a spreadsheet |
| Each `*_events.tsv` | One row: onset 0, duration 0, trial_type 0, value 0 | This is not the recording's current task schedule |
| Each SNIRF through the existing reader | 52 triggers, 40 raw optical channels | Applying the sidecar blindly would replace meaningful events with a placeholder |
| Each `*_channels.tsv` | 40 rows, all typed `MISC` | Conflicts with the embedded raw optical measurements and declared NIRS channel count |
| Sub1 `_nirs.json` | Task Motor; approximately 10.172526 Hz; 40 channels; 8 sources and 8 detectors | Useful acquisition metadata, not a processing preset |
| Sub1 SNIRF | Measurement data type 1; first stimulus has duration 30 s | Reader currently discards that duration |
| Sub1 coordinate JSON | Units mm, system Other, no system description | Coordinate metadata needs inspection rather than unconditional trust |
| Adjacent `.nirs` files | Local conversion companions; Sub1 has the same 40 optical channels and 52 triggers | Useful compatibility inputs, but not standard BIDS recording files |

[The earlier trigger repair record](outputs/sport2-trigger-import/README.md) explains the event discrepancy: a workbook schedule was inserted into the recordings, while the BIDS event tables were deliberately preserved. Those events reconstruct a prescribed schedule, not recovered hardware timestamps. The importer must not repeat that workbook-based repair or invent condition names from the dataset name.

The official NIRS specification supports SNIRF, and identifies data type 1 as continuous-wave amplitude. This supports the agreed one-time conversion path for `.nirs` before BIDS use. The channel labels contradict that standard and the files' own metadata. This was a targeted structural/content audit, not a completed official BIDS Validator run. The online specification inspected was stable 1.11.2; the dataset declares 1.10.0. A version-aware validator report remains a separate verification step. [NIRS specification](https://bids-specification.readthedocs.io/en/stable/modality-specific-files/near-infrared-spectroscopy.html)

`NIRS-FingerTappingDataset_Published2025` has no root `dataset_description.json`. Curate it explicitly before native loading, or import a selected recording into a new experiment. Do not discover or read `SubjectDemographics.xlsx` during application import.

### Where cleanup is justified

| Location | Current behavior | Proposed change |
|---|---|---|
| `src/fnirs_analyses/analyses_app.py` | Starts with published-dataset file, protocol, protocol baseline, and classifier bundle; includes “never S25” | Start with neutral setup/file selection; keep the example as an explicit development launch configuration |
| `src/fnirs_analyses/replay_headless.py`, `export_montage.py`, `src/fnirs_streaming/replay_stream.py` | Dataset-specific input defaults | Accept explicit paths/settings; keep examples in documentation or tools |
| `src/fnirs_analyses/app/main.py:open_source` | Carries all current settings and bundle into another recording or LSL source | Rebuild effective settings for a new source; preserve them for replay/seek of the same source |
| `formats/snirf.py`, `formats/nirs.py`, `core/channels.py` | File readers construct names and parse them back into channel structure | Build channel identity from explicit source/detector/wavelength fields; preserve display names separately |
| `core/triggers.py`, `core/protocol.py`, `core/blocks.py` | Events have only time/value; duration belongs to the condition and must be positive | Canonical events and shared interval queries; keep trigger mapping at ingestion and remove runtime Protocol dependencies |
| `session/settings.py`, `session/session.py`, montage view | Embedded positions always win; a supplied montage cannot override them | Read and retain BIDS geometry now; define an overrideable effective geometry model for a later editor |
| `processing/base.py`, session age setting/UI | Age is restricted to whole years | Support finite fractional age or explicitly report unsupported values; never silently truncate |
| `session/recording_slot.py`, `recorder.py` | Saves effective settings but lacks BIDS import provenance | Record selected metadata sources, overrides, conflicts, and event mappings |
| `app/tabs/base.py`, session montage/protocol cards, protocol/montage file helpers | Global directories and separate file-library sections | Remove library sections and global folder dependencies; use dataset configuration and standard geometry files |
| `classify/bundle.py`, `session/model_slot.py`, Classify sidebar/views | Bundles loaded from arbitrary/global folders | Dataset-owned named model files, metadata in `nirsight.json`, model terminology, dataset-scoped discovery/save/load |
| `tools/training/`, dependent batch/experiment tools and tests | Legacy training depends on old inputs and bundle conventions | Delete incompatible workflows rather than port them; replace test-only training dependencies with small fixtures where needed |

Keep processing/inference code only where it serves the new experiment workflow. Old protocol/montage controls, access APIs, and serializers may be removed or replaced; preserving their behavior is not a requirement. The new dataset configuration supplies the supported settings, and BIDS metadata supplies acquisition geometry. Remove incompatible tooling rather than maintain it for historical workflows. Historical results and source evidence can remain archived without preserving executable legacy code.

Published-dataset discovery, filename exceptions, exclusions, and spreadsheet age reading currently live in `tools/datasets/finger_tapping.py`. They must not move into the new importer. Remove them and their dependencies where their only callers are retired workflows; retain a helper only for a concrete required curation step or compatible tool. Code history can preserve deleted implementations.

### Proposed implementation boundary

1. **Delegate native loading to MNE-BIDS.** Add an adapter under `formats/bids/` that returns recording and metadata types for dataset sessions. Keep external-file decoding at the import boundary or where still needed for capture/verification. Prefer public APIs and supplement only demonstrated gaps. The GUI chooses dataset membership and recording identifiers before import; import creates a new dataset or adds a recording to the chosen existing one, then enters the normal processing path.
2. **Discover a dataset root and match entities.** Search ancestors for a usable dataset description, then verify the selected subject/session/task/run context. Use MNE-BIDS path handling where supported. Do not identify BIDS from a filename alone. Exclude `sourcedata` and `derivatives` from raw-data auto-import. Read the optional root `nirsight.json` separately, matching saved run/analysis settings to their explicit source identity.
3. **Respect inherited sidecars.** Delegate matching where the library supports it. Supplements must follow the same rules: merge applicable JSON keys from higher to lower directories, and select the applicable lowest-level TSV rather than concatenate tables. Subject optode/coordinate files must work without a task/run in their names. [BIDS inheritance rules](https://bids-specification.readthedocs.io/en/stable/common-principles.html#the-inheritance-principle)
4. **Load directly into session state.** Return recording data, supported metadata, source paths, and actionable diagnostics, and apply supported values to existing controls. No review page or confirmation. Keep unexposed metadata in ordinary dictionaries/tables alongside the typed fields; preserve coordinate frame and units. Invalid configuration raises an error naming its file and field. Missing optional values stay unset; do not invent acquisition facts.
5. **Resolve values in a fixed order.** Start with defaults, apply supported BIDS values, then explicit application overrides. Missing configuration keys mean no override; explicit null clears an optional value. GUI edits change effective settings. A new source rebuilds settings; replay/seek of the same source preserves them. Recheck classifier compatibility when changing sources. This needs a small merge function, not a general provenance or policy engine.
6. **Configure the experiment.** Reuse or replace controls as appropriate; old sections do not need to survive. Supported settings for an imported file are edited in the program and persisted to BIDS metadata or `nirsight.json`. Advanced fields can use direct file editing. LSL uses this same experiment context. Do not add a review screen or a universal metadata editor.

A single blanket “BIDS wins” rule is inadequate. Participant age can fill an unset setting. Declared acquisition rate should be checked against sample timing; it is different from the application's optional processing-rate override. Channel identity must be matched before labels or status are applied, especially when the reader selects only raw columns. Source geometry, imported geometry, and manual montage need a defined selection rule.

**Latest owner clarification: accept triggers as ingestion inputs and use BIDS events throughout runtime.** Convert embedded file triggers once during import/preparation when an applicable event table is absent. Convert incoming LSL markers into the same BIDS event records as they arrive, persist the evolving `*_events.tsv` and accompanying event descriptions, and render/analyze those records. Remove trigger-specific graph rendering, alternate runtime trigger timelines and the per-session event-source switch. This supersedes the earlier selectable-runtime-source proposal while preserving support for both input types.

Trigger-to-event conversion is independent of participant/acquisition/channel/geometry import. Keep condition mappings and roles in dataset settings where needed, without a standalone protocol library. BIDS `onset` and `duration` are the canonical timing fields; retain original marker values and mapped condition names using documented columns. Event origin and the mapping used are provenance, not competing runtime inputs. Preserve zero versus unknown duration and the original clock relationship.

Existing applicable BIDS event tables, including empty ones, are authoritative. If both sidecar events and embedded triggers exist, do not merge them or overwrite the sidecar automatically. Selecting embedded timings instead is an explicit one-time curation operation with provenance; an unavailable requested conversion input errors. On reopening, load the saved event table and never append/reconvert embedded markers. Correct Sport2 separately rather than add placeholder-detection logic. A single zero-time event is not universally invalid.

Normalize trigger-derived durations at ingestion using known source duration, then configured condition duration, then next-marker inference only where that block interpretation is explicitly configured. Unresolved duration remains `n/a`; update the same event row when an endpoint becomes known. Record whether duration was measured, configured or inferred. Graphs consume the resulting duration and do not independently reconstruct blocks from raw triggers. Existing BIDS event durations, including unknown values, remain as declared unless explicitly curated. Live graphs use immutable snapshots of the same rows being persisted rather than rereading the TSV per marker. Flush at bounded capture intervals and on stop; late markers may require sorted row rewrites. A capture write/flush failure stops the run and retains incomplete files with the error. Finalization preserves this table instead of re-extracting triggers.

### What “automatic settings” can cover

| Metadata | Expected use | Limit |
|---|---|---|
| Participant row | Fill participant age and show identity | Missing, duplicate, invalid, or differently unitized age needs handling |
| Acquisition JSON | Show task, declared rate and device details; check consistency | Does not select filters, baseline, or classifier |
| Channel/optode tables | Channel descriptions, bad-channel metadata, positions and units | Validate identity and geometry; do not remap signal columns by guesswork |
| Events and descriptions | Names, onsets, durations and canonical labels | Task/rest/baseline roles and classifier grouping remain user choices unless explicitly described by a supported mapping |

BIDS age can be fractional, and its metadata can specify units; the current integer-only application contract is narrower. [Participant metadata](https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/data-summary-files.html#participants-file)

BIDS events can overlap and use zero, positive, or unavailable duration. Preserve original labels and optional values; models map canonical labels directly to their ordered class indices, without an intermediate runtime trigger-code system. Onsets are relative to the first stored sample: translate once into the existing recording/session clocks. Do not infer a block's duration solely from the next event when an explicit duration exists. These changes also need propagation through file sources, chunks, replay, snapshots, block analysis, and recording output; changing the parser alone will still lose information. [Event specification](https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/events.html)

## Goals vs. Non-Goals

* **In scope:** GUI selection of new/existing dataset and participant/experiment identifiers when loading a new file; native BIDS loading; non-BIDS copy/import into the selected experiment; in-program configuration/save; selected event input; experiment-owned LSL; geometry/metadata retention; named models; curation; removal of standalone sessions, old library sections/storage, and incompatible tools including old training.
* **Agreed format scope:** `.snirf` and `.nirs` can be import sources. Import copies/converts to a dataset-owned SNIRF. No standalone-file processing mode or `.nirs` companion-sidecar compatibility layer.
* **Out of scope for the first implementation:** A complete metadata editor, every BIDS modality/derivative pipeline, automatic scientific choices, guessed repair of external datasets, published-dataset spreadsheet auto-import, and replacement of the retired training/batch toolchain.

### One dataset directory

The agreed directory organization puts standard data and application configuration together. Use `nirsight.json` for the application configuration; the example model names below illustrate dataset ownership:

```text
data/
  raw/
    Sport2FingerTapping/                 # preserved originals
    NIRS-FingerTappingDataset_Published2025/
  bids/
    Sport2FingerTapping/                 # corrected working dataset
      dataset_description.json
      nirsight.json                      # configuration and model metadata
      participants.tsv
      participants.json
      sub-Sub1/
        nirs/
          sub-Sub1_task-Motor_run-1_nirs.snirf
          sub-Sub1_task-Motor_run-1_nirs.json
          sub-Sub1_task-Motor_run-1_channels.tsv
          sub-Sub1_task-Motor_run-1_events.tsv
          sub-Sub1_task-Motor_run-1_events.json
          sub-Sub1_optodes.tsv
          sub-Sub1_coordsystem.json
      derivatives/
        nirsight/                        # outputs and dataset-owned models
          dataset_description.json
          models/
            rest-vs-tapping-lda.joblib
            finger-classification-svm.joblib
          sub-Sub1/
            nirs/
    concentration-study/                # new experiment recorded through LSL
      dataset_description.json
      nirsight.json
      sub-01/
        ses-01/
          nirs/
```

Raw SNIRF, event tables, channel tables, and optode/coordinate sidecars use BIDS conventions. Store applied geometry in the appropriate recording context instead of depending on the global `montages/finger_tapping_2025.json`. A reusable probe template is still a setup resource: it must not be presented as measured subject geometry until applied with its provenance.

`nirsight.json` replaces scattered application settings as the normal save location. Keep one active setup containing trigger roles/groups, event-source choice, processing parameters, baseline and quality settings, LSL selection preferences, and dataset-owned model records. Reuse applicable protocol/preset serialization inside this file, without retaining their global library interfaces. Planned protocols describe setup; `events.tsv` records what happened in a run. Reusing a setup means copying/editing configuration, without a named-setup manager.

For reproducibility, retain a plain effective-settings record per saved recording/analysis ID in this file, with source/model paths and software/schema versions. Do not overwrite earlier records when editing the active setup. If analysis-relevant settings change during a saved live run, append the new settings with their effective time; this can be a simple list, with no revision/diff/history subsystem. Save the file atomically. Keep paths relative to the dataset. Models and output arrays remain referenced data artifacts. Referenced inputs must be preserved for a faithful rerun; code access or a settings record alone does not reproduce subsequently changed data. Use existing hashing helpers where needed for a concrete reproducibility check rather than build a full input catalogue.

Standard BIDS metadata remains authoritative for acquisition facts. Store application-only choices and explicit analysis overrides in the custom file; reference standard metadata instead of maintaining competing editable copies. A saved run's effective snapshot documents what was actually used. Loading an external BIDS dataset without this optional file should still work using application defaults. The custom file is data, not executable code, and needs explicit schema/version handling. Confirm how the selected validator handles this documented extension without suppressing validation of the actual BIDS data.

Analysis results belong under the application derivative dataset, with its own description, generator version, and links to input recordings. Link each result to its effective-settings snapshot in the root configuration file. Give separate analyses distinct identities so changing settings does not overwrite earlier results. Use applicable BIDS derivative conventions; custom classifier outputs remain documented application formats where no standard applies. [Derivatives](https://bids-specification.readthedocs.io/en/stable/derivatives/introduction.html), [derivative provenance](https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/dataset-description.html#derived-dataset-and-pipeline-description)

An analysis override of age or geometry is saved with its settings record, leaving acquisition metadata intact. A curation script may correct the working dataset. Never change preserved originals under `data/raw/` through ordinary Save or curation. Use a one-time script to consolidate legacy settings and migrate applied geometry into BIDS files; preserve the old files for historical experiments, without maintaining automatic fallback to all legacy directories.

### One-time migration and living experiments

For new-file loading, provide one small GUI form: choose/create the dataset and enter/select the participant. On dataset creation choose one run per subject or multiple runs allowed per subject; store `run_mode: "single"` or `run_mode: "multiple"` in `nirsight.json`. Ask for a run number only in multi-run mode. The owner confirmed that “experiment number” means run number. Task/session/acquisition remain separate BIDS entities; task comes from experiment setup, and existing entities are retained. Cancellation writes nothing. A new destination initializes its metadata and `nirsight.json`; an existing one keeps its settings, models, results, and recordings. Detect recording-name collisions and conflicting existing participant metadata rather than overwriting them. This is import placement, not a loaded-settings approval screen. Reopening the same stored recording does not create another copy.

For new recordings, single-run mode uses `sub-01/nirs/sub-01_task-tapping_nirs.snirf`; multi-run mode uses `sub-01/nirs/sub-01_task-tapping_run-01_nirs.snirf`. BIDS uses an optional `run-<index>` entity, required for repeated acquisitions with otherwise identical entities, rather than separate single-run and multi-run dataset formats. The dataset-wide mode is an application policy. Single mode permits at most one raw NIRS recording per subject across the dataset and rejects a second acquisition; multiple mode allows unequal run counts, including subjects with only one run. Preserve native filenames, including an explicit run index on a sole recording. Absence of a run entity or current run counts cannot establish dataset intent; choose the policy when adopting an existing dataset without it, before adding recordings, and validate against existing contents. Policy changes must not silently rename data or invalidate references; any required restructuring is explicit curation. The same rules apply to LSL capture. [BIDS run entity](https://bids-specification.readthedocs.io/en/stable/appendices/entities.html#run), [NIRS entity table](https://bids-specification.readthedocs.io/en/stable/appendices/entity-table.html#near-infrared-spectroscopy-nirs)

Training/evaluation separation uses actual recording identities, not the mode flag. Save complete BIDS identities and dataset-relative training input paths in the model record. Held-out evaluation must exclude all recordings used for fitting/tuning. Ordinary inference/replay on training data may remain available but must not be reported as held-out evaluation. These requirements constrain the model/result contract and future training tools; they do not bring rebuilding the deleted trainer into scope.

1. Preserve existing source data and legacy artifacts, including the earlier Sport2 backups/repair manifests. Produce and verify each initial BIDS working dataset once. Do not reimport the non-BIDS published dataset's spreadsheet as part of application loading.
2. Consolidate global protocol/preset configuration into the dataset's `nirsight.json`, applied montage geometry into BIDS optode/coordinate files, existing selected models into its model directory, and relevant analysis outputs under its derivatives. Model-to-dataset ownership must be assigned explicitly where legacy names/training records are ambiguous; do not infer ownership from a convenient filename.
3. Verify retained recordings/settings/model artifacts before retiring old paths. Archive data/provenance where needed; delete incompatible training/batch/experiment code, runtime fallback, global defaults, and obsolete UI helpers. Remove obsolete tests/docs and fix surviving callers rather than leave broken imports. Compatibility with historical executable workflows is not required.
4. Thereafter, Save updates the dataset, Record appends a run, models follow the dataset contract, and Analyze writes results there. Native BIDS needs no conversion. A non-BIDS import adds a copied/converted recording to the GUI-selected new or existing dataset. Reopening it does not reconvert. Import may add to an existing experiment but must not overwrite its setup or recordings.

### Dataset-owned models

Use a descriptive name such as `rest-vs-tapping-lda` or `finger-classification-svm`, unique within the owning dataset. Save the binary under `derivatives/nirsight/models/<name>.<format>`; `.joblib` is the current example, not a requirement for every future estimator. The root `nirsight.json` stores the named model record, relative artifact path, and the metadata needed to use it. This directory is an application convention under derivatives, not a standardized BIDS model format.

Keep the useful contents of today's `BundleInfo`: feature/channel selection, class ordering, preprocessing, windowing, baseline, sample-rate/wavelength expectations, training input identity, metrics, seed, and code version. Rename the model storage/API/UI concepts and consolidate metadata; do not simplify a trained model into an estimator file with its inference contract missing. No per-model `bundle.json` or global `bundles/` lookup remains in the new normal path.

The Classify UI selects models by descriptive name from the active dataset. Changing datasets clears the old selection and loads that dataset's configured model, if any. Every recording session has an owning experiment, including imported non-BIDS files. Future training scripts must write the dataset model contract; the old training implementation is deleted, not ported as a prerequisite. Cross-dataset reuse is an explicit artifact/metadata copy with compatibility checks, not a global registry.

Writing a model under a name referenced by saved results must not silently replace it. Use another descriptive name rather than a model-version service. Preserve inference compatibility checks. Update commands, snapshots, UI labels, surviving tools/tests/docs; remove obsolete training code instead of renaming it into the new architecture. Settle exact runtime type/module names during drafting.

`raw` in this local layout means preserved source datasets; the BIDS standard also uses “raw” to describe curated acquisition data. Corrected acquisition recordings under `data/bids/` therefore remain BIDS raw data even though they are outside the local `data/raw/` folder. Keep separate experiment/dataset identity and trigger-protocol identity internally: the current Protocol type only describes event interpretation, while the proposed directory contains the entire experiment.

### MNE-BIDS boundaries verified during brainstorming

MNE-BIDS is not installed in the current environment; MNE 1.12.1 is. The following checks used the official MNE-BIDS 0.20.0 documentation/source, not a successful local round-trip test.

* The reader loads events and channel metadata. Its current sidecar attachment code does not read `optodes.tsv`; geometry therefore needs a supplement to preserve and apply sidecar positions/frame/units independently of embedded SNIRF geometry. Participant age is converted into a birthday using measurement date, so retain the original participant row for exact age and other fields. Extract embedded events before BIDS annotation replacement when needed for one-time conversion; runtime uses the resulting event table. [Reader source](https://mne.tools/mne-bids/stable/_modules/mne_bids/read.html)
* The writer packages an existing SNIRF by copying it. It is not the incremental writer for incoming LSL samples. Keep a validated incremental SNIRF capture stage, then reopen the completed capture and use MNE-BIDS to organize/export it. Changes to an in-memory montage or annotations must not be assumed to rewrite the copied SNIRF. [Writer source](https://mne.tools/mne-bids/stable/_modules/mne_bids/write.html)
* The public writer combines supplied events with annotations. Build a single selected event set before export to avoid duplication, and preserve durations through annotations rather than only sample-index events. [Writer API](https://mne.tools/mne-bids/stable/generated/mne_bids.write_raw_bids.html)

These are bounded adapters around the chosen library. Test supported metadata round trips explicitly; `Raw.info` alone does not preserve every field. Keep extra JSON keys/table columns as ordinary data and preserve source files. Supplement only demonstrated gaps; do not promise arbitrary BIDS rewriting or invent a general replacement for MNE-BIDS.

### LSL recording and export

Require a selected/new dataset and explicit subject name/ID before connecting to LSL, plus run number in multi-run mode. GUI and headless APIs both enforce this before opening inlets; discovery may list streams without connecting. The subject field is the BIDS participant label, never the stream name; invalid labels require correction rather than silent rewriting. Task/session/acquisition come from the dataset setup where applicable. Connect establishes a dataset-owned acquisition that persists samples and canonical BIDS event records, not an anonymous preview followed by optional identity assignment. Enforce run policy/collisions before connection and reuse incremental SNIRF capture. Save evolving event sidecars alongside pending samples; retain markers arriving before the first sample until the timing origin is known. Without any samples, retain pending evidence instead of publishing an orphan event table. On stop, flush and finalize the existing sample/event capture into BIDS, preserving the events used by live graphs. Keep capture files if finalization fails for manual correction/retry; no recovery UI or background retries. Preserve timing/gaps and report missing acquisition facts. Run the full dataset validator explicitly during curation/release.

The current recorder already appends samples and late triggers to SNIRF, but uses the stream name as SubjectID, writes zero duration for every trigger, and stores montage coordinates without a full coordinate-frame model. These must be addressed before calling the export BIDS-complete. Capture observed marker times; if configured durations are used, record that they were configured rather than measured. Preserve processing-setting changes during a run, not just the final settings snapshot.

Once an editor changes optode positions, update the exported SNIRF geometry and applicable sidecars consistently. Retain the original coordinate frame and units alongside normalized internal coordinates; a conversion to millimetres alone is not a coordinate-frame transform. Unknown or template positions must remain distinguishable from measured ones.

### Sport2 curation

Preserve the source dataset under `data/raw/Sport2FingerTapping/` and prepare the corrected copy under `data/bids/Sport2FingerTapping/`, using the authoritative trigger timing source supplied/identified by the user. Validate it and use it as the working BIDS example. The existing local files already include earlier repairs; retain the prior backup/repair provenance and do not label them untouched acquisition originals. Reconcile the repair manifest and schedule with the authoritative source. Correct event tables and embedded events consistently, channel typing/names, and coordinate descriptions where evidence supports the values. Preserve sample values, timing, and auxiliary data. Keep conversion/repair scripts and provenance. Preserve nonstandard `.nirs` companions as source/conversion artifacts rather than raw BIDS recordings. No dataset files have been moved or modified during this brainstorm.

## Alternatives Weighed

* **MNE-BIDS with an application adapter: selected direction.** Delegate standard supported operations and curate Sport2 separately. Retain narrowly scoped supplements for unsupported metadata, canonical event records, one-time embedded-trigger conversion and incremental LSL sample/event capture. Verify with a local round-trip experiment before promising complete coverage.
* **Custom BIDS resolver as the primary implementation: rejected.** It duplicates library responsibilities. Add only the resolution/parsing needed for demonstrated gaps, with inheritance and ambiguity tests.
* **Only read same-stem neighboring JSON/TSV.** Rejected as the complete solution: it misses inherited and subject-level metadata. Sport2's own optode files demonstrate this.
* **Repair Sport2 automatically on import: rejected.** Curate a separate corrected dataset explicitly; the importer should handle standard input without Sport2-specific branches.
* **Keep incompatible historical tools: rejected by the owner.** Delete old training and incompatible dependent workflows. Preserve useful data/results, not a permanent compatibility obligation. A new training script can be written later.
* **A mandatory loaded-settings review: rejected by the user.** Populate existing controls directly and use inline diagnostics.
* **Treat every saved setting as a standard BIDS field: rejected.** Put standard metadata in standard files and document application-specific recipes/results within the same workspace. This preserves interoperability without giving custom fields invented standard meanings.
* **Separate application configuration directories within each dataset: replaced by one root file.** Consolidate settings into `nirsight.json`, including historical run/analysis snapshots, while keeping binary models and results as referenced artifacts.
* **General experiment-management features: deferred.** An experienced user can edit configuration, run conversion scripts, and rerun a failed export. Omit named-setup catalogues, history/diff UI, automatic migration/repair, generic metadata editing, and recovery orchestration. Keep plain saved effective settings and data-integrity checks.
* **Repeated conversion on opening/saving an experiment: rejected.** Importing a non-BIDS file does create a new copy/conversion. Thereafter the resulting BIDS experiment is authoritative and must not be rebuilt over later edits or recordings.
* **Global montage/protocol libraries and bundles: rejected.** Consolidate setup under the dataset and use descriptively named dataset-owned models. Retain geometry, trigger interpretation, and model inference contracts; remove their old global storage/UI workflows.
* **Standalone runtime and `.nirs` companion-sidecar paths: rejected.** Keep only external-file decoding needed to import a copy into the BIDS experiment workflow.

## Key Decisions & Staging for Next Steps

All work uses a BIDS experiment. New-file loading includes GUI selection of a new/existing dataset and subject identity, plus run number in multi-run mode. Dataset creation saves the single/multiple policy in `nirsight.json`; “experiment number” is confirmed to mean BIDS run index. Non-BIDS files are copied/imported into that destination and configured/saved there; native recordings already in the selected dataset are not duplicated. LSL is experiment-owned. Remove legacy sections/storage, standalone sessions, and incompatible tools without requiring replacements. Preserve originals, one-time import semantics, existing dataset contents, simple configuration, selected events, and model contracts. Track actual training recordings to keep recorded fitting/tuning inputs out of held-out evaluation, regardless of dataset mode. Exact schemas, import completion, durations, model metadata, and deletion dependencies remain design work.

Suggested stages after clarification and review:

1. **Prove and prepare once.** Test the MNE-BIDS adapter on a valid fixture and corrected Sport2 copy. Design/run explicit source/configuration/model migration, with `.nirs` conversion where needed, preservation of originals, and refusal to overwrite existing working datasets.
2. **Replace the old setup paths.** Add non-BIDS copy/import, dataset-owned settings/models, native BIDS loading, selected events, and saved effective settings. Remove standalone sessions, global libraries, old training, and incompatible dependent tools. Reuse only code that fits, and update/remove affected tests/docs.
3. **Operate on the living dataset.** Connect in-program setting saves, capture finalization, model loading/storage, and analyses to the experiment. Check import/reload, dataset switching, and manual export retry. Defer replacement training tools and broad management/editor features.

Acceptance checks should target the new boundary: GUI new/existing dataset selection and identifier entry; persisted single/multiple policy and conditional run input; single-mode rejection of a second acquisition for the same subject; multi-mode subjects with unequal run counts; preservation of native BIDS identities; native opening without duplicate copy; SNIRF copy and NIRS conversion into either destination kind; cancellation with no writes; collision detection; preservation of existing configuration/models/recordings and source files; setting persistence in BIDS and `nirsight.json`; reopening without reconversion; and experiment-owned LSL. Cover event/time/channel/unit integrity, metadata completion, dataset/model switching, inference behavior, model training identity persistence and exclusion of fitting/tuning recordings from held-out evaluation, and capture-export-reload. No published spreadsheet reads or imports of deleted tooling. Use small runtime test fixtures rather than the retired training stack.

## Approved concept and next-phase handoff

Native BIDS and non-BIDS file import converge on one experiment workflow: copied/converted recordings, standard metadata, editable `nirsight.json`, dataset-owned models, and results under `data/bids/<dataset>/`. Preserve original data, never reconvert an already imported experiment during normal operation, and remove standalone sessions, old montage/protocol sections, global bundles, and incompatible training/tool code as part of the rework.

The user asked Codex to perform `egm-draft` using this brief, with DeepSeek reviewing the completed design. This is owner-approved brainstorming, not a completed formal Goldfish review. Draft the design and concrete cleanup/migration plan before implementation; use the EGM drafting skill's section workflow and prepare the review handoff after the draft is complete.
