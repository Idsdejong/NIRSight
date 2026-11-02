# Program overview

The application views fNIRS signals, checks quality and runs trained classifiers on file
replays or live LSL input. See [usage](usage.md) to run it, [architecture](architecture.md)
for its components, and the [specification](specification.md) for exact behavior.

## Purpose

`fnirs_analyses` is a Qt desktop app and a set of headless tools for fNIRS data. It is used to:

- look at the signals and their quality, live or replayed from a file;
- run a trained classifier continuously and see how it behaves, second by second;
- consume trained bundles, which use exactly the windows the live app sees. The training and
  comparison tools were removed in M13.3 and will be re-added
  ([development tools](../development/tools.md)).

It is comparable to Turbo-Satori (TS) but does not copy it. We want to test whether other
classifiers beat TS's built-in SVM without depending on TS's features.

## Where information comes from

| Information | Comes from | Without it |
|---|---|---|
| Channel names, wavelengths, sample rate | The source (file or LSL stream info) | Required |
| Optode positions, distances | The source, else a montage file chosen in Session | Raw and OD only; no Hb, no maps |
| Trigger values and times | File stim data or the marker stream | No events: Response off, Classify predicts only |
| Trigger names, roles, durations, groups | The protocol (dataset-specific): edited in the Session tab, stored in `protocols/*.json` | Raw values; Response and scoring off |
| Baseline window | Session setting | First 20 s |
| Participant age, processing sample rate | Session settings (the per-sample methods only); in batch and training, the launcher | No default age: Beer–Lambert's TS implementation is unavailable until it is set; the source's rate. TS file-loading defaults can differ; see [method rules](methods.md#method-rules). |
| Processing | View preset (views), the bundle's preset (model) | Required |
| Classes, window, step, label delay, channel schema | The bundle | Required for Classify |

## Program flow

Numbered rules below refer to the [causality and recomputation contract](specification.md#causality-and-recomputation-rules).

1. **Session tab, pick a source.** File: open a `.nirs` or `.snirf`. LSL: discover streams, pick
   the data stream and a marker stream (default: the one on the same host; or none). The tab lists
   what the source provides: channels, wavelengths, rate, positions, triggers.
2. **Set up.** Montage (skipped when the file has positions), protocol (optional), baseline rule.
   Trigger values without a protocol entry are listed. A protocol is opened from a file, or
   created and edited in the Session tab; a valid edit applies to the session at once, and Save
   writes the file. The file format is unchanged.
3. **Start.** LSL sessions start recording unless recording is off.
4. **Views fill in.** Until the baseline is complete, OD and Hb are NaN and the quality flags are
   pending; the header says so.
5. **Changes while running.** A protocol change relabels and rescores, without reprocessing,
   unless it moves the protocol baseline. A baseline-rule or view-preset change recomputes the
   history (rule 5). A new source starts a new session.
6. **Moving in time (file replays).** A seek forward processes every sample up to the position,
   fast, so the result equals playing through (rule 1). A seek back starts a new session that
   replays the file up to the position, so nothing after it is known (rules 5 and 6); the speed
   and pause state carry over. A live stream can't seek.

Response is currently a placeholder. Its column below records the intended event/protocol
requirements for the [planned Response tab](../development/plans/response.md), not an
implemented map or score.

| Situation | Signals | Quality | Response (planned) | Classify |
|---|---|---|---|---|
| Triggers + protocol | Named triggers | Flags at baseline end | On | Predictions and scores |
| Triggers, no protocol | Raw values | Same | Off: "add a protocol" | Predictions; "Add a protocol in Session to score" |
| No marker stream | No trigger list | Same (first N s baseline) | Off: "needs events" | Predictions only; "No marker stream: scoring off" |
