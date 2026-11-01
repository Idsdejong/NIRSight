# File formats

All JSON files carry `"format"` and `"version"`; loaders reject unknown versions with a message.

**Protocol** (`protocols/<name>.json`):

```json
{
  "format": "fnirs-analyses/protocol",
  "version": 1,
  "name": "Finger tapping 2025",
  "triggers": [
    {"value": 1, "name": "initial rest", "role": "baseline", "duration_seconds": 20},
    {"value": 2, "name": "rest", "role": "rest", "duration_seconds": 10},
    {"value": 3, "name": "thumb", "role": "task", "duration_seconds": 10},
    {"value": 8, "name": "final rest", "role": "ignore", "duration_seconds": 20}
  ],
  "groups": {"tapping": [3, 4, 5, 6, 7]}
}
```

(Values 4–7 omitted here: index, middle, ring, little.)

- `duration_seconds` is optional; other entry fields are rejected.
- Values are unique, and entry and group names are unique together.
- Every group value needs an entry.

**Preset** (`presets/<name>.json`), version 2: name, `copied_from` (left out when there is none)
and the ordered stages, each with `kind`, `method`, `enabled` and its method's `params`.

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
  gaps, because a bundle keeps a preset snapshot.
- `kind` is a key of `STAGES` and `method` one of its methods; `params` are that method's fields.
  A placeholder method loads and saves, but a pipeline can't be built from it.
- The chain is checked by walking the domains from `raw`: every stage must take the domain it is
  in, and the preset must end in Hb. So optical density and Beer–Lambert come exactly once, in
  that order, and can't be turned off.
- Version 1 (a Beer–Lambert object and a filter list) is refused: "make it again from a built-in
  preset, or retrain the bundle that holds it".

**Montage** (`montages/<name>.json`): name, units (`mm`), source and detector positions, and the
channel pairs. Chosen in Session for a source without positions. `montage_from_recording` and
`export_montage.py` export a `.nirs` or `.snirf` that has positions; missing positions raise ValueError.
The versioned reference file is montages/finger_tapping_2025.json (S01R1).

```json
{
  "format": "fnirs-analyses/montage",
  "version": 1,
  "name": "positions from S01R1_TRIM.nirs",
  "units": "mm",
  "sources": [[x, y, z], ...],
  "detectors": [[x, y, z], ...],
  "pairs": ["S1_D1", "S1_D3", ...]
}
```

Source *k* in a pair name is `sources[k − 1]`. Only `mm` is accepted; readers convert a file's
unit (`mm`, `cm`, `m`) on reading.

**Recordings** (`.nirs`, `.snirf`; incremental SNIRF writing in formats/snirf_writer.py):

- **Trigger values.** One rule serves both formats (`formats/conditions.py`). A condition's value
  is its name when the name is an integer (`"3"`). Otherwise it is the condition's number: the
  column of `s` + 1 in `.nirs`, or *k* of `stim<k>` in SNIRF.
  - A name that isn't just the value is kept as a stim name, for the Session tab.
  - Two conditions with the same value are an error.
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

**Recording folders:** recording.snirf plus session.json, optional protocol.json, preset.json,
montage.json, messages.csv, and model_<n>_<bundle>/{bundle.json,predictions.csv}. session.json has
format `fnirs-analyses/recording`, version 2, source name/kind/channel names/rate/marker source,
first_sample_source_seconds, started (ISO 8601), baseline_rule, thresholds, montage_name,
participant_age_years, processing_sample_rate_hz (each null when not set), and `time_axis: "session"`. The nominal rate is also stored as metaDataTags/SamplingRate in SNIRF,
so replay uses exactly the rate used for live processing; older files infer it from sample times.
MontageName and MontagePairs preserve the montage identity/coverage, alongside the standard probe
position datasets and LengthUnit mm. Each measurementList stores channelName to preserve the
sender's original parsed spelling. Raw time/data datasets are resizable float64.

## Bundle

**Bundle** (a folder; in code `Bundle(info, model)`, and snapshots carry the `BundleInfo` only):

- `bundle.json` (`BundleInfo`), keys in this order: `format`, `version`, `name`, `task`
  (`{name, classes: [{name, labels}]}`), `classes` (`[{name, labels, values}]`, the model's
  column order), `model_kind`, `feature_input` (`{tap, channels, features}`), `window`
  (`{window_seconds, step_seconds, delay_seconds}`), `sfreq`, `wavelengths_nm`, `preset` (the full
  preset file, header included), `baseline_rule`, `protocol_name`, `training_files`
  (`[{name, sha256}]`), `training_metrics` (`{name: number}`), `seed`, `git_commit` (or null),
  `created` (ISO 8601, UTC). Strict: unknown and missing keys are errors.
- Saving refuses a folder that already holds a bundle unless told to overwrite. Every load
  problem, a broken `model.joblib` included, is an error naming the folder.
- The current model file next to it is `model.joblib` (the whole sklearn pipeline).
  The planned GRU format is recorded with [M11](../development/plans/implementation.md#m11-gru-leave-one-run-out-ts-comparison).
- joblib files can run code when loaded: load only bundles you made.


The comparison-only NTC format is documented with the
[TS replication tools](../development/turbosatori/replication.md#export-file-format);
batch artifact contracts are in [development tools](../development/tools.md#training-evaluation-and-batch).
