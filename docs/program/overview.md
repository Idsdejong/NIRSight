# Program overview

The application views fNIRS signals, checks quality and runs trained classifiers on file
replays or live LSL input. See [usage](usage.md) to run it, [architecture](architecture.md)
for its components, and the [specification](specification.md) for exact behavior.

## Purpose

`fnirs_analyses` is a Qt desktop app and a set of headless tools for fNIRS data. It is used to:

- look at the signals and their quality, live or replayed from a file;
- run a trained classifier continuously and see how it behaves, second by second;
- consume trained models, which use exactly the windows the live app sees. The training tools
  fit them on dataset recordings and test them in a headless session
  ([development tools](../development/tools.md#training-and-evaluation)).

It is comparable to Turbo-Satori (TS) but does not copy it. We want to test whether other
classifiers beat TS's built-in SVM without depending on TS's features.

## Where information comes from

| Information | Comes from | Without it |
|---|---|---|
| Channel names, wavelengths, sample rate | The source (file or LSL stream info) | Required |
| Optode positions, distances | The subject's BIDS `optodes.tsv`/`coordsystem.json` (written from the SNIRF's positions when missing; otherwise set on Session's Positions card from a file or a preset, also mid-capture) | Raw and OD only; no Hb, no maps |
| Marker values and times | The recording's `events.tsv` (written from the SNIRF's stim groups when missing) or the marker stream, text or numbers | No events: Response off, Classify predicts only |
| Marker names and roles | The dataset's marker map (`nirsight.json`), edited in the Session tab's Markers card | Raw values; the baseline-markers rule and task shading off; scoring only for markers already named like a class label |
| Which names a model's classes accept | The model | Required for Classify |
| Baseline window | Session setting, kept in `nirsight.json` | First 20 s |
| Participant age | The subject's row in `participants.tsv`, else the age given at import or Connect (the per-sample methods only) | No default age: Beer–Lambert's TS implementation is unavailable |
| Processing sample rate | Session setting, kept in `nirsight.json` (the per-sample methods only) | The source's rate. TS file-loading defaults can differ; see [method rules](methods.md#method-rules). |
| Processing | View preset (views and model; the model's preset records its training) | Required |
| Classes, window, step, label delay (training only), channel schema | The model | Required for Classify |

## Program flow

Numbered rules below refer to the [causality and recomputation contract](specification.md#causality-and-recomputation-rules).

1. **Session tab, pick a source.** File: choose a dataset under `data/bids` and one of its
   recordings (or import a file from elsewhere into one first); the dataset's settings and model
   come with it. LSL: discover streams, pick the data stream and a marker stream (default: the
   one on the same host; or none). The tab lists what the source provides: channels,
   wavelengths, rate, positions, age, markers.
2. **Set up.** Marker map and baseline rule, saved to the dataset's `nirsight.json`. Marker
   values the map doesn't name are listed and can be added; a valid edit applies to the session
   at once. Every marker lasts until the next one; nothing reads a duration.
3. **Start.** An LSL session is captured into a new recording of the dataset from Connect;
   Stop finalizes and opens it, Discard deletes it.
4. **Views fill in.** Until the baseline is complete, OD and Hb are NaN and the quality flags are
   pending; the header says so.
5. **Changes while running.** A marker-map change relabels and rescores, without reprocessing,
   unless it moves the baseline-markers baseline. A baseline-rule or view-preset change recomputes the
   history (rule 5). A new source starts a new session.
6. **Moving in time (file replays).** A seek forward processes every sample up to the position,
   fast, so the result equals playing through (rule 1). A seek back starts a new session that
   replays the file up to the position, so nothing after it is known (rules 5 and 6); the speed
   and pause state carry over. A live stream can't seek.

Response shows event averages per condition, the GLM's statistic on a montage map and in a
channel table, and its contrasts ([design](../development/plans/response.md)). Session's
Positions card sets the optode positions from a file or by editing distances on the map.

| Situation | Signals | Quality | Response | Classify |
|---|---|---|---|---|
| Markers named like the model's labels | Named markers | Flags at baseline end | On | Predictions and scores |
| Markers, none named like a label | Raw values or names | Same | On | Predictions; "No marker name matches the model's labels (…): scoring off; …" |
| No markers | No marker list | Same (first N s baseline) | Off: "Needs markers: …" | Predictions only; "No markers: scoring off" |
