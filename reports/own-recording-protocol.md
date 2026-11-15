# Own recording: one subject, NIRSport2, designed for the paper's questions

Status 2026-11-04. Proposed; not recorded. It serves the questions in the
[paper plan](paper-structure.md): RQ1 label granularity, RQ2 time, RQ3 the cost of causality,
RQ4 preprocessing, plus the model comparison and the Timestral / MtReNIRS side experiments.

## What one subject can and cannot add

finger-tapping-2025 (24 subjects) is the dataset for group claims; Sport2 is
[on hold](paper-structure.md#on-hold-sport2). This recording is the paper's only data with a
varied finger order, so the finger-level answer of RQ1 rests on it. A single subject cannot
generalise across people, but a well-designed recording can do four things the existing data
cannot:

1. **Remove the confounds by design.** Both existing datasets use one fixed finger order for
   every subject, and Sport2's rest always follows a tap. With a randomised, carry-over-balanced
   order and a cued rest class, finger results become interpretable without the RQ5 analysis you
   set aside.
2. **Give enough trials to resolve differences.** Sport2 has 3 calibration trials per finger.
   Here it would be about 36 per class. Pipeline and model differences of 1–3 pp, which nothing
   in M9 or M10.4 could resolve, become measurable for this subject.
3. **Provide a truly online test.** Every other number in the paper is pseudo-online (a
   replay). Running a model live in the app while recording, then replaying the same file,
   checks the paper's central claim (replay equals live) on real hardware. It also measures the
   actual end-to-end latency.
4. **Test across days.** You can calibrate on earlier days and test on a later day: the realistic
   BCI case, and a learning curve (accuracy against the number of calibration trials).

## Fixed: what stays identical to Sport2

Keep everything a model could notice the same as Sport2, so models and settings transfer and the
subject can be compared with the Sport2 group:

- Device NIRSport2 at the same rate (10.17 Hz); the same 20-pair montage and optode file
  (`data/montages/sport2_optodes.tsv`); the same cap size if the head allows; right hand.
- Tapping blocks of 10 s, with the same instruction and tapping style as Sport2. **Find out what
  Sport2's instruction was** (rate, paced or not, on a table or not). The dataset doesn't record
  it.
- The Sport2 marker values, so the dataset's marker map works unchanged: 1 initial rest, 2 rest,
  3–7 thumb … little, 8 final rest. Add **9 = rest trial** (see below).

**Worth adding if the lab has them:** short-separation detectors (8 mm). They cost nothing in the
analysis if ignored, and they make the systemic-physiology question answerable later.

## Changed: the randomised run (the main data)

| Element | Sport2 | Here | Why |
|---|---|---|---|
| Classes | 5 fingers, 5 trials each | 5 fingers + **rest trial**, 4 each per run (24 trials) | A rest trial is a cued 10 s "REST" block. Rest then has an onset, so rest vs tap at t seconds after onset is a fair comparison, not a comparison with a decaying tap. |
| Order | One fixed sequence for everyone | Pseudo-random, **first-order carry-over balanced**: each condition follows every condition equally often (a de Bruijn sequence of order 2 over 6 conditions has 36 trials; two per session) | The previous trial no longer predicts the label, so the predecessor shortcut is gone. |
| Rest between trials | 10 s, fixed | **12–20 s, jittered** (uniform, mean 16 s) | Less overlap with the previous response, and no fixed cycle phase to read the label from. |
| Cue | — | The same visual layout for all 6 types (one word on screen) | The cue's visual response is common to every class, so it can't separate them. |
| Initial and final rest | 30 s, about 34 s | 30 s each | Baseline window and clean rest. |

One randomised run is 30 + 24 × 10 + 23 × 16 + 30 ≈ 670 s, about **11 min**.

If they can be logged, record the actual taps (a key per finger, or an accelerometer) as extra LSL
markers. They confirm the right finger was used and give the true movement onset, so cue-to-move
delay doesn't blur the time curves. Only do this if it doesn't change the task compared with
Sport2.

## The session

About 60 min of recording, plus setup. Allow 1.5 h in total.

| # | Block | Length | Serves |
|---|---|---|---|
| 0 | Setup, cap, quality check in the app (SCI, CV). Fix optodes until at most 2 of 20 pairs are flagged, and no C3 pair is bad: good-signal subjects scored 0.14 higher in the [run-to-run check](../docs/development/experiments/run-to-run.md) | 15–20 min | Methods: rejected channels |
| 1 | Resting state, eyes open, fixation | 5 min | Unlabelled data for MtReNIRS adaptation and Timestral forecasts; a noise baseline |
| 2–4 | Randomised runs, 2 min break between | 3 × 11 min | RQ1–RQ4 and the models |
| 5 | **Sport2 replica**: the exact Sport2 protocol and sequence | ≈ 9.5 min | Direct comparison with the 20 Sport2 subjects. On the same day and the same head, it measures what the fixed order inflates. |

**Record three sessions on three different days.** From session 2 on, load a model trained on the
earlier sessions in the app during capture, so every run is also a true online test. Give no
feedback to the subject, so online data is the same kind of data as offline. Afterwards, replay
each captured run and check that the predictions match the live ones exactly.

## What you get after three sessions

| | Per class | Compare: Sport2, per subject |
|---|---|---|
| Thumb, index, middle, ring, little | 36 each (random order) + 15 each (replica) | 5 each, fixed order |
| Rest trials (cued) | 36 | none |
| Rest between trials (jittered) | about 216 | 25, always right after a tap |
| Unlabelled resting state | 15 min | none |
| Online runs | 6 (sessions 2–3) | none |

How each research question uses it:

- **RQ1, granularity.** Thumb against other fingers is 36 trials against 144, with no order
  confound. That makes it the cleanest test of the scheme you care about. Keep the five fingers
  equal, so L3 and L4 stay possible, and report balanced accuracy.
- **RQ2, time.** Cued rest trials and jittered rests give fair trial-locked curves, with tight
  confidence intervals for one subject.
- **RQ3, cost of causality.** The online runs add a fourth regime, "truly online", next to causal
  replay, zero-phase and random k-fold. The BCI convention is to state which of offline,
  pseudo-online and online each number is.
- **RQ4, preprocessing sweep.** The extra trials resolve differences between pipelines that
  Sport2 cannot.
- **Models.** You get learning curves: calibration trials against accuracy, per model. With
  enough trials, the question of whether XGBoost or MiniRocket beat LDA is a fair test, not a
  3-trial one.
- **Timestral and MtReNIRS.** Resting state and long varied rests give unlabelled data and
  clean forecast origins. The extra labelled trials let a head train on more than 3 examples per
  class.
- **RQ5, without extra work.** The replica run against the randomised runs, on the same subject,
  shows the order confound directly.

## Evaluation splits on this data

- **Headline**: chronological across days. Train on sessions 1–2, test on session 3. That is 12
  per class in the test set, so also report:
- **Leave-one-run-out** over the 9 randomised runs, and leave-one-session-out (3 folds), for
  tighter intervals.
- **Within-session**: runs 2–3 for calibration, run 4 for test, to compare with the Sport2 setup.

## Before the first session

1. **Pilot run (10 min).** The lab record says Aurora's LSL stream, the marker stream and the
   network are not yet verified (`docs/development/lab-environment.md`). Check them with one short
   run before a full session. Confirm the app captures both streams and that marker times are
   right: compare them with Aurora's own file.
2. **Stimulus script.** It generates the balanced sequences and jitters (seeded, saved with each
   run), shows the cues, and sends the LSL markers with the values above. It doesn't exist yet.
3. **Ethics.** Check that OsloMet's approval covers this recording, also if the subject is
   yourself. If it is yourself, state it: you know the protocol, though randomised cues limit
   anticipation.
4. **Dataset.** Create a new dataset (e.g. `data/bids/own-nirsport2`) with the Sport2 marker map
   plus value 9, so captures land in the dataset-owned layout from the start.

## Optional, if time allows

- **More sessions** improve the day-to-day analysis more than longer sessions do. Cap comfort and
  fatigue limit session length.
- **Thumb over-sampled** (e.g. 8 thumb trials per run against 4 for each other finger) would
  favour L2 over L3 and L4. Use it only if you decide to drop the finer schemes.
