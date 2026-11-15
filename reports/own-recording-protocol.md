# Own recording: one subject, NIRSport2, 16–17 November 2026

Status 2026-11-15: planned, not recorded. Ethics is settled.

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
| 1 | **Stimulus script.** It doesn't exist yet; its [requirements](#the-stimulus-script) are below. | It runs both run types end to end without the device. |
| 2 | **Dataset.** A new dataset (e.g. `data/bids/own-nirsport2`) with the marker map below, so captures land in the dataset-owned layout. | The app opens it. |
| 3 | **Pilot run, 5 min.** NIRSport2 → Aurora → LSL → the app has never been verified ([lab record](../docs/development/lab-environment.md)). Record a short random run on the cap. | The app captures the signal and the marker stream; every marker is there with the right value; marker times agree with Aurora's own file to within one sample (0.1 s); a replay of the capture runs. |
| 4 | **Lab record.** Fill in what the pilot verified (stream name, network, firewall). | [lab-environment.md](../docs/development/lab-environment.md) is updated. |

## Setup

- **Device.** NIRSport2 at 10.17 Hz, the 20-pair montage over both motor cortices
  (`data/montages/sport2_optodes.tsv`), right hand. Use short-separation detectors if the lab has
  them: they cost nothing if ignored.
- **Signal quality.** Fix optodes in the app until at most 2 of 20 pairs are flagged (SCI < 0.6 or
  CV > 15 %) and no pair over the left motor cortex (C3) is.
- **Markers**, the values finger-tapping-2025 uses plus one:

| Value | Meaning |
|---|---|
| 1 | Initial rest |
| 2 | Rest between trials |
| 3–7 | Thumb, index, middle, ring, little |
| 8 | Final rest |
| 9 | Cued rest trial |

- **Instruction**, read out before every session: "Tap the finger named on the screen on the
  table, at your own pace, about two taps a second, for as long as its name is shown. Keep the
  other fingers still. When the screen shows REST or a cross, keep the hand still and look at the
  screen."

## The random run

| Element | Value | Why |
|---|---|---|
| Trials | 24 of 10 s: each finger 4 times and 4 cued rest trials ("REST" on screen) | A cued rest has an onset, so rest vs tap at t seconds after onset compares like with like, not a tap with a decaying tap. |
| Order | A seeded shuffle per run, redrawn if a condition comes three times in a row | The previous trial no longer predicts the label, so the predecessor shortcut is gone. |
| Rest between trials | 12–20 s, uniform, a cross on screen | Less overlap with the previous response, and no fixed cycle to read the label from. |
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
| 2–4 | Three random runs, 2 min break between | 3 × 11 min | Steps 5 and 6 of the [order of work](paper-structure.md#order-of-work) |
| 5 | Fixed-order run (optional) | 6 min | If time allows |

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

- **Two run types**: the random run and the fixed-order run above.
- **Seeded.** It takes a seed per run and saves the seed, the trial order and the rest lengths
  next to the recording.
- **Balance check.** After drawing a session's runs it prints how often each condition follows
  each other one. Over all runs each of the 36 pairs should occur about 4 times (two sessions) or
  6 times (three); redraw a session in which a pair never occurs.
- **Screen.** One word per trial (THUMB, INDEX, MIDDLE, RING, LITTLE, REST), a cross between
  trials.
- **Markers** over LSL with the values above, sent when the screen changes.

## If time allows

- **Log the taps** (a key per finger, or an accelerometer) as extra LSL markers. They confirm the
  finger and give the true movement onset. Only if it doesn't change the task.
- The analyses that use the optional blocks are in the
  [paper plan](paper-structure.md#if-time-allows).
