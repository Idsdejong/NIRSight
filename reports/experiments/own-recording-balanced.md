# Rest vs tap on the balanced-order recording

_Outcome B by the decision rule: rest vs tap's rise doesn't pass Holm. With the order balanced,
rest vs tap is 0.498 before onset (95 % CI 0.450–0.545, chance 0.50, Holm p = 1) and 0.575 over
1–10 s (0.535–0.616, Holm p = 0.002): a rise of +0.077 (+0.012 to +0.143) whose CI lies above 0
but whose Holm p is 0.13 (uncorrected 0.032). It peaks at 0.732 at 9 s. The subject, a second
team member, has 0–1 bad pairs per run._

- **Status:** done (run 24 November 2026)
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table II block 3, R16, R17, M10; the A or B text of the abstract,
  P4, P16, P19 and P22
- **Plan committed:** `d00819a` (first `c3dafdf`, with 9 cued rests)
- **Run:** 24 November 2026 at `a6e0cd2`, from a clean worktree (`"dirty": false`)
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 02 --prefix bal --stills 12 --out reports/experiments/data/own-recording-balanced`
- **Data:** `reports/experiments/data/own-recording-balanced/`

The last rung of the paper's ladder of designs. In the [predictable-order
recording](own-recording-predictable.md) no condition could follow itself, and the cued rest is
one condition against five fingers, so every cued rest followed a tap and the preceding trial
predicted the label. This recording keeps the cap, montage, device, cue screen, 10 s
trials, rests of 12–20 s, 18 taps per run, five runs and the rest class (the cued rest plus the
late rest), and changes the order. The subject is a second team member, not the
predictable-order recording's (decided on 24 November, before the recording). Repeats are allowed (at most twice in a row), and each run has
12 cued rests instead of 9. With the late rest in the rest class, only that many cued rests let a
seed balance the preceding trial: with 9, a cued rest would precede 67.8 % of the rest class but
33.0 % of the taps. The order, with the share of cued rests it needs, is therefore the one change
between the two records. The [fixed-order recording](own-recording-fixed-order.md) of this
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

Each run had 12 cued rests, 12 late rests and 18 taps before the trial rule. After it the pooled
curves hold 118 rests (58 cued, 60 late) and 87 taps (29 thumb, 30 index–middle, 28 ring–little),
as expected; the matched control holds 47 cued rests and 38 taps after a tap. The tables are the
tool's output; the paper's numbers are in `numbers.tex`. CIs come from the bootstrap over trials;
p for (a) and (b) from the within-run permutation, for (c) from the sign flip, each with 10 000
draws.

Value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.498 (0.450 to 0.545) | 0.522 (0.453 to 0.590) | 0.575 (0.535 to 0.616) | +0.077 (+0.012 to +0.143) | 0.457 (0.393 to 0.521) | 0.575 (0.506 to 0.643) | 0.732 (0.675 to 0.787) (9 s) |
| L1 matched | 0.500 | 0.518 (0.452 to 0.586) | 0.535 (0.434 to 0.638) | 0.577 (0.514 to 0.639) | +0.059 (−0.036 to +0.153) | 0.461 (0.358 to 0.567) | 0.522 (0.416 to 0.625) | 0.751 (0.661 to 0.838) (9 s) |
| L2b | 0.500 | 0.431 (0.347 to 0.522) | 0.517 (0.414 to 0.629) | 0.537 (0.476 to 0.597) | +0.106 (−0.001 to +0.204) | 0.509 (0.397 to 0.612) | 0.543 (0.431 to 0.655) | 0.595 (0.491 to 0.698) (10 s) |
| L3b | 0.333 | 0.303 (0.234 to 0.373) | 0.323 (0.229 to 0.425) | 0.325 (0.269 to 0.383) | +0.022 (−0.068 to +0.110) | 0.275 (0.184 to 0.369) | 0.346 (0.252 to 0.448) | 0.415 (0.312 to 0.520) (10 s) |
| L3 | 0.250 | 0.231 (0.190 to 0.275) | 0.210 (0.158 to 0.268) | 0.276 (0.238 to 0.315) | +0.045 (−0.011 to +0.099) | 0.206 (0.159 to 0.260) | 0.299 (0.233 to 0.369) | 0.357 (0.285 to 0.433) (7 s) |
| L3 matched | 0.250 | 0.254 (0.196 to 0.321) | 0.255 (0.167 to 0.353) | 0.329 (0.265 to 0.395) | +0.074 (−0.012 to +0.164) | 0.239 (0.153 to 0.335) | 0.337 (0.228 to 0.457) | 0.450 (0.330 to 0.573) (9 s) |

Tests. Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c); the matched curves
uncorrected:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0005, Holm 0.002 | p = 0.93, Holm 1 | p = 0.032, Holm 0.13 |
| L1 matched | p = 0.023 | p = 0.62 | p = 0.30 |
| L2b | p = 0.27, Holm 0.64 | p = 0.14, Holm 0.57 | p = 0.047, Holm 0.14 |
| L3b | p = 0.76, Holm 0.76 | p = 0.42, Holm 1 | p = 0.63, Holm 0.63 |
| L3 | p = 0.21, Holm 0.64 | p = 0.40, Holm 1 | p = 0.13, Holm 0.26 |
| L3 matched | p = 0.0062 | p = 0.89 | p = 0.16 |

The curve, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.498 | 0.501 | 0.530 | 0.522 | 0.497 | 0.457 | 0.499 | 0.689 | 0.676 |
| L1 matched | 0.571 | 0.538 | 0.511 | 0.535 | 0.543 | 0.461 | 0.490 | 0.693 | 0.690 |
| L2b | 0.388 | 0.440 | 0.491 | 0.517 | 0.517 | 0.509 | 0.552 | 0.543 | 0.595 |
| L3b | 0.275 | 0.301 | 0.370 | 0.323 | 0.311 | 0.275 | 0.300 | 0.346 | 0.415 |
| L3 | 0.221 | 0.241 | 0.239 | 0.210 | 0.211 | 0.206 | 0.231 | 0.357 | 0.341 |
| L3 matched | 0.233 | 0.268 | 0.282 | 0.255 | 0.245 | 0.239 | 0.309 | 0.365 | 0.444 |

L1 by group, the share of trials predicted right (all and matched: balanced accuracy):

| Group | Trials | −3 s | 0 s | 3 s | 6 s | 9 s |
|---|---:|---:|---:|---:|---:|---:|
| Cued rest after a tap | 47 | 0.79 | 0.70 | 0.55 | 0.60 | 0.66 |
| Cued rest after a cued rest | 11 | 0.45 | 0.55 | 0.73 | 0.55 | 0.55 |
| Late rest | 60 | 0.68 | 0.63 | 0.67 | 0.70 | 0.57 |
| Tap after a tap | 38 | 0.29 | 0.37 | 0.37 | 0.45 | 0.84 |
| Tap after a cued rest | 49 | 0.31 | 0.41 | 0.22 | 0.55 | 0.88 |
| All | 205 | 0.50 | 0.52 | 0.46 | 0.57 | 0.73 |
| Matched | 85 | 0.54 | 0.54 | 0.46 | 0.52 | 0.75 |

Permutation threshold for the mean over 1–10 s: L1 0.534, L1 matched 0.551, L2b 0.553, L3b 0.381,
L3 0.284. L3's recall over 1–10 s: rest 0.503, thumb 0.262, index–middle 0.183, ring–little
0.154. Bad pairs per run, by the good-signal subgroup's rule: 0, 1, 0, 1, 0.

**Reading.**

- **Outcome B.** The rise's CI lies above 0, but its Holm p is 0.13, so by the rule rest vs tap
  doesn't rise above its level before onset in this subject.
- **The previous trial no longer gives the class away.** Before onset L1 is 0.498 (Holm p = 1),
  where the fixed order of the same subject is at 0.077 ([fixed-order record](own-recording-fixed-order.md)).
- **Rest vs tap is still above chance after onset** (0.575 over 1–10 s, Holm p = 0.002), but late:
  the curve stays near chance up to 5 s and reaches 0.69 at 7 s and 0.73 at 9 s. Over the first
  seconds the model reads the pauses before each trial as rest, so taps are called rest (0.22–0.41
  right up to 3 s) and rests rest.
- **No finger scheme passes Holm** (L2b's rise uncorrected p = 0.047, Holm 0.14), and L3's
  margin above chance is rest's.

## Deviations

- The subject is a second team member, not the predictable-order recording's subject, as decided
  on 24 November before the recording. The plan's "the same person as sub-01" was corrected in
  `a6e0cd2`, before the run.
- Run 2 was recorded again (13:53) after the device switched off during its first attempt; that
  attempt and two aborted run-1 attempts are in `sourcedata/failed-runs/`. All five runs are
  complete, so no `--runs`.

## Limits

- One subject, not the predictable record's; claims are scoped to this subject.
- Leave one run out isn't in time order.
- The cued rest isn't a null condition (it evokes about half a tap's HbR response in the
  predictable-order recording), so rest vs tap is a harder contrast than a true rest would give.
- The preceding trial is balanced to within 3.9 pp over the rest class, not exactly.
