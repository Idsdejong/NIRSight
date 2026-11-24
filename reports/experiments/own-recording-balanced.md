# Rest vs tap on the balanced-order recording

_Results pending: the recording is made on Tuesday 24 November 2026. This plan is committed before
any of its files exist or are opened._

- **Status:** planned
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table II block 3, R16, R17, M10; the A or B text of the abstract,
  P4, P16, P19 and P22
- **Plan committed:** `d00819a` (first `c3dafdf`, with 9 cued rests)
- **Run:** pending, after the recording
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 02 --prefix bal --stills 12 --out reports/experiments/data/own-recording-balanced`
- **Data:** `reports/experiments/data/own-recording-balanced/`

The last rung of the paper's ladder of designs. In the [predictable-order
recording](own-recording-predictable.md) no condition could follow itself, and the cued rest is
one condition against five fingers, so every cued rest followed a tap and the preceding trial
predicted the label. This recording keeps the subject, cap, montage, device, cue screen, 10 s
trials, rests of 12–20 s, 18 taps per run, five runs and the rest class (the cued rest plus the
late rest), and changes the order. Repeats are allowed (at most twice in a row), and each run has
12 cued rests instead of 9. With the late rest in the rest class, only that many cued rests let a
seed balance the preceding trial: with 9, a cued rest would precede 67.8 % of the rest class but
33.0 % of the taps. The order, with the share of cued rests it needs, is therefore the one change
between the two records. The [fixed-order recording](own-recording-fixed-order.md) of the same
subject follows in the same session as sub-03. Protocol and run orders:
[own-recording-protocol-fixed.md](../own-recording-protocol-fixed.md).

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-02 (a second team member, not sub-01; the same person as sub-03), runs 1–5, design `balanced` with 12 cued rests, seed 187996. |
| Order | Over the five runs' scored events, a cued rest precedes 60.2 % of the rest class and 56.3 % of the taps (3.9 pp apart); a thumb precedes 10.3 % of the thumbs and 10.3 % of the other taps. The seed came closest of 200 000 per number of cued rests from 10 to 18. A late rest always follows a cued rest, so the balance holds over the rest class as a whole, not within its two parts; the matched control is the test within them. |
| Rest | The cued rest (`still`) plus the late rest, the last 10 s of each rest that directly follows a cued rest, as in the predictable record. The program schedules every rest, so a live session knows when a late rest starts. A check stops the run unless each run has 12 cued rests, 12 late rests and 18 taps. |
| Labels | Rest vs tap (L1, chance 0.50) decides the outcome and is the scheme the paper reports. L2b, L3b and L3 run as well and stay in this record only. Balanced accuracy throughout. |
| Analysis | Exactly the predictable record's: the same tool, configuration (`047b7c4010`, logistic regression with balanced class weights), split (leave one run out, not in time order), trial rule (each run's first trial left out), scoring (every window, t = −5 to 10 s), quantities, bootstrap, permutations, sign flips and Holm families. See [its plan](own-recording-predictable.md#plan). Expected: **118 rests (58 cued, 60 late) and 87 taps** (29 thumb, 30 index–middle, 28 ring–little); the late rests of runs 1 and 3, whose first trial is a cued rest, count. |
| Matched control | As in the predictable record: the cued rests and the taps whose previous cued trial is a tap, late rests and trials after a cued rest left out. Here cued rests also follow cued rests, and those are left out too. Reported in this record only, descriptively. |
| Bad pairs | Each run's count under the good-signal subgroup's rule, as `\balBadPairsMin` and `\balBadPairsMax`; descriptive, no exclusion. |
| Failed runs | A run that fails during the session is recorded again with the same run number, as the protocol says. A run that can't be recorded again is left out with `--runs`; the record and the paper say which run is missing and give the trial counts. |
| Run | Once, from a clean worktree at a commit that holds this plan. Nothing is written into the data folder before that run: until then the paper's balanced-order numbers are marked stand-ins, made from the predictable record by `make_figures`. |

### The decision rule

Fixed before the recording. It reads rest vs tap's rise, the mean over 1–10 s minus the level
before onset, test (c): the per-trial sign flip, Holm-corrected over L1, L2b, L3b and L3.

| Outcome | Rule | What the paper says |
|---|---|---|
| **A** | L1's rise has Holm p < 0.05 **and** its bootstrap 95 % CI lies above 0 | With the order balanced, rest vs tap rises above its level before onset in this subject. The rise with its CI and Holm p; the peak and its time, against the fixed cycle's 5 s. |
| **B** | Otherwise | Rest vs tap doesn't rise above its level before onset in this subject. The cued rest evokes about half a tap's response (an exploratory GLM on the predictable-order recording, stated in the limitations), which narrows the contrast. |

- The rise alone decides. No other quantity, scheme or curve changes the outcome.
- Both versions report the level before onset with its p, test (b), and don't assert that it is
  "at chance".
- The finger schemes stay in this record. The paper doesn't report them for this recording.
- `make_figures` applies the same rule to `comparisons.csv` (configuration chosen, curve L1,
  quantity rise: `p_holm` < 0.05 and `ci_low` > 0) and writes `\balOutcome`; the paper's build
  takes A or B from it.

## Results

Pending.

## Deviations

Pending.

## Limits

- One subject, the same as the predictable record's; claims are scoped to this subject.
- Leave one run out isn't in time order.
- The cued rest isn't a null condition (it evokes about half a tap's HbR response in the
  predictable-order recording), so rest vs tap is a harder contrast than a true rest would give.
- The preceding trial is balanced to within 3.9 pp over the rest class, not exactly.
