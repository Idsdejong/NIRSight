# Reference-run results and regressions

Every balanced accuracy here is the per-second score, graded at `e − D` with D = 5 s.

**Model regressions suspended (2026-11-02, M13.3).** Training was removed, so nothing produced the
S01R1 bundle these numbers need. Training returned with model format v2, but these deleted tests
have not:
`app/views/test_classify_reference.py` (the Classify view at 215 s), the reference replay in
`session/test_live_session.py` (recorded replay exact at 215 s, balanced accuracy
`0.7839181286549708`), the bundle replay in `test_replay_headless.py`, and the training and batch
reference tests in `tests/tools/`. Commit `0ccb1cf` holds them. The numbers below stay the
targets; the quality, Beer–Lambert and Signals regressions still run.

M10.4 adds a separate TS_INSPIRED regression (2026-10-30): S01R1 → S01R2, LDA rest vs tapping,
age 32 from the workbook, source processing rate, protocol baseline, 10 s / 1 s / 5 s windows.
Whole-run balanced accuracy `0.7870967741935484`, 320 predictions, 305 scored seconds, confusion
`[[120, 35], [30, 120]]` (rest, tapping). Saved-bundle Session predictions match batch exactly
across five chunking patterns, including each intermediate prefix. These are separate from the
REFERENCE values below; the cross-subject preset comparison is recorded in [the M10.4 report](preset-comparison.md).

From the earlier prototype (not in the repo): LDA rest vs tapping, mean and slope of HbO and HbR
per pair, 10 s window, 1 s step, 5 s delay, REFERENCE chain, OD baseline from trigger 1 to the
next trigger. Trained on S01R1, replayed on S01R2:

| At | Prototype | Ours |
|---|---|---|
| 215.0 s | balanced accuracy 0.75 (chance 0.50) over 186 scored seconds | 0.784 (chance 0.50) over 185 scored seconds |
| 215.0 s | confusion (rows expected rest, tapping): [[75, 19], [27, 65]], recall 0.80 / 0.71 | [[74, 21], [19, 71]], recall 0.78 / 0.79 |
| 215.0 s | 16 of 19 blocks right, median switch delay 5.0 s over 13 blocks | 16 of 18, median 6.372 s over 17 blocks |
| 215.0 s | prediction tapping, P 1.00, since 214.0 s; first prediction at 30.0 s | tapping, P 0.918, since 213.468 s; first prediction at 30.468 s (shown as 30.5 s) |
| Whole run | 25 of 31 blocks right | 29 of 31 (balanced accuracy 0.826 over 305 s) |
| S01R2 baseline | quality: S3_D3 "check", no bad channels | the same |
| S01R1 baseline | quality: 47 good, 1 check (S3_D3), 0 bad | the same |

Our numbers were the regression test (`tests/tools/training/test_reference_run.py`, suspended). At 215.0 s the newest end
is 214.468 s; its label time is before the 209.9 s trigger, so that block hasn't started for
scoring and 18 blocks are complete, where the prototype counted 19.

**Re-frozen in M9.1 (label timing).** Before M9.1 the grid started at `b + W`, and our numbers
were 0.699 over 186 s, [[65, 29], [27, 65]], 12 of 19 blocks (median 6.968 s over 18), tapping
P 1.00 since 212.968 s, and 23 of 31 over the whole run (0.774 over 306 s). We measured why they
differed from the prototype's (batch runs, which equal the session exactly; one change at a time
from the old grid):

| Variant | Balanced accuracy at 215.0 s | Blocks at 215.0 s | Whole run |
|---|---|---|---|
| Old grid (`b + W`) | 0.699 | 12 of 19 | 23 of 31 |
| Exact trigger times (SNIRF copies) for labels and scoring | 0.795 | 16 of 18 | 29 of 31 |
| Window ends on whole seconds (30.0 s, …) | 0.715 | 13 of 19 | 24 of 31 |
| OD with values during the baseline | 0.742 | 14 of 19 | 25 of 31 |
| Slope in units per window (×10) | 0.699 (identical) | 12 of 19 | 23 of 31 |
| Slope as last minus first sample | 0.752 | 16 of 19 | 28 of 31 |

The largest effect was trigger timing: the old grid started at a trigger, so a window's label time
`e − D` fell on the nominal trigger times, and `.nirs` onsets snapped to samples (up to 0.128 s)
decided by chance whether a label switched one window early. M9.1 moved the label times half a
step off the triggers (Classification → Windows); the new numbers are close to the exact-times
variant. The prototype's other differences stay: its OD had values during the baseline (rule 2
makes them NaN, so its filters started earlier) and its slope was per window. We changed nothing
to match them.

## Quality regression

- **Our numbers:** S01R1's baseline (78 samples) gives S3_D3 SCI 0.690 (check), and 0.805 over the
  last 60 s; S01R2's gives 0.796. They match the design's prototype numbers to 0.01 (S4_D2's
  baseline SCI is 0.875 where the design shows 0.88), and its cardiac % (the 760 nm value) to 0.1.

## Label spacing

Protocols put their triggers on whole steps after the baseline. In the finger tapping runs,
every trigger lies within 0.192 s of the 1 s grid that starts at the baseline end. With
`first_end = b + W`, label times fell on trigger times, and `.nirs` onsets snapped to samples
decided labels by chance. Half a step off, every label time is at least 0.3 s from every trigger
in all runs, for any step whose multiple matches the trigger spacing.
`label_margins(triggers, ends, D)` measures this for other data; batch results report the
smallest margin. The current formula is in the [specification](../../program/specification.md#classification).

## Beer–Lambert oracle

With MNE's extinction coefficients, the standard Beer–Lambert implementations agree to
1.8 × 10⁻⁴: MNE rounds ln 10 / 10 to 0.2303. Our default uses Prahl's coefficients instead;
the two tables and the adopted conversion are documented in [methods](../../program/methods.md#processing).

## Signals and Quality UI regression

Signals' S01R1 hover at 118.0 s uses the nearest actual sample, 118.016 s, with the protocol
baseline and the causal Reference chain. Its regression values are:

| Pair | HbO µM | HbR µM |
|---|---|---|
| S2_D2 | 0.059 | −0.014 |
| S2_D4 | 0.059 | −0.019 |
| S1_D1 | 0.036 | −0.013 |
| S2_D1 | 0.070 | −0.046 |
| S13_D15 | 0.085 | −0.029 |
| S6_D4 | 0.022 | 0.005 |

These differ slightly from the artboard (for example S2_D2 HbO 0.060 and S6_D4 HbO 0.020).
The artboard came from the prototype; M5.6 found that its OD was already finite during the
baseline, so its filters started earlier. The app retains the specified causal chain and samples
at the nearest acquired time; no adjustment was made to match the drawing. A seek to 141.0 s
includes 551 samples and ends the plotted history at 140.8 s (last sample 140.800 s), whereas
the transport can show the requested 141.0 s. The ten trigger rows and “4 earlier” match the
artboard. Quality at 60 s gives 47/1/0, 78 baseline samples and S3_D3 first at SCI 0.69.
