# Own recording: one subject, NIRSport2, 18 November 2026

Status 2026-11-19: **recorded, and final**. The paper's own recording is `eps-finger-tapping-2026`,
sub-01, five random runs on 18 November 2026 in Aurora's 16 × 16 configuration (5.09 Hz, 48
pairs); no more sessions are recorded. The plan below is kept as it was written before the
recording. Where the recording differs from it: five runs in one day instead of three sessions,
18 taps and 9 stills per run instead of 24 trials with 4 stills, no fixed-order run, and no live
predictions saved (the app doesn't save them), so the instrument check plays a captured run
through LSL instead ([paper plan](paper-structure.md#order-of-work), step 6). The earlier attempt
is `failed-attempt-own` and isn't used in the paper.

What it adds to the [paper plan](paper-structure.md#research-questions):

- **The finger answer of RQ1 and RQ2.** It is the only data with a varied finger order, cued rest
  trials and rests of unpredictable length.
- **A check of the sweep's choice (RQ4)** on timing a model can't predict.
- **Live runs**, which test that replay equals live on real hardware.

One subject can't generalise across people, and the paper says so.

## Before the first session

Everything here is done by the morning of 16 November. The session doesn't start until the pilot
passes.

| # | What | Done when |
|---|---|---|
| 1 | **Stimulus script.** Done 2026-11-16: the app's Experiment tab ([below](#the-stimulus-script)). Without the device, the pilot and the fixed-order run went end to end into a capture: every trigger in `events.tsv` with its value, onsets equal to the triggers' LSL times, each sent at most 6 ms after its planned onset. | It runs both run types end to end without the device. |
| 2 | **Dataset.** `data/bids/failed-attempt-own`, with the marker map below and the run designs, so captures land in the dataset-owned layout: `uv run python -m tools.datasets.failed_attempt_own`. Done 2026-11-16: the app lists it. | The app opens it. |
| 3 | **Pilot run, 5 min.** NIRSport2 → Aurora → LSL → the app has never been verified ([lab record](../docs/development/lab-environment.md)). Record a short random run on the cap. | The app captures the signal and the marker stream; every marker is there with the right value; marker times agree with Aurora's own file to within one sample (0.1 s); a replay of the capture runs. |
| 4 | **Lab record.** Fill in what the pilot verified (stream name, network, firewall). | [lab-environment.md](../docs/development/lab-environment.md) is updated. |

## Setup

- **Device.** NIRSport2 at 10.17 Hz, the 20-pair montage over both motor cortices
  (`data/montages/sport2_optodes.tsv`), right hand. Use short-separation detectors if the lab has
  them: they cost nothing if ignored.
  **Deviation, 17 November:** session 2's run 2 was recorded with Aurora's 16 × 16 configuration,
  48 pairs (`sub-01_optodes.tsv`), at 5.09 Hz. A model trained on it needs the same
  configuration in later sessions. The recordings use this configuration: the same channels and
  16 × 16 motor montage as finger-tapping-2025, at half the 10.17 Hz rate.
- **Signal quality.** Fix optodes in the app until at most 2 of 20 pairs are flagged (SCI < 0.6 or
  CV > 15 %) and no pair over the left motor cortex (C3) is.
- **Markers**, the values finger-tapping-2025 uses plus one:

| Value | Meaning |
|---|---|
| 1 | Initial rest |
| 2 | Rest between trials, a cross on screen (name `rest`, role ignore) |
| 3–7 | Thumb, index, middle, ring, little |
| 8 | Final rest |
| 9 | Cued rest trial, STILL on screen (name `still`, role rest: the rest class) |

- **Instruction**, read out before every session: "Tap the finger named on the screen on the
  table, at your own pace, about two taps a second, for as long as its name is shown. Keep the
  other fingers still. When the screen shows STILL or a cross, keep the hand still and look at the
  screen."

## The random run

| Element | Value | Why |
|---|---|---|
| Trials | 24 of 10 s: each finger 4 times and 4 cued rest trials ("STILL" on screen) | A cued rest has an onset, so rest vs tap at t seconds after onset compares like with like, not a tap with a decaying tap. |
| Order | Shuffled rounds, seeded per run: each of the six conditions once per round, every round in its own random order, never the same cue twice in a row | The previous trial no longer predicts the label, so the predecessor shortcut is gone. A round's last cue follows from the five before it, the price for spreading the conditions evenly over the run. |
| Rest between trials | 12–20 s in whole seconds, uniform, a cross on screen | Less overlap with the previous response, and no fixed cycle to read the label from. |
| Cue | One word, in the same place, size and colour for all six conditions | The cue's visual response is the same for every class. |
| Initial and final rest | 30 s each | The baseline window, and clean rest. |

One run is 30 + 24 × 10 + 23 × 16 + 30 ≈ 670 s, about **11 min**.

## The fixed-order run (optional)

A copy of finger-tapping-2025's protocol: 20 s initial rest, then thumb, index, middle, ring,
little three times, 10 s each, with 10 s rests before, between and after (16 rests), and 20 s
final rest. About **6 min**. It gives the same subject under a fixed and a random order on the same
day. No step of the plan needs it, so skip it when the subject is tired.

## The session

About 50 min of recording; allow 1.25 h with setup.

| # | Block | Length | Used by |
|---|---|---|---|
| 0 | Cap, optodes, quality check in the app | 15–20 min | Methods: the pairs flagged |
| 1 | Resting state, eyes open, cross on screen (optional) | 5 min | The side experiments only |
| 2–4 | Three random runs in one recording, a 2 min pause between | 3 × 11 min + 2 × 2 min | Steps 5 and 6 of the [order of work](paper-structure.md#order-of-work) |
| 5 | Fixed-order run (optional) | 6 min | If time allows |

**One recording per session.** Aurora and the app record the three random runs without stopping;
the pause between runs has no trigger of its own. It runs from the end of a run's final rest
(trigger 8 plus 30 s) to the next run's trigger 1, and each run's stimulus log holds every
trigger's LSL time, so the recording can be cut into its three runs afterwards.

**Operator flow** (Aurora and the app on one computer):

1. **Before the subject arrives.** Windows display sleep and notifications off. Start Aurora and
   the app. In the app, choose the dataset `failed-attempt-own` on the Session tab: the trigger stream
   `Trigger` opens. In Aurora, set Trigger In to `Trigger` and press Test connection.
2. **Cap and quality (block 0).** Put the cap on and start Aurora's preview. In the app,
   Session → LSL stream `Aurora`, connect, and fix optodes until the quality rule above holds.
   Discard this capture: it is only the signal check.
3. **Set up the session.** Experiment tab: design `random`, a balanced seed (**Next balanced
   seed**), runs in session 3, run 1. Write the seed down. Read the instruction to the subject.
4. **Start recording.** Aurora: start recording. App: Session → `Aurora` with the Experiment
   tab's triggers as markers, the subject and run, **Connect** (the capture starts).
5. **Run 1.** Experiment → **Start**. About 11 min; watch progress, and Esc stops the run if
   needed. At the end the tab says how many triggers were sent and how many the capture got.
6. **Pause, about 2 min.** Leave Aurora and the capture running. The subject keeps the cap on and
   may relax; set the Run box to 2.
7. **Run 2**, **Start**; pause, set Run to 3; **run 3**, **Start**.
8. **Fixed-order run (optional).** Design `fixed order`, **Start**.
9. **Stop.** App: **Stop** (it finalises the capture), then stop Aurora's recording. Check that
   `sourcedata/nirsight/` holds one stimulus log per run, all naming the same capture.

**Schedule.**

| Day | What |
|---|---|
| 16 November | The pilot, then session 1 |
| 17 November | Session 2. After a break of at least an hour with the cap off, session 3. |

Two sessions are enough for the paper: with two, session 1 trains and session 2 tests. Take the
cap off between sessions, so each has its own placement.

**Live runs.** From session 2 on, load a rest-vs-tap model in the app during capture, trained on
the sessions before it. Use the sweep's chosen configuration if it is committed by then, otherwise
the default, and write down which. The subject gets no feedback, so a live run is the same kind of
data as any other. Afterwards, replay each captured run and check that its predictions equal the
live ones exactly (step 6).

## What you get

Per session, without the optional blocks:

| | Trials |
|---|---|
| Each finger | 12 |
| Cued rest | 12 |
| Rests between trials | 69 |
| Live runs | 3, from session 2 |

In the test session that gives 60 taps against 12 rests for L1, 12 against 48 for L2b and 24
against 24 for L4. The split, the label schemes and the statistics for one subject are in the
[paper plan](paper-structure.md#decisions).

## The stimulus script

It is the app's Experiment tab ([usage and the recording checklist](../docs/program/usage.md#experiment)),
with the run designs in the dataset's `stimulus.json`.

- **Two run types**: the random run and the fixed-order run above (designs `random` and
  `fixed order`), plus `pilot` (the random run with each condition twice, about 6 min) and
  `resting state` (300 s).
- **Seeded.** It takes a seed and a run number, and writes the seed, the trial order and the rest
  lengths to a log next to the capture (`sourcedata/nirsight/…_stimulus_<UTC>.json`).
- **Balance check.** The setup screen says whether the session's runs (seed, runs 1 to N) have
  every one of the 30 ordered pairs of different conditions (a cue never follows itself), and
  **Next balanced seed** finds the next seed that does (114 of 1000 seeds for three runs, about 1
  in 9; seed 10 is the first from 1). `uv run python -m tools.datasets.failed_attempt_own` prints the
  pair counts for a seed.
- **Screen.** One word per trial (THUMB, INDEX, MIDDLE, RING, LITTLE, STILL, the marker names in
  capitals), a cross between trials, white on black, in the tab or full screen on a second
  monitor.
- **Markers** over LSL (stream `Trigger`, values above), sent when the screen changes; Aurora's
  Trigger In and the app's capture both read them. The app opens the stream once the dataset is
  chosen and its capture reads it by default; Start stays off while a capture runs that doesn't.
- **Rehearsal.** `fnirs_streaming.replay_stream` stands in for Aurora (its data stream, Trigger In
  and trigger echo), so a rehearsal takes the steps of a recording.

## If time allows

- **Log the taps** (a key per finger, or an accelerometer) as extra LSL markers. They confirm the
  finger and give the true movement onset. Only if it doesn't change the task.
- The analyses that use the optional blocks are in the
  [paper plan](paper-structure.md#if-time-allows).
