# BIDS-aware recording import and dataset-independent setup

* **Author:** Codex, with project owner
* **Date:** 2026-11-02
* **Status:** Initial investigation and working hypothesis. Open questions remain; no Goldfish review or implementation has started.

## Overview

Opening a recording in its original dataset directory should discover applicable BIDS metadata, explain what it found, and use supported values to prepare the session. Standalone recordings and LSL must retain manual configuration. BIDS supplies recording and experiment descriptions; it does not generally supply this application's processing preset, classifier, baseline policy, or task/rest interpretation.

The current application opens local paths with a Qt file picker. This proposal assumes that meaning of “upload.” A detached uploaded file cannot expose its original siblings or parent directories; a future upload interface would also need the dataset folder or an archive.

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

The official NIRS specification supports SNIRF, and identifies data type 1 as continuous-wave amplitude. Therefore `.nirs` companion support must be described as an application extension. The channel labels contradict that standard and the files' own metadata. This was a targeted structural/content audit, not a completed official BIDS Validator run. The online specification inspected was stable 1.11.2; the dataset declares 1.10.0. A version-aware validator report remains a separate verification step. [NIRS specification](https://bids-specification.readthedocs.io/en/stable/modality-specific-files/near-infrared-spectroscopy.html)

`NIRS-FingerTappingDataset_Published2025` has no root `dataset_description.json`. Treat it as standalone data, as requested. Do not discover or read `SubjectDemographics.xlsx` during application import.

### Where cleanup is justified

| Location | Current behavior | Proposed change |
|---|---|---|
| `src/fnirs_analyses/analyses_app.py` | Starts with published-dataset file, protocol, protocol baseline, and classifier bundle; includes “never S25” | Start with neutral setup/file selection; keep the example as an explicit development launch configuration |
| `src/fnirs_analyses/replay_headless.py`, `export_montage.py`, `src/fnirs_streaming/replay_stream.py` | Dataset-specific input defaults | Accept explicit paths/settings; keep examples in documentation or tools |
| `src/fnirs_analyses/app/main.py:open_source` | Carries all current settings and bundle into another recording or LSL source | Separate reusable user preferences from metadata and overrides belonging to one recording |
| `formats/snirf.py`, `formats/nirs.py`, `core/channels.py` | File readers construct names and parse them back into channel structure | Build channel identity from explicit source/detector/wavelength fields; preserve display names separately |
| `core/triggers.py`, `core/protocol.py`, `core/blocks.py` | Events have only time/value; duration belongs to the condition and must be positive | Preserve event-level duration, including zero/unknown and varying durations; keep interpretation in Protocol |
| `session/settings.py`, `session/session.py`, montage view | Embedded positions always win; a supplied montage cannot override them | Make effective montage selection explicit if “all settings configurable” includes overriding embedded geometry |
| `processing/base.py`, session age setting/UI | Age is restricted to whole years | Support finite fractional age or explicitly report unsupported values; never silently truncate |
| `session/recording_slot.py`, `recorder.py` | Saves effective settings but lacks BIDS import provenance | Record selected metadata sources, overrides, conflicts, and event mappings |

These are not all dataset hacks. The event and channel changes address general format limitations exposed by BIDS. Existing per-sample methods, Turbo-Satori compatibility methods, optical coefficients, protocol editing, and LSL controls should remain unless separately shown to be obsolete.

The earlier code separation has already moved published-dataset discovery, filename exceptions, exclusions, and spreadsheet age reading to `tools/datasets/finger_tapping.py`. `openpyxl` is a tools dependency, not a runtime dependency. Keep these helpers available only to explicitly invoked historical experiments unless the user also wants those workflows removed. Do not move them into the new importer.

### Proposed implementation boundary

1. **Keep signal readers independent of directory context.** `read_recording(path)` should continue decoding the selected file. Add BIDS discovery/parsing under `formats/bids/`, returning core metadata types and diagnostics. Session preparation combines those results with settings; format code must not import SessionSettings or Qt. This follows the existing enforced layer boundaries.
2. **Discover a dataset root and match entities.** Search ancestors for a usable dataset description, then verify the selected subject/session/task/run context. Do not identify BIDS from a filename alone. Exclude `sourcedata` and `derivatives` from raw-data auto-import. Use a bounded search and reject ambiguous matches.
3. **Resolve inherited sidecars.** Match metadata to the recording's entities. Merge applicable JSON keys from higher to lower directories; select the applicable lowest-level TSV rather than concatenating tables. Subject optode/coordinate files must work without a task/run in their names. [BIDS inheritance rules](https://bids-specification.readthedocs.io/en/stable/common-principles.html#the-inheritance-principle)
4. **Prepare an import result before starting replay.** Return the recording, metadata candidates, source paths, and warnings. Expose this through session APIs to both GUI and headless callers. Do not read sidecars directly in widgets or alter processing algorithms to recognize dataset names.
5. **Resolve values explicitly.** Distinguish defaults, imported values, manual overrides, and explicit clearing. An ordinary SessionSettings instance cannot indicate which default-valued fields the user deliberately chose. Keep overrides when replaying/seeking the same recording; reset recording-specific imported state on a new source. Recheck classifier compatibility when changing sources.
6. **Keep configuration available.** Show the origin of imported values and provide override/reset-to-imported controls. LSL and non-BIDS paths use the same settings controls with no dataset discovery. Missing optional metadata should leave a value unknown/configurable. Invalid or conflicting metadata should produce a field-specific diagnostic rather than silently discarding all metadata.

A single blanket “BIDS wins” rule is inadequate. Participant age can fill an unset setting. Declared acquisition rate should be checked against sample timing; it is different from the application's optional processing-rate override. Channel identity must be matched before labels or status are applied, especially when the reader selects only raw columns. Source geometry, imported geometry, and manual montage need a defined selection rule.

**Confirmed requirement: support both triggers and sidecar events.** File sessions must allow selection of embedded triggers or applicable BIDS event sidecars when available, even when the two agree. Live LSL sessions continue to use incoming markers with a configurable protocol. BIDS support must not make event sidecars a prerequisite for analysis.

Event-source selection is independent of other metadata import. Choosing embedded triggers must still allow participant age, acquisition information, and channel/optode metadata to come from BIDS. Selecting sidecar events must not remove manual protocol editing. Use one event timeline for analysis; do not silently merge the two or double-count events. Preserve the selected source and any mapping in saved provenance.

The default when both event sources exist remains open, as does whether a conflict requires a choice before event-dependent analysis. A single zero-time event is not universally invalid and must not trigger a Sport2-specific fallback heuristic. For Sport2, selecting embedded triggers should retain its 52 events while reporting the discrepant sidecar; selecting the sidecar should expose its actual single event without inventing a task schedule.

Both paths should feed shared analysis code. An event may have an explicit duration from SNIRF or a sidecar, or an unknown duration from an onset-only trigger. Keep protocol-defined duration and the existing next-trigger behavior available for trigger-based operation. The proposed precedence is explicit event duration, then configured condition duration, then next-trigger inference when applicable; retain unknown/open-ended states for live input. This precedence is a design proposal, not yet an agreed rule. A zero-duration event must remain distinguishable from an event whose duration is unknown.

### What “automatic settings” can cover

| Metadata | Expected use | Limit |
|---|---|---|
| Participant row | Fill participant age and show identity | Missing, duplicate, invalid, or differently unitized age needs handling |
| Acquisition JSON | Show task, declared rate and device details; check consistency | Does not select filters, baseline, or classifier |
| Channel/optode tables | Channel descriptions, bad-channel metadata, positions and units | Validate identity and geometry; do not remap signal columns by guesswork |
| Events and descriptions | Names, onsets, durations and stable internal codes | Task/rest/baseline roles and classifier grouping remain user choices unless explicitly described by a supported mapping |

BIDS age can be fractional, and its metadata can specify units; the current integer-only application contract is narrower. [Participant metadata](https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/data-summary-files.html#participants-file)

BIDS events can overlap and use zero, positive, or unavailable duration. Preserve the original event labels and optional values, with a deterministic saved mapping when internal integer trigger codes are needed. Onsets are relative to the first stored sample: translate once into the existing recording/session clocks. Do not infer a block's duration solely from the next event when an explicit duration exists. These changes also need propagation through file sources, chunks, replay, snapshots, block analysis, and recording output; changing the parser alone will still lose information. [Event specification](https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/events.html)

## Goals vs. Non-Goals

* **In scope:** BIDS-aware local file opening; selectable embedded-trigger or sidecar event input for files; trigger-based LSL input; shared headless preparation; metadata diagnostics and provenance; continued manual setup for files and LSL; removal of application startup assumptions tied to the published dataset.
* **Proposed compatibility scope:** `.nirs` files with a matching BIDS entity stem can use the surrounding metadata after consistency checks, visibly identified as compatibility mode. Never silently substitute the adjacent SNIRF or assume a cropped/resampled conversion shares its timing.
* **Out of scope unless requested:** Converting datasets to BIDS, rewriting Sport2 sidecars, reading dataset-specific spreadsheets, BIDS export, whole-dataset batch browsing, arbitrary derivative support, and automatically choosing scientific analysis policies.

## Alternatives Weighed

* **Delegate loading to MNE-BIDS.** Evaluate before committing to a custom resolver: it already reads event/channel sidecars and exposes channel mismatch handling. The project already depends on MNE, though MNE-BIDS would be new. Counterpoint: its Raw-based loading must be adapted to the existing Recording/source architecture, `.nirs` compatibility still needs separate handling, and Sport2's inconsistent sidecars remain a problem. Run a small compatibility experiment against a valid fixture and Sport2; do not assume behavior or reject it on dependency size alone. [MNE-BIDS reader](https://mne.tools/mne-bids/stable/generated/mne_bids.read_raw_bids.html)
* **Small metadata adapter around existing readers.** Current working preference because it preserves source contracts and keeps compatibility handling explicit. Counterpoint: inheritance, event semantics, and diagnostics create maintenance work. Use an established public resolver if the experiment shows it fits; avoid private dependency APIs or an accidental whole-dataset indexing service.
* **Only read same-stem neighboring JSON/TSV.** Rejected as the complete solution: it misses inherited and subject-level metadata. Sport2's own optode files demonstrate this.
* **Repair Sport2 automatically on import.** Rejected: that hides dataset changes and repeats dataset-specific behavior in the application. Use Sport2 as a conflict-handling example and a separate valid fixture for successful BIDS import.
* **Remove all published-dataset tools.** Not justified by runtime cleanup alone; these tools preserve reproducible past experiments and are already outside the installed application.

## Key Decisions & Staging for Next Steps

The user's established constraints are BIDS-based setup, support for both triggers and sidecar events, preserved manual configuration for LSL/non-BIDS input, and no spreadsheet auto-import for the published dataset. Event-source defaults, duration precedence, and conflict handling remain proposals or open questions.

Suggested stages after clarification and review:

1. Define imported fields, precedence, conflict handling, and `.nirs` compatibility. Evaluate MNE-BIDS and obtain a validator report with the applicable schema version.
2. Add root/entity discovery, inheritance, import diagnostics, and participant/acquisition metadata. Keep default file decoding unchanged.
3. Remove name-derived channel identity where explicit fields exist; preserve event duration throughout transport and analysis; add metadata application with consistency checks.
4. Add import origins/overrides to session setup, fix source-change carryover, and remove dataset-specific startup defaults.
5. Save import provenance and validate GUI/headless equivalence.

Acceptance checks should include a valid synthetic BIDS dataset, inheritance and ambiguity, optional sessions, fractional/missing ages, unrelated siblings, unknown event labels, variable/zero durations, overlapping/negative-onset events, auxiliary/processed channels, source changes, and `.nirs` alignment mismatches. Verify embedded-trigger selection with BIDS age/geometry still imported, sidecar selection without duplicate embedded events, saved event-source choices, and onset-only LSL input with manually configured protocol durations. Sport2 must surface the 52-versus-1 event discrepancy and channel typing conflict. Standalone published data must open without touching its workbook; LSL must retain manual settings. Existing layer, format, replay, and session tests remain relevant.

Next clarification: when a file has both embedded triggers and BIDS events, how should the application choose the initial event source?
