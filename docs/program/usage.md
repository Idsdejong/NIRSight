# Running the program

Run commands from the repository root after following [setup](setup.md).

## Datasets

The program works in BIDS datasets under `data/bids/<dataset>/` ([formats](formats.md#bids-dataset)).
A dataset holds its recordings with their BIDS files, the program's settings for it in
`nirsight.json` (marker map, baseline rule, pipeline, quality thresholds, processing rate and the
selected model) and its models in `derivatives/nirsight/models/<name>.json` with
`<name>.joblib`. Positions come from the subject's `optodes.tsv`, the age from
`participants.tsv`; neither is a program setting. Opening a recording writes the BIDS files it
lacks (events, channels, optodes from the SNIRF, the participant row) into its dataset, so keep
originals under `data/raw/` and never open them in place.

New datasets are made in the Session tab (**New dataset…**: a name and the task label for new
recordings). Until the import form exists (M13.12), recordings get into a dataset with
`fnirs_analyses.formats.bids.write.import_recording`, for example S01R1 and S01R2:

```powershell
uv run python -c "from fnirs_analyses.formats.bids.paths import recording_path as p; from fnirs_analyses.formats.bids.write import import_recording as i; d='data/bids/finger-tapping-2025'; [i(f'data/NIRS-FingerTappingDataset_Published2025/S01/S01R{r}_TRIM.nirs', p(d, '01', 'tapping', r)) for r in (1, 2)]"
```

(after creating `finger-tapping-2025` with task `tapping` in the app). The Sport2 dataset is
converted with `tools.datasets.sport2_to_bids` ([development tools](../development/tools.md)).
No tool fits a model yet: training was removed in M13.3 and will be re-added.

## Headless replay

To replay a recording through the `fnirs_analyses` engine without a GUI, edit `DATASET`,
`RECORDING` (relative to the dataset) and `SPEED` at the top of
`src/fnirs_analyses/replay_headless.py` and run it. The settings and the model come from the
dataset's `nirsight.json`. By default it replays S01R2 of `data/bids/finger-tapping-2025`.

```powershell
uv run python src/fnirs_analyses/replay_headless.py
```

It prints the session's messages and one status line a second (time, state, backlog, baseline,
quality flags, latest marker), and exits when the replay ends. With a model the line also shows
the model: `warming up, first prediction at 30.5 s` at first, then the prediction
(`tapping P 0.92 since 213.5 s`), the balanced accuracy against chance with the scored seconds,
and the blocks right.

## Desktop application

To watch the classification live in the Qt app, edit `DATASET` and `RECORDING` at the top of
`src/fnirs_analyses/analyses_app.py` and run it. By default it replays S01R2 of
`data/bids/finger-tapping-2025` at real time with that dataset's settings and model, and opens on
the Classify tab.

```powershell
uv run python src/fnirs_analyses/analyses_app.py
```

The header shows the dataset and recording and how many marker values are named, and the replay controls (pause,
restart, speed, position). Drag the position bar to move in time: forward computes every sample up
to the target fast, back starts the replay again up to the target, so nothing after it is known. The Classify tab shows the prediction now with the expected class, the model checks,
the last 2 minutes as a strip of predicted and expected classes, and the scores so far. Without
markers named like the model's class labels there is nothing to score against, so the strip shows the moment each
prediction refers to and its confidence, and the Behaviour section gives switches per minute, hold
times and the uncertain share per class. Choose another of the dataset's models, or None, in its
sidebar.

The Session tab lists the datasets and the chosen one's recordings, and opens one (Open, or a
double click). Another recording of the same dataset keeps the settings and model; one of another
dataset opens with that dataset's. Every settings change and model choice is saved to the
dataset's `nirsight.json` at once, and once more when the app closes or switches datasets. The
sidebar also shows what the source provides, positions and age included. Its marker map and
baseline rule apply at once.
The Markers card names marker values: give each a name and a role (baseline, rest, task, ignore)
in the table, or add the unmapped values seen so far; a valid edit applies at once. Every marker
lasts until the next one.
The view preset TS-inspired processes as Turbo-Satori 2.2's default preprocessing does (its
optical density, Beer–Lambert with scale 200, and its moving-average low-pass and high-pass);
its Beer–Lambert needs the participant's age from `participants.tsv`, and the processing sample
rate is set in the Session tab's Method settings card.

Signals shows raw intensity, optical density or hemoglobin, one linked plot per measure, with
task-role bands and marker labels. Pick pairs with the filter and All/None, and choose a
10–120 s window or the whole run. Eight selected pairs keep their colours; additional pairs draw
as thin grey context lines. Hover shows the coloured pairs' values across all panels. The side
cards show the latest markers and stream diagnostics. Without positions, hemoglobin falls back
to optical density and explains why.

Quality lists every pair, sorted by baseline SCI, with frozen good/check/bad counts, per-wavelength
CV and cardiac share, and SCI over the last 60 s. Click a row or press Enter to toggle that pair
in the selection shared with Signals. Thresholds are read-only; “Change in Session” opens the
baseline controls. The bar at the bottom shows the session's newest message. Response remains a
placeholder for its later milestone.

Pipeline edits the view preset. It starts with the view preset, or with a built-in (Reference,
TS-inspired) chosen under "Start from". Each stage card picks a method (Standard, TS implementation,
DSPFilters) and shows its parameters, its status (standard, verified, unverified) and its
assumed parts. Add, move, turn off or remove filter stages; optical density and Beer–Lambert
always stay. The frequency response shows each filter's gain and the whole chain's, against the
view preset's. "Apply and recompute" makes the draft the view preset and recomputes the history;
Revert goes back to the view preset. Presets aren't saved as files.

## Live input

For live input, choose **Session → LSL stream → Discover**, choose a regular data stream and
same-host, picked or no markers, then **Connect**. Names come from the sender. Until LSL capture
into a dataset (M13.13), a stream has no positions, so no Hb. Markers must be whole numbers or integer text. Both inlets use clocksync only,
so timestamp gaps stay visible. The old Textual monitor and live plot have been retired.

Freeze in the live transport row holds the analysis tabs while acquisition, processing and
recording continue. Session stays live. Reconnect starts a new session.

## Recording

Live connections record by default; turn **Record this session** off to opt out, or toggle it on
mid-session to include all history so far. Choose the root before recording. Each ignored
`recordings/<date_time>_<stream>/` folder holds only `recording.snirf`: raw data, markers and
positions. SNIRF stores session-axis float64 times so replaying it with the same settings
and model gives identical predictions. A recording error stops recording and shows its reason;
input keeps running. The root and current on/off state carry over on reconnect.
