# Own recordings, Tuesday 24 November 2026: balanced order (sub-02) and fixed order (sub-03)

One session with a second subject, another team member (not the person of the 18 November
recording, sub-01), in two parts with the cap left on: five runs in a balanced order as **subject
02**, then up to three runs in the open-access dataset's fixed order as **subject 03**. Both are
the same person; the two subject numbers only keep the designs apart in the dataset. This subject
has not done the task before. Why each part is recorded, how it is analysed and what the
paper takes from it: [the balanced record](experiments/own-recording-balanced.md) and [the
fixed-order record](experiments/own-recording-fixed-order.md). The setup, markers, instruction and
cue screen are those of [the first protocol](own-recording-protocol.md) and the 18 November
recording.

## What stays the same

- **Dataset** `eps-finger-tapping-2026`, its marker map (`nirsight.json`), its quality rule and its
  baseline (the first 20 s of each run). Both designs start with at least 20 s of initial rest.
- **Device.** NIRSport2 through Aurora in the 16 × 16 configuration, 48 pairs, 5.09 Hz, right hand,
  the same montage as on 18 November, in the cap size that fits this subject's head. Positions: `data/montages/finger-tapping-2025_optodes.tsv`,
  the file sub-01's positions came from.
- **Markers.** 1 initial rest, 2 rest (cross), 3–7 thumb to little, 8 final rest, 9 cued rest.
- **The cued rest shows a cross (+), not STILL** (decided 24 November). Marker 9 is still sent and
  still named "still" in the data; only the screen changed, through `"text": "+"` on condition 9 in
  `stimulus.json`. To the subject a cued rest is part of the pause, so it asks for no response.
  On 18 November (sub-01) the screen showed STILL.
- **One capture per run**, named by subject and run (`sub-02_task-motor_run-01`, …), as for sub-01.
- **Instruction**, read out before the first run of each part: "Tap the finger named on the
  screen on the table, at your own pace, about two taps a second, for as long as its name is
  shown. Keep the other fingers still. When the screen shows a cross, keep the hand still and look
  at the screen."

## Part 1: sub-02, balanced order

- **Design `balanced`** in the dataset's `stimulus.json`: 30 trials per run of 10 s each, thumb 6
  times, index, middle, ring and little 3 times each, STILL 12 times, all shuffled together; a
  condition may come twice in a row but not three times. Rests of 12–20 s between trials and after
  the last, 30 s initial and final rests.
- **Seed 187996**, runs 1–5. The seed fixes every run's order and rest lengths.
- **Why 12 cued rests.** The analysis's rest class is the cued rest plus the late rest (the last
  10 s of each rest after a cued rest), and every late rest follows a cued rest. With 9 cued rests
  a cued rest would precede 67.8 % of the rest class but 33.0 % of the taps. More cued rests raise
  the taps' share: 10 to 18 were each searched over 200 000 seeds, and 12 with seed 187996 came
  closest. Over the five runs' scored events a cued rest precedes 60.2 % of the rest class and
  56.3 % of the taps (3.9 pp apart), and a thumb precedes 10.3 % of the thumbs and 10.3 % of the
  other taps. The app's balance check shows the session as balanced (all 36 ordered pairs occur).

The design's JSON as it stands in `stimulus.json` (git ignores `data/`, so it is kept here too):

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
    {"value": 9, "repetitions": 12, "text": "+"}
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

### The five runs

Each cell is the cue and the rest after it in seconds. The app draws exactly these from design
`balanced`, seed 187996 and the run number; the table is printed with the app's own `draw_run`
(`tools.datasets.balanced_order_search --stills 12 --seed 187996`), so it can be checked against
the screen and against `events.tsv` afterwards.

| Trial | Run 1 | Run 2 | Run 3 | Run 4 | Run 5 |
|---|---|---|---|---|---|
| 1 | STILL 16 | RING 17 | STILL 19 | LITTLE 19 | THUMB 17 |
| 2 | LITTLE 19 | RING 15 | STILL 14 | STILL 18 | THUMB 18 |
| 3 | THUMB 13 | THUMB 15 | THUMB 16 | RING 17 | MIDDLE 17 |
| 4 | STILL 19 | STILL 14 | THUMB 12 | INDEX 15 | THUMB 20 |
| 5 | THUMB 16 | STILL 17 | STILL 20 | STILL 15 | STILL 20 |
| 6 | STILL 14 | THUMB 16 | LITTLE 14 | STILL 15 | THUMB 12 |
| 7 | RING 20 | LITTLE 16 | LITTLE 13 | LITTLE 14 | STILL 14 |
| 8 | MIDDLE 17 | STILL 12 | STILL 16 | THUMB 19 | INDEX 12 |
| 9 | STILL 12 | STILL 17 | THUMB 17 | STILL 12 | MIDDLE 16 |
| 10 | INDEX 19 | MIDDLE 20 | STILL 15 | STILL 12 | STILL 20 |
| 11 | LITTLE 14 | STILL 14 | INDEX 14 | RING 16 | STILL 15 |
| 12 | STILL 20 | LITTLE 16 | RING 15 | THUMB 18 | RING 13 |
| 13 | MIDDLE 12 | STILL 20 | STILL 13 | STILL 13 | STILL 18 |
| 14 | STILL 20 | THUMB 14 | MIDDLE 17 | MIDDLE 19 | STILL 20 |
| 15 | THUMB 17 | INDEX 12 | MIDDLE 15 | THUMB 14 | THUMB 16 |
| 16 | STILL 20 | INDEX 19 | INDEX 13 | STILL 16 | STILL 17 |
| 17 | INDEX 18 | RING 20 | STILL 20 | THUMB 15 | RING 15 |
| 18 | STILL 17 | STILL 19 | INDEX 20 | INDEX 16 | THUMB 13 |
| 19 | THUMB 18 | MIDDLE 12 | STILL 20 | STILL 16 | STILL 20 |
| 20 | STILL 18 | STILL 14 | STILL 12 | MIDDLE 12 | INDEX 16 |
| 21 | RING 14 | LITTLE 20 | THUMB 14 | MIDDLE 18 | INDEX 12 |
| 22 | STILL 13 | MIDDLE 13 | RING 12 | RING 17 | STILL 19 |
| 23 | RING 12 | STILL 20 | LITTLE 14 | STILL 20 | LITTLE 13 |
| 24 | STILL 18 | INDEX 18 | MIDDLE 15 | LITTLE 17 | LITTLE 15 |
| 25 | THUMB 17 | STILL 12 | STILL 12 | STILL 13 | STILL 18 |
| 26 | STILL 17 | THUMB 12 | RING 18 | INDEX 16 | MIDDLE 14 |
| 27 | THUMB 14 | STILL 13 | STILL 19 | THUMB 19 | STILL 13 |
| 28 | MIDDLE 17 | STILL 13 | THUMB 17 | STILL 17 | STILL 17 |
| 29 | LITTLE 16 | THUMB 15 | STILL 14 | STILL 15 | LITTLE 12 |
| 30 | INDEX 19 | THUMB 13 | THUMB 16 | THUMB 18 | RING 18 |
| Length | 14.3 min | 13.8 min | 13.8 min | 14.0 min | 14.0 min |

What the analysis scores: each run's first trial is left out (a first-trial STILL's late rest
still counts), which leaves 58 cued rests, 60 late rests and 87 taps (29 thumb, 30 index–middle,
28 ring–little).

| Scored events | n | Preceded by a cued rest | Preceded by a thumb |
|---|---|---|---|
| Rest class | 118 | 60.2 % | 15.3 % |
| – cued rest | 58 | 19.0 % | 31.0 % |
| – late rest | 60 | 100.0 % | 0.0 % |
| Thumb | 29 | 62.1 % | 10.3 % |
| Index–middle | 30 | 50.0 % | 13.3 % |
| Ring–little | 28 | 57.1 % | 7.1 % |
| All taps | 87 | 56.3 % | 10.3 % |

## Part 2: sub-03, fixed order

- **Design `fixed order`** in `stimulus.json`, a copy of the open-access dataset's protocol: 20 s
  initial rest, then thumb, index, middle, ring and little three times, 10 s each, with a 10 s rest
  before, between and after the taps (16 rests), and a 20 s final rest. 350 s, **5.8 min** a run.
  The order is listed, so every run is the same whatever the seed.
- **Runs 1–3**, run 3 only if the subject is still fresh; never fewer than 2.
- What the analysis scores: rest is the 10 s rest (marker 2), as in the open-access dataset. Each
  run's first trial, the rest before the first thumb, is left out, which leaves 15 rests and 15
  taps a run.

The design's JSON as it stands in `stimulus.json`:

```json
{
  "name": "fixed order",
  "start": {"value": 1, "seconds": 20.0, "text": "INITIAL REST"},
  "conditions": [
    {"value": 3, "repetitions": 3},
    {"value": 4, "repetitions": 3},
    {"value": 5, "repetitions": 3},
    {"value": 6, "repetitions": 3},
    {"value": 7, "repetitions": 3}
  ],
  "trial_seconds": 10.0,
  "gap": {"value": 2, "min_seconds": 10.0, "max_seconds": 10.0, "step_seconds": 1.0},
  "order": "listed",
  "max_in_a_row": 2,
  "gap_around": true,
  "gap_after_last": false,
  "end": {"value": 8, "seconds": 20.0, "text": "FINAL REST"}
}
```

Every run: INITIAL REST 20, cross 10, then THUMB, cross, INDEX, cross, MIDDLE, cross, RING, cross,
LITTLE, cross, three times over (10 s each), then FINAL REST 20.

## The session

| # | Block | Length |
|---|---|---|
| 0 | Before the subject arrives: app, Aurora, trigger test | 10 min |
| 1 | Consent, cap, optodes, signal check, practice | 25–30 min |
| 2 | sub-02, runs 1–5, a 2 min pause between runs | 5 × 14 min + 4 × 2 min ≈ 78 min |
| 3 | Break, cap on, optodes untouched | 5 min |
| 4 | sub-03, runs 1–3, a 2 min pause between runs | 3 × 5.8 min + 2 × 2 min ≈ 22 min |

About 1 h 45 min from the first run to the last; allow 2 h 30 min with consent and the cap.

## How to run it

### Before the subject arrives

1. Windows display sleep and notifications off. Start Aurora and the app.
2. Check that `data/bids/eps-finger-tapping-2026/sourcedata/nirsight/` holds no file whose name
   starts with `sub-02` or `sub-03`, that the dataset has no `sub-02` or `sub-03` folder, and that
   `participants.tsv` has no sub-02 or sub-03 row. A test capture left there (a restart without
   Stop leaves it in `sourcedata/nirsight/`) goes to `sourcedata/failed-runs/`, with its log; a
   finalised one goes there with its files from `sub-0S/nirs/`, and its `participants.tsv` row is
   deleted. Otherwise the app offers the wrong run number and the run's name is taken.
3. App, **Session** tab: dataset **`eps-finger-tapping-2026`**. The trigger stream `Trigger` opens.
   Aurora: Trigger In set to `Trigger`, **Test connection**. Then in the app's **Experiment** tab,
   send the test value and check that Aurora shows it.
4. **Experiment** tab: design **`balanced`**, seed **187996** (type it; don't press Next balanced
   seed), runs in session **5**, run **1**. The setup screen must say "Balanced: all 36 pairs of
   conditions occur in runs 1–5 of seed 187996", and the setup screen's order for run 1 must start with
   the cued rest (marker 9), then little. If either differs, stop and check `stimulus.json` against the JSON above.

### Consent, cap and signal check

5. The subject reads and signs the consent form. Write down their age (for step 11) and their
   writing hand; the task uses the right hand either way, and a left-handed subject goes in the
   session notes.
6. Measure the head circumference and pick the cap size that fits. Put the cap on with Cz halfway
   between nasion and inion and halfway between the ears, with the same montage as on 18 November.
   Start Aurora's preview.
7. App, **Session** tab: dataset **`failed-attempt-own`** (the scratch dataset, so this capture
   never enters the real one), LSL stream **`Aurora`**, subject **99**, **Connect**. Fix optodes
   until at most 2 pairs are flagged bad (scalp coupling index below 0.6 or coefficient of
   variation above 15 %). Write down the pairs still flagged.
8. Practice, still connected to the scratch dataset. Read the instruction to the subject. Then, in
   the **Experiment** tab (balanced, seed 187996, run 1), **Start** and let the subject do the
   first three cues (a cued rest, which shows as a cross, then LITTLE and THUMB, with the crosses
   between them; about 2 min with the initial rest), then
   **Esc**. Answer any questions. Then **Stop** in the Session tab. Check that the Experiment tab
   still shows design `balanced`, seed 187996 and run **1**.
9. Session tab: dataset back to **`eps-finger-tapping-2026`**.

### Part 1: sub-02, runs 1 to 5

For each run, starting at run 1:

10. Aurora: start recording.
11. App, **Session** tab: LSL stream **`Aurora`**, with the Experiment tab's triggers as markers;
   subject **02**; run = this run's number; age (first run only; it goes to `participants.tsv`).
   The Recording field must read `sub-02_task-motor_run-0N`. **Connect**: the capture starts.
12. First run only: the Positions field reads "None: set them in Session once open". Once
    connected, in the Session tab's Positions card, **From file…** and choose
    `data/montages/finger-tapping-2025_optodes.tsv`. Later runs read "From sub-02's optodes.tsv".
13. **Experiment** tab: check that the Run box shows this run's number, then **Start**. After the
    countdown, check that the first finger shown matches the table (run 1 LITTLE, run 2 RING, run 3
    THUMB, run 4 LITTLE, run 5 THUMB; a cued rest before it shows as a cross). About 14 min; Esc stops the run if needed.
14. At the end, the tab reports how many triggers were sent and how many the capture got. Both
    must be 62 (initial rest, 30 cues, 30 rests, final rest). Write both down.
15. App: **Stop** (it finalises the capture). Aurora: stop recording.
16. Pause, about 2 min: the subject keeps the cap on and may relax. Set the Experiment tab's Run
    box to the next number. A longer pause after run 3 is fine; pauses don't change the order.

### Break

17. About 5 min, cap on. Don't touch the optodes: both parts must share the cap's coupling. If a
    pair has clearly gone bad, write it down rather than fixing it.

### Part 2: sub-03, runs 1 to 3

18. **Experiment** tab: design **`fixed order`**, runs in session **3**, run **1** (the seed
    doesn't matter). The setup screen says "Not balanced"; that is expected for a fixed order.
    Read the instruction to the subject again.
19. Each run as in steps 10–16, with subject **03**, design `fixed order`, positions from the same
    file on the first run, and the first cue a cross (rest), then THUMB. A run takes about 6 min,
    and the trigger count is 33 (initial rest, 15 taps, 16 rests, final rest).
20. After run 2, ask the subject whether they can do one more run of 6 min. If not, stop here:
    two runs are enough.

### After the last run

21. Check that `sourcedata/nirsight/` holds one stimulus log per run (five for sub-02, two or three
    for sub-03), each with its design, seed and run number, and that `participants.tsv` has rows
    for sub-02 and sub-03.

## If a run fails

The subject stops, a marker is missing or the stream drops:

- Record it again with the **same run number**, which gives the same order. For sub-02, never move
  on to a run 6 in its place: the balance holds only for runs 1–5 of this seed.
- Before recording it again, finish the capture (**Stop**), then move the failed run's files to
  the dataset's `sourcedata/failed-runs/`: its five files in `sub-0S/nirs/`
  (`sub-0S_task-motor_run-0N_*`) and its log in `sourcedata/nirsight/`. The app then offers the
  same run number again, and each run keeps one capture and one log.
- If a run can't be repeated, record the others and write down which one is missing. The records
  then run with `--runs` and say which run is missing.

## Checks after the recording

- Each sub-02 run's `events.tsv` has the 30 cues of its column above, in order, with their rests.
- Each sub-03 run's `events.tsv` has the 15 taps and 16 rests in the fixed order.
- The trigger counts written down at the end of each run match the capture.
- The pairs flagged bad in the signal check are written in the session notes.
