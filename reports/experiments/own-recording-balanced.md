# Rest vs tap on the balanced-order recording

_Results pending: the recording is made on Tuesday 24 November 2026. This plan is committed before
any of its files exist or are opened._

- **Status:** planned
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 2b, Table II block 3, R16, R17, M10; the A or B text of the abstract,
  P4, P16, P19 and P22
- **Plan committed:** this commit
- **Run:** pending, after the recording
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 02 --prefix bal --out reports/experiments/data/own-recording-balanced`
- **Data:** `reports/experiments/data/own-recording-balanced/`

The last rung of the paper's ladder of designs. In the [predictable-order
recording](own-recording-predictable.md) no condition could follow itself, and the cued rest is
one condition against five fingers, so every cued rest followed a tap and the preceding trial
predicted the label. This recording keeps everything else (the subject, cap, montage, device, cue
screen, 10 s trials, rests of 12–20 s, 18 taps and 9 cued rests per run, five runs) and changes
only the order: repeats are allowed (at most twice in a row), and the seed balances the preceding
trial. Any difference between the two records can therefore be credited to the order, in this
subject. Protocol and run orders: [own-recording-protocol-fixed.md](../own-recording-protocol-fixed.md).

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-02 (the same person as sub-01), runs 1–5, design `balanced`, seed 43584. |
| Order | Over the five runs' scored trials, a rest precedes 33.3 % of the cued rests and 33.0 % of the taps; a thumb precedes 20.0 % of the thumbs and 20.7 % of the other taps. So the preceding trial carries almost no information about the label. |
| Rest | The cued rest only (`still`), the only rest with a live marker. A check stops the run unless each run has 9 cued rests and 18 taps. |
| Labels | Rest vs tap (L1, chance 0.50) decides the outcome and is the scheme the paper reports. L2b, L3b and L3 run as well and stay in this record only. Balanced accuracy throughout. |
| Analysis | Exactly the predictable record's: the same tool, configuration (`047b7c4010`, logistic regression with balanced class weights), split (leave one run out, not in time order), trial rule (each run's first trial left out), scoring (every window, t = −5 to 10 s), quantities, bootstrap, permutations, sign flips and Holm families. See [its plan](own-recording-predictable.md#plan). Expected: **42 cued rests and 88 taps** (30 thumb, 28 index–middle, 30 ring–little). |
| Matched control | The tool computes it as for the predictable order (cued rests against taps after a tap). Here a third of the cued rests follow a rest, so it isn't a matched comparison; it is reported in this record only, descriptively. |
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
