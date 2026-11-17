# Program decisions

When an adopted decision changes, update its record here first and update the corresponding
program rule with it. Keep the supporting evidence and superseded reasoning linked from
development documentation.

| Topic | Decision |
|---|---|
| Independence | Nothing in `fnirs_analyses` imports or copies code from `fnirs_streaming`, models included. Channel-name parsing, stream discovery, file reading and the SNIRF writer are written here. The Qt app replaces the retired Textual monitor and live plot (M8). |
| Data-agnostic | The app knows only what the source provides and what the dataset holds (BIDS files, the marker map and settings in `nirsight.json`, models). Dataset knowledge lives there and in `tools/datasets/`, never in the engine or the app. |
| Sources | A file (`.nirs` or `.snirf`, replayed) or an LSL data stream with an optional marker stream. Real live runs may have no marker stream. |
| Markers | Markers are stored raw (string values) and translated when used by the marker map, value → name and role (`baseline`, `rest`, `task`, `ignore`); an unmapped value shows raw and has no role (M13.7, replacing protocol files, durations and groups). One block rule (`core/events.blocks`): a block lasts until the next strictly later marker, the last one to the end (open while live); shading, the baseline and scoring all use it. |
| Baseline | A session setting, not part of a preset: the first N s (default 20 s, works without markers) or `baseline_markers`, from the first baseline-role marker to the first strictly later marker that isn't baseline-role. It sets the OD reference and the quality flags. |
| Montage | From the subject's BIDS optode files, written from the SNIRF's positions when missing (M13.11; montage files and the montage card went). A fact of the recording that travels in `SourceInfo`, not a setting. Needed for distances (Beer–Lambert) and positions (maps). |
| Positions | Set on Session's Positions card for files and streams alike (M12.7–M12.8): from an `optodes.tsv` (checked to cover the source first; presets in `data/montages/`) or edited as channel distances on the map, never dragged. Positions stay the single truth, as in BIDS and MNE: moving one end of a channel along its line changes that optode's other channels too, previewed before saving. Saving replaces the subject's optode files for all of its runs and recomputes the running session (`SetPositions`), also during a capture; the forms no longer ask for a file. |
| Response GLM | TS's model ([methods](methods.md#response)): a two-gamma HRF per condition, constant, linear and high-pass confounds over the expected run length, Burg AR prewhitening with BIC, contrast pages with +/−/off weights and conjunction. Refitted live on a worker thread. Its weights and settings are session settings in `nirsight.json`; what the map shows is GUI-only. Unverified against TS: HbR's sign and the beta scale are open ([replication](../development/turbosatori/replication.md#response-m12)). |
| Datasets | A BIDS dataset under `data/bids/` is the working context (M13.11): its recordings, its program settings in `nirsight.json`, its models in `derivatives/nirsight/models/`. The session stays dataset-free; the app loads a dataset's config to open a recording and saves it when the settings or the model change. |
| Presets | Built-in presets in code (`REFERENCE`, `TS_INSPIRED`, `SWEEP`), read-only. There are no preset files (M13.5): the Pipeline tab edits the view preset, starting from it or a built-in. A preset is one ordered list of stages, optical density and Beer–Lambert included; each stage has a kind and a method (`standard`, `ts_implementation`, `dspfilters`, …) with its own parameters. A `ts_implementation` method computes what Turbo-Satori 2.2.2 computes where TS's algorithm differs from our standard one; until a method is written it is a placeholder. The view preset drives Signals and Response; quality uses raw intensities, so its flags don't depend on the preset. The model classifies the view preset's signal, the one shown; the preset in its model file records what it was trained with, and a different view preset gives a warning. |
| Turbo-Satori | **Naming:** the Turbo-Satori name appears in code and the GUI only where we follow TS's specification and our own method differs (method `ts_implementation`, module `<kind>_ts_implementation.py`), and for TS's preset (`TS_INSPIRED`). Where TS's algorithm is the only one we have, it carries the plain name: the moving average, the EMA and the linear detrend are the `standard` methods of their kinds and are the same as TS's; only these docs say so ([method rules](methods.md#method-rules)). The methods that follow TS reproduce its deliberate behaviour, odd constants and float32 settings included, and are checked against TS exports. Where TS's code shows nothing, a method uses the published default and lists it as assumed. A TS bug is not reproduced unless the user asks for it as a separate method. The participant's age comes from `participants.tsv` and the processing sample rate is a session setting. There is no default age and no fixed distance (M13.6): without an age, Beer–Lambert's TS implementation is unavailable, and distances always come from the positions. |
| Classification | Training happens in Python (scripts and batch). The app loads **one model at a time** and predicts every step. Loading another model replaces it. The engine keeps one `LiveModel` per model, so several can run at once later. With markers it predicts only during trials ([below](#predictions-only-during-trials-2026-11-17)). |
| Model checks | A mismatch the model can't run with blocks it: channels, wavelengths, rate, a view pipeline without the model's tap. A setting that shapes the signal differently from training (the baseline rule, the view preset, the processing sample rate) gives a warning and the model runs: one pipeline per session, and the user picks a preset that fits the model. Channels flagged bad at baseline do not block: they are filled from training statistics and listed. A model never tests on its trained time: it records the recordings and spans it was trained on, and on such a recording it predicts only after the span; when nothing is left, it is blocked. Recordings are matched on the dataset folder name and the BIDS entities, nothing more. |
| Scoring | Whenever the markers, translated by the marker map, include names in the model's classes; otherwise off with a message, and Classify shows predictions only. |
| Label timing | A window's label is read at `e − D`, and those label times sit half a step off the baseline end, `b + (k + ½)·S`. Experiments put markers on whole steps after the baseline, so no label time lands on a marker, where sample snapping would decide the label by chance (M9.1; see [reference-run evidence](../development/experiments/reference-run.md)). It is a rule of the grid, not a model setting. |
| Capture | Connect means capture (M13.13): a live session writes raw data and markers to SNIRF (own writer) in the dataset's `sourcedata/nirsight/`, nothing else; Stop finalizes it into a BIDS recording, Discard deletes it, and there is no Reconnect or late start. A write error stops the run. The finalized recording replays to the live result exactly. |
| Live and offline | One set of causal processing code. File, LSL, training and batch go through the same path. |
| Speed | A test tool, not hard real time. Input is buffered; when processing lags, the app shows by how much. |
| UI | PySide6 and pyqtgraph. Tabs: Session, Signals, Pipeline, Quality, Response, Classify, Experiment. It replaces the Textual monitor. |

## Grading (2026-11-04)

Grading is trial-locked from the onset everywhere: the app, the headless status line and the
experiment tools score with one set of functions. The app's balanced accuracy is the objective
experiments select by, so the app and a paper show the same number, and the own recording's online
runs are graded exactly as the replays are. See [scoring](specification.md#classification).

## Predictions only during trials (2026-11-17)

With a marker source (a marker stream, or a file with markers), a model predicts only on the window
ends where the marker in force has a name in one of its classes: the windows it was trained on.
Between trials (a rest in no class, the initial and final rest, before the first trial) there is
no right answer, so nothing is predicted and nothing is scored. A trial is scored from its own
predictions only, from its onset to its end. Without a marker source the model predicts every
window and scoring is off, as before. The marker map in force when a window completes decides;
predictions are never revised, so a map change applies to later windows only. For a live test
without an experiment, Classify's "Predict: Always" switch predicts every window for the rest of
the session; it starts at "During trials" in every session, so a recorded run is gated unless
someone chose otherwise.

The paper's pre-onset control (a score before the onset measures what the order or the timing
gives away) needs predictions outside trials, so it stays offline: the experiment tools can
predict on every window and score from −5 s (`every_window`, `within_trial=False`). The RQ4 sweep
does both, as when its record was committed; on rest vs tap the two scorings agree over
t = 1–10 s.

## Repository separation (2026-10-30)

Accepted scope: program code belongs in `src/`; development and experiment tools belong in
`tools/`. Training and batch runs belong in `tools/`, including their dedicated orchestration
and training-only support. Supported headless replay remains program functionality. Shared
processing, features, model loading, inference and scoring must have one implementation that
tools reuse; program code must not import tools.

Both documentation and code separation are implemented (2026-10-31). Dataset helpers live in
`tools/datasets/`. The training, batch and preset-comparison tools that lived in `tools/` were
removed in M13.3 (2026-11-02); training returned in `tools/training/` with model format v2, and
the runtime keeps inference. Model files serialize third-party estimators; a model's `algorithm` is
informational (M13.8).
Repository tools are excluded from the program wheel. `openpyxl` belongs to the `tools`
dependency group (included by `dev`); inference dependencies remain with the program so existing
model files remain loadable.

Program docs own current behavior, architecture and adopted choices. Development docs own
workflows, plans, investigations, results and validation evidence. A result links to the decision
it supports, and the decision links to the current rule; neither requires copying the report.
Earlier tables describe existing behavior, including Response (M12). Changes to an adopted rule update its program documentation and link to
the relevant evidence. Superseded choices retain their explanation in development history.

## Deliberate Turbo-Satori compatibility choices

The [method rules](methods.md#method-rules) retain the exact algorithms and assumptions.
On 2026-10-30 the user chose DSPFilters' odd-order high-pass sign as implemented upstream,
with no matching odd-order export: it remains an assumption. TS's buggy band-pass is offered
as `ts_implementation`, alongside the complete `dspfilters` band-pass. Linear detrend instead
uses exact causal least squares with TS's structure; it is unverified against TS exports.
See the [replication evidence](../development/turbosatori/replication.md).
