# Order confound in rest vs tap on the own recording

_Before onset, where no response to the current trial can be, rest vs tap scores 0.61–0.66 on
eps-finger-tapping-2026 (chance 0.50). The score depends on the previous trial: a still always follows a
tap, so the model partly reads the previous trial's response. Compared with the same previous
trial (still against tap after a tap), the score is 0.57–0.62 before onset and 0.54–0.64 after
it. The design does not remove the order confound for this scheme._

- **Status:** exploratory
- **RQ:** RQ1 (its controls), RQ2
- **Paper elements:** F2 (own-recording panel, pre-onset part), R4, R9
- **Run:** 2026-11-19, at `61e12d7`, dirty tree (the tool and this record were uncommitted)
- **Command:** `uv run python -m tools.experiments.order_confound --dataset eps-finger-tapping-2026 --out reports/experiments/data/order-confound-own-recording/eps-finger-tapping-2026`, and the same with `failed-attempt-own`
- **Data:** `reports/experiments/data/order-confound-own-recording/<dataset>/` (`groups.csv`, `settings.json`)

## Why

The random runs forbid the same condition twice in a row (`max_in_a_row=1`). The five fingers are
five conditions, but still is one, so **no still follows a still**: every still follows a tap, while
a tap follows a still about half the time. Pooled as rest vs tap, the previous trial predicts
the class. finger-tapping-2025 has the same problem for fingers (R5); this is its rest-vs-tap
counterpart on the own recording.

## Plan

| | |
|---|---|
| Data | sub-01: eps-finger-tapping-2026 runs 1–5 (5 random runs); failed-attempt-own runs 2–5 |
| Labels | L1, rest = the cued rest `still`, as a session scores it; chance 50 % |
| Signal | Sweep preset, filtered tap, baseline markers (the initial rest) |
| Input | 4 s windows, step 1 s, no delay; mean and slope of HbO and HbR |
| Model | Balanced logistic regression (C = 1), seed 0 |
| Test | Leave one run out: each run held out once, the model fitted on the others |
| Metrics | Share of trials predicted right per group at each t: before onset on every window (`within_trial=False`), from 1 s as a session scores. `all`: balanced accuracy of every trial; `matched`: balanced accuracy of still against tap after a tap |

A run's first trial has no previous trial and is in no group, but `all` includes it.

## Results

eps-finger-tapping-2026 (5 runs):

| group | trials | -5 s | -4 s | -3 s | -2 s | -1 s | 1 s | 2 s | 3 s | 4 s | 5 s | 6 s | 7 s | 8 s | 9 s | 10 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| still | 42 | .67 | .74 | .74 | .71 | .71 | .74 | .71 | .62 | .55 | .60 | .55 | .50 | .57 | .55 | .55 |
| tap after tap | 44 | .48 | .45 | .48 | .48 | .52 | .48 | .43 | .45 | .61 | .64 | .64 | .68 | .70 | .66 | .70 |
| tap after still | 44 | .64 | .64 | .59 | .61 | .68 | .73 | .73 | .70 | .75 | .77 | .84 | .91 | .95 | .98 | .93 |
| all | 135 | .61 | .64 | .64 | .63 | .66 | .67 | .65 | .60 | .61 | .65 | .64 | .65 | .71 | .70 | .70 |
| matched | 86 | .57 | .60 | .61 | .60 | .62 | .61 | .57 | .54 | .58 | .62 | .59 | .59 | .64 | .60 | .63 |

failed-attempt-own (4 runs, 4 still trials each):

| group | trials | -5 s | -4 s | -3 s | -2 s | -1 s | 1 s | 2 s | 3 s | 4 s | 5 s | 6 s | 7 s | 8 s | 9 s | 10 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| still | 16 | .62 | .56 | .56 | .44 | .44 | .44 | .31 | .19 | .25 | .25 | .31 | .31 | .44 | .31 | .19 |
| tap after tap | 60 | .53 | .45 | .53 | .52 | .52 | .60 | .65 | .70 | .73 | .73 | .75 | .85 | .88 | .90 | .90 |
| tap after still | 16 | .81 | .81 | .88 | .75 | .81 | .75 | .81 | .94 | .94 | .94 | .88 | .88 | .81 | .75 | .69 |
| all | 96 | .61 | .54 | .58 | .50 | .51 | .53 | .50 | .47 | .51 | .51 | .54 | .57 | .65 | .59 | .53 |
| matched | 76 | .58 | .51 | .55 | .48 | .48 | .52 | .48 | .44 | .49 | .49 | .53 | .58 | .66 | .61 | .54 |

- **Before onset the groups split by their previous trial.** In both subjects a tap after a still
  is predicted right before its own onset (0.59–0.68 and 0.75–0.88), and a tap after a tap is at
  chance (0.45–0.53).
- **After onset only the taps rise.** The still trials stay flat or fall, since a still evokes
  about half a tap's HbR response (a GLM on eps-finger-tapping-2026, outside this record).
- **The matched comparison** (same previous trial) is the fairer size of the effect: 0.54–0.64
  after onset on eps-finger-tapping-2026, near chance on failed-attempt-own.

## A tap after a long rest

A tap after a still comes at least 30 s after the last tap ended (rest, still, rest: 44–59 s
from onset to onset on eps-finger-tapping-2026). A tap after a tap comes 12–20 s after it (22–30 s from
onset to onset). It reaches 0.91–0.98 at 7–9 s, while a tap after a tap stops at 0.66–0.70. Two
checks on eps-finger-tapping-2026 (scratch scripts, 2026-11-19, not yet a tool) say how much of that is a
stronger response:

- **Change from the 2 s before onset:** the HbR drop at 5–12 s is about half as large after a
  still as after a tap (p = 0.004). This measure is misleading, though: after a tap, the 2 s
  before onset still hold the previous tap's return to baseline (HbR above its mean), so the
  baseline itself differs.
- **A GLM with a regressor per group** (still, tap after still, tap after tap; a 10 s boxcar
  convolved with a canonical HRF, so the overlap of responses is modelled): the HbR response of a
  tap after a still is about **1.2×** that of a tap after a tap over the 10 most responsive
  channels. It is larger in 4 of 5 runs, and in 33 of 48 channels (Wilcoxon over channels
  p = 0.007, but channels aren't independent). HbO is too noisy to say, and points the other way.

So the response after a long rest is somewhat larger, and the rest of the gap is the overlap.
After a tap, the next tap starts while the previous response is still fading out, so its windows
differ less from a rest's. If this goes into the paper, the GLM becomes a tool first.

## Where this could be interesting in the paper

- **F2, own-recording panel:** draw the pre-onset part for the own recording too, not only for
  finger-tapping-2025, and read the curve against that level. The `matched` row is the control
  that removes the order.
- **RQ1 controls:** the paper plan's claim that the own recording's design removes the confounds
  holds for the finger schemes, not for rest vs tap. One sentence and this table (or its three
  group rows, as a small table) show why the pre-onset level isn't 50 %.
- **Discussion, evaluation pitfalls:** the same shortcut as finger-tapping-2025's fixed order (R5),
  here caused by a design rule meant to balance the order (`max_in_a_row=1`). It fits the paper's
  point about what offline evaluation adds (RQ3), and Mumford 2014 (L17) on structured trial
  order.
- **Design advice:** balance what comes before a still (allow still after still, or count the taps
  as one condition when balancing pairs).
- **Discussion, real-time use:** a BCI user gives commands back to back, so a tap after a tap is
  the realistic case. Its curve (0.66–0.70 at the end) is the honest figure for consecutive
  commands. A design with long rests before each tap reports the more flattering figure. The
  choice of rest length trades trials per minute against how separable each trial is.
- **Physiology, one sentence:** responses 12–20 s apart overlap, because the haemodynamic
  response and its undershoot last longer than that. The response after a long rest is about
  1.2× larger in HbR (GLM above).
- **The paper's rest class is still plus late rest**, not still alone as in this record. Rerun the
  table with the paper's classes before it goes in. A late rest always follows a still, so a tap
  after a late rest is the "tap after still" group.

## Deviations

None from the plan above; the plan was written after the effect was seen, so the record is
exploratory.

## Limits

- One subject per dataset, 42–44 trials per group (16 stills on failed-attempt-own), so one point
  carries about ±0.15 (95 %). Neighbouring seconds share windows and aren't independent.
- One configuration only (the sweep's choice with rest = still).
- The paper uses eps-finger-tapping-2026 only; failed-attempt-own's table stays here for reference.
- Why a model scores which group (the shape of the previous trial's response before onset) isn't
  resolved here, only that it does.
