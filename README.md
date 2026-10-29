# fNIRS concentration

Python tools for a NIRx NIRSport2/Aurora fNIRS setup: LSL streaming and analysis.

| Package in `src/` | What it is |
|---|---|
| `fnirs_streaming` | LSL transport tools: inspect and validate the Aurora stream, record it to SNIRF, and replay a file or a mock stream over LSL. |
| `fnirs_analyses` | A Qt app and headless tools to view fNIRS signals and run classifiers live. See [src/fnirs_analyses/docs/plan.md](src/fnirs_analyses/docs/plan.md). |
| `fnirs_offline` | **Deprecated.** The earlier offline analysis, kept for reference; nothing new uses it. |

Set up the environment with `uv sync --locked` (details in [setup.md](setup.md)), then:

```powershell
uv run pytest
uv run ruff check .
```

To train a classifier bundle, edit the constants at the top of
`src/fnirs_analyses/train_bundle.py` (`FILES`, `SCHEME`, `MODEL_KIND`, `BASELINE`, `WINDOW`,
`OUTPUT`) and run it. By default it trains LDA rest vs tapping on S01R1 and saves it to
`bundles/s01r1_lda_rest_vs_tapping/` (git-ignored). The accuracy it prints is in-sample, not a
test score.

```powershell
uv run python src/fnirs_analyses/train_bundle.py
```

To compare classifiers, edit the constants at the top of `src/fnirs_analyses/batch_run.py`
(`SUBJECTS`, `SCHEMES`, `CANDIDATES`, `REFERENCE`, `BASELINE`, `WINDOW`, `SEEDS`, `NAME`) and run
it. By default it compares LDA, the linear SVM, logistic regression and XGBoost on S01–S03 for
both label schemes: per subject it trains on the earlier runs and tests on the last, replaying it
through the live model, so the numbers are the ones the app shows for that file and bundle. It
prints a line per result and writes `outputs/analyses/<time>_<name>/` (git-ignored): the settings
with input hashes, features, folds, predictions, results, the bundles and `summary.md` (mean ± SD
per model and paired differences against the SVM). Set `SUBJECTS = None` for every subject.

```powershell
uv run python src/fnirs_analyses/batch_run.py
```

To replay a recording through the `fnirs_analyses` engine without a GUI, edit the constants at the
top of `src/fnirs_analyses/replay_headless.py` (`FILE`, `BUNDLE`, `PROTOCOL`, `BASELINE`, `SPEED`)
and run it. By default it replays S01R2 with that bundle; set `BUNDLE = None` for no model.

```powershell
uv run python src/fnirs_analyses/replay_headless.py
```

It prints the session's messages and one status line a second (time, state, backlog, baseline,
quality flags, latest trigger), and exits when the replay ends. With a bundle the line also shows
the model: `warming up, first prediction at 30.5 s` at first, then the prediction
(`tapping P 0.92 since 213.5 s`), the balanced accuracy against chance with the scored seconds,
and the blocks right.

To watch the classification live in the Qt app, edit the constants at the top of
`src/fnirs_analyses/analyses_app.py` (`FILE`, `STREAM`, `PROTOCOL`, `BASELINE`, `BUNDLE`, `SPEED`) and run
it. By default it replays S01R2 at real time with the bundle above and opens on the Classify tab.

```powershell
uv run python src/fnirs_analyses/analyses_app.py
```

The header shows the source and protocol, the view preset, and the replay controls (pause,
restart, speed, position). Drag the position bar to move in time: forward computes every sample up
to the target fast, back starts the replay again up to the target, so nothing after it is known. The Classify tab shows the prediction now with the expected class, the bundle checks,
the last 2 minutes as a strip of predicted and expected classes, and the scores so far. Without
triggers or a protocol there is nothing to score against, so the strip shows the moment each
prediction refers to and its confidence, and the Behaviour section gives switches per minute, hold
times and the uncertain share per class. Load another bundle from its sidebar.

The Session tab shows what the source provides and opens another recording (the protocol,
baseline rule, view preset and bundle carry over); its protocol and baseline rule apply at once.
Protocols are edited there too: change names, roles, durations and groups in the table (a valid
edit applies at once), or create one with New, and Save or Save as… writes it to `protocols/`.
The view preset TS-inspired processes as Turbo-Satori 2.2's default preprocessing does (its
optical density, Beer–Lambert with scale 200, and its moving-average low-pass and high-pass);
set the participant's age and TS's sample rate in the Session tab's Turbo-Satori card.

Signals shows raw intensity, optical density or hemoglobin, one linked plot per measure, with
protocol task bands and trigger labels. Pick pairs with the filter and All/None, and choose a
10–120 s window or the whole run. Eight selected pairs keep their colours; additional pairs draw
as thin grey context lines. Hover shows the coloured pairs' values across all panels. The side
cards show the latest triggers and stream diagnostics. Without positions, hemoglobin falls back
to optical density and explains why.

Quality lists every pair, sorted by baseline SCI, with frozen good/check/bad counts, per-wavelength
CV and cardiac share, and SCI over the last 60 s. Click a row or press Enter to toggle that pair
in the selection shared with Signals. Thresholds are read-only; “Change in Session” opens the
baseline controls. The bar at the bottom shows the session's newest message. Pipeline and
Response remain placeholders for their later milestones.

For live input, choose **Session ? LSL stream ? Discover**, choose a regular data stream and
same-host, picked or no markers, then **Connect**. The launcher can connect directly with
`STREAM = "Aurora"` (`STREAM_TIMEOUT_SECONDS = 2.0`); `STREAM = None` replays `FILE`. Names come
from the sender. Markers must be whole numbers or integer text. Both inlets use clocksync only,
so timestamp gaps stay visible. The old Textual monitor and live plot have been retired.

A stream without positions can use a montage in Session. The included
`montages/finger_tapping_2025.json` contains S01R1's positions. To export another recording's
positions, edit `FILE`, `OUTPUT`, `NAME` and `OVERWRITE` in `src/fnirs_analyses/export_montage.py`:

```powershell
uv run python src/fnirs_analyses/export_montage.py
```

A montage applies immediately, recomputing Hb and checking the model again; source positions
always win. Freeze in the live transport row holds the analysis tabs while acquisition, processing
and recording continue. Session stays live. Reconnect starts a new session.

Live connections record by default; turn **Record this session** off to opt out, or toggle it on
mid-session to include all history so far. Choose the root before recording. Each ignored
`recordings/<date_time>_<stream>/` folder holds `recording.snirf`, `session.json`, the protocol,
preset and montage in use, `messages.csv`, and a folder per model with its `bundle.json` and
`predictions.csv`. SNIRF stores session-axis float64 times so replaying it with the same settings
and bundle gives identical predictions. A recording error stops recording and shows its reason;
input keeps running. The root and current on/off state carry over on reconnect.
