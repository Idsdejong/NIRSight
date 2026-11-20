# Own recording, fixed: a balanced order, Tuesday 24 November 2026

Why this recording is made and what it changes in the paper:
[own-recording-fix.md](own-recording-fix.md). The setup, markers, instruction and cue screen are
those of [the first protocol](own-recording-protocol.md) and the 18 November recording; only the
trial order is new.

## What stays the same

- **Dataset** `eps-finger-tapping-2026`, its marker map (`nirsight.json`) and its quality rule.
  The new runs go in as **subject 02**, runs 1–5.
- **Device.** NIRSport2 through Aurora in the 16 × 16 configuration, 48 pairs, 5.09 Hz, right hand,
  the same cap and montage as on 18 November.
- **Markers.** 1 initial rest, 2 rest between trials (cross), 3–7 thumb to little, 8 final rest,
  9 cued rest (STILL).
- **Trials.** 27 per run of 10 s each: thumb 6 times, index, middle, ring and little 3 times each,
  STILL 9 times. Rests between trials of 12–20 s, a rest after the last trial too, and 30 s
  initial and final rests.
- **Instruction**, read out before the first run: "Tap the finger named on the screen on the
  table, at your own pace, about two taps a second, for as long as its name is shown. Keep the
  other fingers still. When the screen shows STILL or a cross, keep the hand still and look at the
  screen."

## What is new

- **Design `balanced`** in the dataset's `stimulus.json`: all 27 trials shuffled together, a
  condition may come twice in a row but not three times.
- **Seed 43584**, runs 1–5. The seed fixes every run's order and rest lengths. It was chosen from
  200 000 so that over the five runs the trial before carries almost no information about the
  label: a rest comes before 33.3 % of the cued rests and 33.0 % of the taps. The app's balance
  check shows the session as balanced (all 36 ordered pairs occur).

The JSON of the design, as added to `stimulus.json` (git ignores `data/`, so it is kept here too):

```json
{
  "name": "balanced",
  "start": {"value": 1, "seconds": 30.0, "text": "INITIAL REST"},
  "conditions": [
    {"value": 3, "repetitions": 6},
    {"value": 4, "repetitions": 3},
    {"value": 5, "repetitions": 3},
    {"value": 6, "repetitions": 3},
    {"value": 7, "repetitions": 3},
    {"value": 9, "repetitions": 9}
  ],
  "trial_seconds": 10.0,
  "gap": {"value": 2, "min_seconds": 12.0, "max_seconds": 20.0, "step_seconds": 1.0},
  "order": "shuffled",
  "max_in_a_row": 2,
  "gap_around": false,
  "gap_after_last": true,
  "end": {"value": 8, "seconds": 30.0, "text": "FINAL REST"}
}
```

## The five runs

Each cell is the cue and the rest after it in seconds. Every run starts with the 30 s initial rest
and ends with the 30 s final rest. The app draws exactly these from design `balanced`, seed 43584
and the run number; the table is printed from the dataset's `stimulus.json` with the app's own
`draw_run`, so it can be checked against the screen and against `events.tsv` afterwards.

| Trial | Run 1 | Run 2 | Run 3 | Run 4 | Run 5 |
|---|---|---|---|---|---|
| 1 | STILL 20 | MIDDLE 18 | MIDDLE 17 | STILL 15 | STILL 17 |
| 2 | THUMB 19 | STILL 18 | LITTLE 17 | STILL 15 | STILL 13 |
| 3 | STILL 20 | THUMB 20 | INDEX 17 | THUMB 14 | MIDDLE 12 |
| 4 | RING 17 | STILL 12 | THUMB 16 | STILL 18 | THUMB 19 |
| 5 | LITTLE 19 | STILL 19 | LITTLE 19 | THUMB 15 | MIDDLE 12 |
| 6 | MIDDLE 17 | THUMB 19 | RING 15 | STILL 15 | THUMB 14 |
| 7 | THUMB 15 | LITTLE 19 | STILL 19 | LITTLE 19 | MIDDLE 20 |
| 8 | RING 17 | THUMB 19 | STILL 16 | MIDDLE 16 | RING 14 |
| 9 | LITTLE 16 | THUMB 20 | LITTLE 14 | INDEX 13 | INDEX 17 |
| 10 | STILL 14 | INDEX 20 | STILL 13 | RING 19 | INDEX 20 |
| 11 | LITTLE 16 | INDEX 19 | STILL 14 | LITTLE 12 | STILL 16 |
| 12 | MIDDLE 13 | LITTLE 16 | THUMB 14 | INDEX 20 | INDEX 19 |
| 13 | INDEX 18 | LITTLE 16 | THUMB 16 | MIDDLE 15 | THUMB 19 |
| 14 | STILL 17 | STILL 17 | STILL 17 | THUMB 13 | RING 20 |
| 15 | STILL 19 | STILL 19 | THUMB 14 | LITTLE 17 | LITTLE 16 |
| 16 | THUMB 12 | RING 18 | STILL 14 | THUMB 20 | STILL 15 |
| 17 | THUMB 15 | THUMB 20 | STILL 20 | THUMB 18 | THUMB 20 |
| 18 | INDEX 19 | STILL 20 | RING 12 | STILL 16 | STILL 19 |
| 19 | THUMB 12 | STILL 19 | MIDDLE 12 | STILL 20 | THUMB 14 |
| 20 | THUMB 18 | MIDDLE 17 | INDEX 13 | INDEX 20 | STILL 15 |
| 21 | STILL 19 | MIDDLE 20 | STILL 13 | STILL 12 | STILL 17 |
| 22 | MIDDLE 17 | STILL 14 | MIDDLE 20 | STILL 16 | RING 18 |
| 23 | INDEX 15 | RING 12 | THUMB 12 | THUMB 20 | LITTLE 16 |
| 24 | STILL 17 | THUMB 17 | THUMB 17 | MIDDLE 14 | THUMB 20 |
| 25 | RING 19 | INDEX 14 | STILL 19 | STILL 16 | LITTLE 16 |
| 26 | STILL 16 | STILL 20 | INDEX 17 | RING 20 | STILL 15 |
| 27 | STILL 15 | RING 18 | RING 17 | RING 20 | STILL 17 |
| Length | 13.0 min | 13.5 min | 12.6 min | 13.0 min | 13.0 min |

What the analysis scores: each run's first trial is left out, as before, which leaves 42 cued
rests and 88 taps (30 thumb, 28 index–middle, 30 ring–little). Rest is the cued rest only; the
late rest of the first recording is not used.

| Scored trials | n | Preceded by a rest | Preceded by a thumb |
|---|---|---|---|
| Rest | 42 | 33.3 % | 28.6 % |
| Thumb | 30 | 36.7 % | 20.0 % |
| Index–middle | 28 | 25.0 % | 21.4 % |
| Ring–little | 30 | 36.7 % | 20.0 % |
| All taps | 88 | 33.0 % | 20.5 % |

## The session

About 65 min of runs and 8 min of pauses; allow 1.5 h with setup.

1. **Before the subject arrives.** Display sleep and notifications off. Start Aurora and the app.
   Session tab: dataset `eps-finger-tapping-2026` (the trigger stream `Trigger` opens). Aurora:
   Trigger In set to `Trigger`, Test connection.
2. **Cap and quality.** Cap on, Aurora's preview, then in the app Session → LSL stream `Aurora`,
   connect, and fix optodes until the dataset's quality rule holds. Discard this capture.
3. **Set up the runs.** Experiment tab: design **`balanced`**, seed **43584** (type it; don't press
   Next balanced seed), runs in session **5**, run **1**. The setup screen should say the session
   is balanced. Read the instruction to the subject.
4. **Each run, 1 to 5.** Aurora recording on; the app's capture with the Experiment tab's triggers
   as markers, **subject 02** and the run number; **Start**. Check that the first cue matches the
   table (run 1: STILL, run 2: MIDDLE, run 3: MIDDLE, run 4: STILL, run 5: STILL). At the end the
   tab reports the triggers sent and received.
5. **Pause between runs, about 2 min.** Set the Run box to the next number. A longer break after
   run 3 is fine; pauses don't change the order.
6. **Stop.** App: Stop (it finalises the capture), then stop Aurora's recording.

**If a run fails** (the subject stops, a marker is missing, the stream drops): record it again
with the **same run number**, which gives the same order. Never move on to a run 6 in its place,
because the balance holds only for runs 1–5 of this seed. If a run can't be repeated, record the
others and write down which one is missing.

## Checks after the recording

- `sourcedata/nirsight/` holds one stimulus log per run, each with design `balanced`, seed 43584
  and its run number.
- Each run's `events.tsv` has the 27 cues of its column above, in order, with their rests.
- The trigger counts reported at the end of each run match the capture.
- `participants.tsv` has a row for sub-02.
