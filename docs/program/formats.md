# File formats

All JSON files carry `"format"` and `"version"`; loaders reject unknown versions with a message.

**Marker map** (`MarkerMap`, M13.7): the name and role of each marker value, keyed by the raw
value as a string. It is never a file of its own: it is embedded where it is used (the session
settings; `nirsight.json` from M13.11), so it has no header.

```json
{
  "1": {"name": "initial rest", "role": "baseline"},
  "2": {"name": "rest", "role": "rest"},
  "3": {"name": "thumb", "role": "task"},
  "8": {"name": "final rest", "role": "ignore"}
}
```

- Roles: `baseline`, `rest`, `task`, `ignore`. Each entry has exactly `name` and `role`.
- Values are unique; two values may share a name. There are no durations and no groups: a block
  lasts until the next strictly later marker, and a model's classes group the names.

**Preset**, version 2: name and the ordered stages, each with `kind`, `method`, `enabled` and
its method's `params`. A preset is never a file of its own: it is embedded where it is used
(a model's `preset`).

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
  gaps, because a model keeps a preset snapshot.
- `kind` is a key of `STAGES` and `method` one of its methods; `params` are that method's fields.
  A placeholder method loads and saves, but a pipeline can't be built from it.
- The chain is checked by walking the domains from `raw`: every stage must take the domain it is
  in, and the preset must end in Hb. So optical density and Beer–Lambert come exactly once, in
  that order, and can't be turned off.
- Version 1 (a Beer–Lambert object and a filter list) is refused: "make it again from a built-in
  preset, or retrain the model that holds it".

**Montage** (`Montage`): source and detector positions in mm and the pairs they cover. It has no
file of its own (M13.11): a recording's positions come from its dataset's `optodes.tsv` and
`coordsystem.json` ([BIDS dataset](#bids-dataset)). Source *k* in a pair name is
`sources[k − 1]`; readers convert a file's unit (`mm`, `cm`, `m`) to mm.

**`nirsight.json`** (M13.11), in each dataset's root and listed in `.bidsignore`: the program's
settings for that dataset, and nothing BIDS has a place for. Written by the app when the settings
or the model change; a missing file is written with the defaults and the first recording's task.

```json
{
  "schema_version": 1,
  "task": "tapping",
  "markers": {"1": {"name": "initial rest", "role": "baseline"}, "...": {}},
  "baseline": {"kind": "baseline_markers"},
  "processing": {"pipeline": {"format": "fnirs-analyses/preset", "...": "..."},
                 "sample_rate_hz": null},
  "quality": {"sci_good": 0.8, "sci_bad": 0.6, "cv_check_percent": 7.5, "cv_bad_percent": 15.0},
  "response": {"pages": [{"3": 1, "4": -1}], "linear": true, "high_pass": true,
               "serial_correlation": true, "high_pass_cutoff_hz": 0.006,
               "expected_run_seconds": 600.0, "refit_seconds": 5.0},
  "model": "rest-vs-tapping-lda"
}
```

- `schema_version` other than 1 is an error; unknown or missing keys are errors, except
  `response`, which came in M12.3: a file without it reads with the default GLM settings.
- `task`: the task label of new recordings. `markers`: the marker map. `baseline`: the baseline
  rule. `processing`: the view preset (the embedded preset) and the processing sample rate (null:
  the source's). `quality`: the thresholds. `response`: the Response GLM's contrast pages (a weight
  of 1 or −1 per marker value; an empty list means one page with every condition at +1), its
  confounds, serial correlation and refit interval; every key is required. `model`: the name of
  a model in
  `derivatives/nirsight/models/`, or null.
- It is written through a temporary file, so a failed write keeps the old one.

**`stimulus.json`** (M14), in a dataset's root and listed in `.bidsignore`: the run designs the
Experiment tab draws from (`core/stimulus.py`). The app only reads it (Reload reads it again); a
dataset tool writes it (`tools.datasets.failed_attempt_own`) and it is edited by hand. A dataset
without it has no designs.

```json
{
  "format": "fnirs-analyses/stimulus",
  "version": 2,
  "trigger_stream": "Trigger",
  "designs": [
    {"name": "random", "start": {"value": 1, "seconds": 30},
     "conditions": [{"value": 3, "repetitions": 4}, {"value": 9, "repetitions": 4}],
     "trial_seconds": 10,
     "gap": {"value": 2, "min_seconds": 12, "max_seconds": 20, "step_seconds": 1},
     "order": "rounds", "max_in_a_row": 1, "gap_around": false,
     "end": {"value": 8, "seconds": 30}}
  ]
}
```

- Another `format` or `version` is an error (version 1, with its `shuffle` flag, is not
  read); so are unknown keys. `trigger_stream` (default
  `Trigger`) is the LSL name of the outlet, which must equal the recorder's Trigger In name.
- A design: `start` and `end` (a marker value and seconds, or null; an optional `text` is what
  the screen shows during the phase, e.g. `"INITIAL REST"`, else the cross), the `conditions` (a marker
  value and its repetitions, each value once; an optional `text` is what its cue shows instead
  of the marker's name in capitals, e.g. `"+"` for a cued rest that looks like the pause; the
  marker and its name stay the same), `trial_seconds`, the `gap` between trials (null:
  trials back to back), `order` (required: `"listed"`, `"rounds"` or `"shuffled"`; another value is
  an error naming the three), `max_in_a_row` (default 2), `gap_around` (default false: a gap
  before the first and after the last trial too) and `gap_after_last` (default false: a gap after
  the last trial only, before the end phase). Marker values are whole numbers 1–255,
  durations > 0 s. A gap is `min_seconds` plus a whole number of `step_seconds` (default 1) up to
  `max_seconds`, each equally likely; the bounds must be whole steps apart. A design with no
  conditions is its phases (a resting state).
- **The draw** (`draw_run(design, seed, run)`): one generator, `numpy.random.default_rng([seed,
  run])`, draws the trial order and then the gaps, so a seed, a run and a design always give the
  same steps. A run has as many rounds as the repetitions' greatest common divisor, and each
  round lists the same share of every condition, in the listed order: 4 of each gives 4 rounds
  of one each, 9, 6 and 3 give 3 rounds of 3, 2 and 1.
  - `"listed"`: the rounds as listed, one after another; `max_in_a_row` is ignored.
  - `"rounds"`: the same rounds, each shuffled on its own, so every condition comes once before
    any comes again. With equal repetitions a streak is at most 2 (a round's last and the next
    round's first), so `max_in_a_row: 1` never shows the same cue twice in a row.
  - `"shuffled"`: all trials shuffled together.

  A random order is redrawn whole until no condition comes more than `max_in_a_row` times in a
  row, at most 10 000 times, then the draw is an error. The steps are: start, (gap), trial, gap,
  trial, …, (gap), end.
- **Balance** (`required_pairs`, `balanced`, `balanced_seed`): a session's runs 1 to N are
  balanced when every required ordered pair of conditions follows each other at least once:
  every pair of different conditions, and a condition after itself only for `"shuffled"` with
  `max_in_a_row` 2 or more (36 pairs of six conditions, else 30). A listed order is the same for
  every seed, so the seed search tries one.

**Stimulus log** (M14): one per run, in `sourcedata/nirsight/` beside the captures, as
`<recording>_stimulus_<UTC start>.json` (e.g. `sub-01_task-tapping_run-03_stimulus_20261116T101500Z.json`),
or `stimulus_<UTC start>.json` when no capture runs. Written at Start and rewritten when the run
ends, through a temporary file. Format `fnirs-analyses/stimulus-log`, version 2 (it embeds the
version 2 design):

- `design` (as in `stimulus.json`), `seed`, `run`, `runs_in_session`, `trigger_stream`,
  `started_utc` (ISO 8601), `capture` (the capture's file name, or null) and `state` (`running`,
  `completed` or `aborted`);
- `steps`, one per step: `value`, `cue`, `seconds`, `planned_onset_seconds` from the run's start,
  and once sent `sent_offset_seconds` (on the monotonic clock, from Start) and `lsl_time` (the
  trigger's LSL time stamp); both null for a step not sent.

**Recordings** (`.nirs`, `.snirf`; incremental SNIRF writing in formats/snirf_writer.py):

- **Marker values.** One rule serves both formats (`formats/conditions.py`). A condition's value
  is its name when it has one (`"3"`, `"rest"`), else its number as a string: the column of `s` + 1
  in `.nirs`, or *k* of `stim<k>` in SNIRF. A captured text marker therefore reads back as itself.
  - Two conditions with the same value are an error.
  - Stim durations are ignored.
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

**Written SNIRF** (a capture, M13.13, or a converted `.nirs`): raw intensities and markers,
nothing else. Settings, messages and predictions aren't saved; a replay gets its settings from the
dataset's `nirsight.json`. A capture is written to `sourcedata/nirsight/<recording name>` until
Stop finalizes it ([BIDS dataset](#bids-dataset)); its times are on the session axis (the first
sample at 0.0 s), its markers too (a marker sent before the first sample is negative), and its
SubjectID is the subject label. The nominal rate is stored as metaDataTags/SamplingRate in SNIRF,
so replay uses exactly the rate used for live processing; older files infer it from sample times. Markers are written one stim group
per value, named by the value, so each reads back as itself. Positions are the standard probe
datasets with LengthUnit mm (the MontageName and MontagePairs tags went in M13.11; the pairs are
read from the measurement list). Each measurementList stores channelName to preserve the
sender's original parsed spelling. Raw time/data datasets are resizable float64. Without a
creation time (a converted `.nirs`), MeasurementDate and MeasurementTime are `unknown`.

## BIDS dataset

`formats/bids/` (M13.9) reads and writes BIDS NIRS datasets with the project's own code: no MNE,
only NIRS, and only the files below. It is the app's working context from M13.11
([design](../development/plans/bids-datasets.md)): every opened recording is read through it.

```text
<dataset>/
  dataset_description.json        Name, BIDSVersion 1.10.0, DatasetType raw
  participants.tsv / .json        participant_id, age (years; n/a when unknown)
  .bidsignore                     nirsight.json, stimulus.json
  sub-01/sub-01_scans.tsv         filename, acq_time
  sub-01/nirs/
    sub-01_task-<task>_run-01_nirs.snirf
    sub-01_task-<task>_run-01_nirs.json / _channels.tsv / _events.tsv / _events.json
    sub-01_optodes.tsv / sub-01_coordsystem.json
  sourcedata/nirsight/            LSL captures until they are finalized; the stimulus logs
  derivatives/nirsight/dataset_description.json
  derivatives/nirsight/models/<name>.json and <name>.joblib   the dataset's models
  nirsight.json                   the program's settings (above)
  stimulus.json                   the run designs (above), when the dataset has any
```

- **Names.** A recording is `sub-<label>[_ses-<label>]_task-<label>[_acq-<label>]_run-<index>_nirs.snirf`.
  New recordings use subject, task and run, written as `run-01`; the next free run counts
  existing recordings and captures of that subject and task. Existing session and acquisition
  entities are kept.
- **Which file applies** (`find_sidecar`): from the recording's folder up to the dataset root,
  the first folder with a file whose entities are a subset of the recording's wins; two such files
  in one folder are an error. Nothing is merged, so a subject's `optodes.tsv` serves all its runs
  and a dataset-level `task-<task>_events.tsv` serves every run of that task.
- **Read** (`read_bids_recording`): samples, channels and the rate from the SNIRF; markers from
  `events.tsv` (`onset` and `value` only; a file without both columns is an error naming it; rows
  with value `n/a` are skipped) at first sample time + onset; positions from `optodes.tsv` (optodes
  `S<k>`/`D<k>`, numbered without gaps, else no positions) in the `NIRSCoordinateUnits` of
  `coordsystem.json`, converted to mm; the age from the subject's `participants.tsv` row.
  Embedded SNIRF stimuli and positions are never read directly.
- **Missing files are written first.** Reading, importing and finalizing write whichever of these
  doesn't apply yet, and never replace one that does: `events.tsv`/`.json` (from the recording's
  markers), `channels.tsv`, `nirs.json`, the subject's `optodes.tsv`/`coordsystem.json` (from the
  SNIRF's positions, else none) and the participant row (age `n/a`
  unless given; columns the program doesn't know are `n/a`). So opening a recording can write
  into its dataset.
- **`events.tsv`**, one row per marker:
  - `onset`: the marker time minus the first sample time, written with `repr()`, so it reads back
    bit for bit;
  - `duration`: until the next strictly later marker, the last until the last sample (the block
    rule);
  - `trial_type`: the marker's name from the given names, else the raw value;
  - `value`: the raw marker.

  `events.json` describes `trial_type` (with its levels) and `value`. SNIRF keeps one stim group
  per value, so markers at one time come back grouped by value.
- **`channels.tsv`**: one row per raw column (`name` as in the SNIRF, type `NIRSCWAMPLITUDE`,
  source `S<k>`, detector `D<k>`, `wavelength_nominal`, units `n/a`). **`nirs.json`**: TaskName,
  SamplingFrequency, the channel, source and detector counts, PowerLineFrequency and
  SoftwareFilters `n/a`, RecordingDuration. Both are written, never read.
- **Import** (`import_recording(source, target, *, age, names)`): refuses a target whose
  SNIRF exists, writes the missing files and the `scans.tsv` row (acq_time from the SNIRF's
  MeasurementDate and MeasurementTime, else `n/a`), then puts the SNIRF in place last: a `.snirf`
  is copied byte for byte, a `.nirs` converted. BIDS files around the source are ignored.
- **Positions** (`write_positions(target, *, optodes=None, montage=None)`, M12.7): the one path
  that replaces files. It writes the optode files that apply to the recording, else the
  subject's: a chosen `optodes.tsv` and the `coordsystem.json` next to it are copied as they are;
  edited positions are written in mm, keeping the other `coordsystem.json` fields (landmarks
  converted to mm). The app checks a chosen file first (`read.check_optodes`): it must have its
  `coordsystem.json` with known units, number its optodes without gaps and cover every pair of
  the source, else it is refused with the reason and nothing is written.
- **Presets** (`data/montages/`, M12.7): `<name>_optodes.tsv` with `<name>_coordsystem.json`, the
  folder Session's From file… opens in; `tools.datasets.export_montages` writes the first ones
  from the finger-tapping-2025 and Sport2 datasets.
- **Finalize** (`finalize_capture(capture, …)`): the same with a move from
  `sourcedata/nirsight/<file name>` as the last step; the file name gives the target.
- **The SNIRF is the commit point.** A failure before it leaves no SNIRF at the target, and
  calling again writes only what is still missing.
- **Validation.** A test runs the official validator (`bids-validator-deno`, a dev dependency) on
  a SNIRF import with positions, a `.nirs` import and a finalized capture, and expects no errors;
  it is skipped when the validator is missing. Its warnings are recommended fields the program
  can't know (manufacturer, cap, authors, …).

## Model

**Model**: two files with one name, `<name>.json` and `<name>.joblib`. In code it is
`Model(info, estimator)`, and snapshots carry the `ModelInfo` only.

- `<name>.json` (`ModelInfo`), version 2, keys in this order: `format`
  (`fnirs-analyses/model`), `version`, `name`, `classes` (`[{name, labels}]`: the marker names
  each class accepts, in the estimator's column order), `algorithm`, `feature_input`
  (`{tap, channels, features}`), `window` (`{window_seconds, step_seconds, delay_seconds}`),
  `sfreq`, `wavelengths_nm`, `preset` (the full preset, header included),
  `processing_sample_rate_hz` (a number, or null for the source's rate), `baseline_rule`
  (`first_seconds` or `baseline_markers`) and `training`. Strict: unknown and missing keys are
  errors. Version 1 is refused; no version-1 models were kept.
- `preset`, `processing_sample_rate_hz` and `baseline_rule` record what training computed the
  signal with. The model classifies the session's signal; the model checks compare these with the
  session's settings and warn on a difference.
- `training` lists what the model was trained on, per dataset:

  ```json
  "training": [
    {"dataset": "sport2",
     "recordings": [
       {"entities": {"sub": "Sub5", "task": "Motor", "run": "01"},
        "from_seconds": 35.5, "until_seconds": 250.0}]}
  ]
  ```

  - `dataset` is the dataset's folder name; `entities` are the recording's BIDS entities, in
    file-name order. A recording is matched on both, so the same entities in another dataset
    folder are another recording.
  - `from_seconds` and `until_seconds` are the span the training windows covered: from the first
    window's start (its end − W) to the last window's end, in s from the recording's first sample,
    the session's time axis. `from_seconds < until_seconds`, both finite.
  - Each dataset appears once and each recording once. An empty list means no recorded training
    data (test models).
- **Never test on trained time.** In a replay of a recording the model was trained on, it issues
  only the window ends `e ≥ until_seconds + W`, so no window holds a trained sample; the time
  before is neither predicted nor scored (the time before `from_seconds` too, for now). When
  `until_seconds + W` is past the recording's end, no window fits and the model is blocked.
- `algorithm` is informational: the program shows it and never acts on it.
- `<name>.joblib` is the fitted estimator (an sklearn pipeline); its `predict_proba` gives one
  column per class.
- Saving never overwrites: when either file exists it refuses ("… exists; choose another model
  name"). Every load problem, a missing or broken `.joblib` included, is an error naming the file.
- The planned GRU format is recorded with [M11](../development/plans/implementation.md#m11-gru-leave-one-run-out-ts-comparison).
- joblib files can run code when loaded: load only models you made.


The comparison-only NTC format is documented with the
[TS replication tools](../development/turbosatori/replication.md#export-file-format).
