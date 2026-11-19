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
recordings). **Open file…** opens a recording of a dataset under `data/bids` directly and imports
any other `.nirs` or `.snirf` file first. The import form asks for:

- the dataset (or **New dataset…**);
- the subject label (letters and digits);
- the run, the next free one for that subject and task unless you pick another; a taken run
  keeps **Import** off and names the free one;
- the age, for a participant without a `participants.tsv` row (optional; a known participant's
  age is shown and kept);
- where positions will come from: the subject's BIDS files, else the file; with neither, Hb is
  unavailable until the Positions card sets them (below).

**Import** copies a SNIRF byte for byte (a `.nirs` file is converted), writes its BIDS files with
`trial_type` from the dataset's marker map, and opens the new recording. BIDS files next to the
file are ignored. An existing recording is never replaced, and an error shows in the message
bar; a failure partway leaves what was written, and importing again writes only what is still
missing. Scripts can call `fnirs_analyses.session.dataset.new_dataset(root, name, task)` and then
`import_file(source, dataset, subject, run, age=)`, for example S01R1 and S01R2 into a new dataset
`my-study` (task `tapping`). Its marker map starts empty, so `trial_type` holds the raw values:

```powershell
uv run python -c "from fnirs_analyses.session.dataset import import_file as i, new_dataset as n; d = n('data/bids', 'my-study', 'tapping'); [i(f'data/raw/NIRS-FingerTappingDataset_Published2025/S01/S01R{r}_TRIM.nirs', d, '01', r) for r in (1, 2)]"
```

The published datasets are converted whole, marker map and all, with
`tools.datasets.finger_tapping_to_bids` and `tools.datasets.sport2_to_bids`
([development tools](../development/tools.md)).
Models are fitted and tested with the training tools ([tools README](../../tools/README.md#training-and-evaluation)).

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
(`tapping P 0.92 since 213.5 s`), the trial-locked balanced accuracy (its mean over t = 1–10 s
since onset) against chance with the trials, and the blocks right.

## Desktop application

To watch the classification live in the Qt app, run `src/fnirs_analyses/analyses_app.py`. It
starts with nothing open, on the Session tab: choose a dataset and a recording and Open it (it
replays at real time with that dataset's settings and model), import a file with Open file…, or
connect a stream.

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
TS-inspired, Sweep preset) chosen under "Start from". Each stage card picks a method (Standard, TS implementation,
DSPFilters) and shows its parameters, its status (standard, verified, unverified) and its
assumed parts. Add, move, turn off or remove filter stages; optical density and Beer–Lambert
always stay. The frequency response shows each filter's gain and the whole chain's, against the
view preset's, and the group delay each costs at the haemodynamic frequencies. "Apply and recompute" makes the draft the view preset and recomputes the history;
Revert goes back to the view preset. Presets aren't saved as files.

## Robotic hand

The Hiwonder uHand UNO taps the fingers the model predicts while Classify's Predict switch is on
Always. Plug it in by USB, switch its battery on (USB alone can't power the servos, and a low
battery makes it jerk or drop off USB) and close the Arduino IDE's Serial Monitor. The board must
run `uhand_s.ino`, which answers `servo:angle` commands. Test the hand alone first; it taps each
finger, then closes and opens the hand:

```powershell
uv run python -m fnirs_bci.try_hand
```

In the app, load a model and choose Predict: Always. The hand connects by itself ("Robotic hand
connected on COM9" in the message bar): a model whose class is a finger taps that finger, a
class of several fingers (`tapping ← thumb, …, little`) taps them together, and rest opens the
hand. Without a hand nothing happens. See the [specification](specification.md#robotic-hand).

## Positions

**Session → Positions** shows the open recording's positions on a map with each channel's
distance. **From file…** opens in `data/montages/`, the presets folder (`uv run python -m
tools.datasets.export_montages` writes the finger-tapping-2025 and Sport2 presets there), and
takes any `optodes.tsv` with its `coordsystem.json` next to it. A file that doesn't cover every
pair of the source is refused with the missing pairs named, and nothing is written. Otherwise,
after a question when the subject has positions, it becomes the subject's `optodes.tsv` for all of
its runs, and the session recomputes Hb at once, also during a capture.

## Live input

For live input, choose **Session → LSL stream**, the dataset in the sidebar and a regular data
stream in the table (Discover searches again), and the markers: the Experiment tab's triggers
(the default for a dataset with run designs: the program's own trigger stream, opened at once
and read without a discovery), same host, picked from the table, or none. Then fill in the new
recording below the table: the subject, the run (the next free one unless you pick another), the
age for a new participant. A subject without optode files streams without Hb until the Positions
card sets them (below), also during the capture. **Connect** stays off until the recording can
be made. Channel names come from the sender and must read `S#_D# <nm>` (also `S1-D1:760` or
`S1 - D1 760`), or be described in the stream's channel metadata as Aurora does (labels `1-1:1`
with a type and a wavelength per channel); when a stream mixes raw wavelength channels with others, such as Aurora's frame
counter, HbO and HbR, only the raw ones are read, and "What the source provides" counts the
rest as ignored. Markers may be text or numbers. Both inlets use clocksync only, so timestamp
gaps stay visible. The old Textual monitor and live plot have been retired.

Connecting starts the capture: raw samples and markers go to
`sourcedata/nirsight/<recording name>` in the dataset as they arrive, in session seconds and
float64. Freeze in the transport row holds the analysis tabs while acquisition, processing and
capture continue; Session stays live. Then:

- **Stop** closes the stream, finalizes the capture into the recording (with `events.tsv`, whose
  `trial_type` comes from the marker map, and the participant and optode files when new) and
  opens it. Replaying it with the same settings and model gives the live result exactly.
- **Discard** closes the stream and deletes the capture, so a quick signal check doesn't use up a
  run number.
- Opening another source or closing the app while capturing counts as Stop.

A capture write error (a full disk) stops the run and shows the error; the partial capture stays,
to be stopped (finalized) or discarded. A failed finalization leaves the capture in
`sourcedata/nirsight/`; `fnirs_analyses.session.dataset.finish_capture(recording)` finishes it
from a script.

## Experiment

The **Experiment** tab shows a run's cues, one word in white on black (the marker's name from the
marker map, in capitals, `+` between trials, and during the initial and final rest the phase's
`text` from `stimulus.json`, else `+`), and sends a trigger to LSL on every change. Its
run designs are the dataset's `stimulus.json` ([format](formats.md#file-formats)); for the own
NIRSport2 recording, `uv run python -m tools.datasets.failed_attempt_own` creates the dataset with its
marker map and designs. Choose the dataset (it follows the open source's), a design (its summary
line names the trial order, e.g. "shuffled rounds"), the seed and run (**Next balanced seed**
finds a seed whose session has every required ordered pair of conditions) and
where cues show: this tab, or full screen on another monitor, with progress and **Stop** in the
tab. The trigger stream (named in `stimulus.json`, `Trigger` by default) opens by itself once the
dataset has run designs, and stays open until the app quits. **Start** stays off until the design
is valid, every condition has a name in the marker map and the stream is open, and while a
capture runs that doesn't read the trigger stream (Discard it and Connect again with the
Experiment tab's triggers). Without a capture a run still starts, as a dry run. **Countdown**
beside Start (0 s by default) delays the run: the cue screen counts the seconds down, no trigger
goes out and no log is written until the run itself starts, and Esc or Stop cancels it without a
question. Esc on the cue screen asks to stop the run. Each run's log (the draw and every trigger's planned and sent time)
goes to `sourcedata/nirsight/` beside the capture.

Checklist for a recording, with Aurora and the program on the same computer (the steps in
brackets are the rehearsal's, below):

1. Windows: display sleep and notifications off. Start the program and choose the dataset on the
   Session tab: the trigger stream opens.
2. Aurora: Trigger In = `Trigger`, press Test connection, start recording (Aurora stores triggers
   only while it records). [Start the simulator.]
3. Session → LSL stream: the data stream `Aurora`, markers the Experiment tab's triggers, subject
   and run, **Connect**. Connect starts the capture.
4. Experiment: design, seed, run, the countdown if you need time to settle, **Start**.
5. **Stop** in the program (finalizes the capture), then stop Aurora. [**Discard**, or Stop to
   keep the rehearsal, then Ctrl+C in the simulator.]

### Rehearsal without the device

`fnirs_streaming.replay_stream` stands in for Aurora: it streams a recorded file as `Aurora` in
Aurora's column layout (a frame counter, the two raw wavelength blocks, HbO and HbR as zeros),
reads `Trigger` as Aurora's Trigger In does, echoes each trigger on `NIRStarTriggers`, and on
Ctrl+C writes the triggers it read with their frames to `recordings/aurora_simulator_<UTC>_triggers.tsv`.
It starts at once and loops; the file is its first argument (default: the Sport2 recording of
Sub1, run 1).

```powershell
uv run python -m fnirs_streaming.replay_stream
```

Each trigger's `frame_lsl_time` in that file and its `lsl_time` in the run's stimulus log agree to
within one frame, as the pilot checks against Aurora's own file. Run one copy of the program and of
the simulator at a time: two outlets of the same name (two `Trigger`s, two `Aurora`s) make a
reader pick either.
