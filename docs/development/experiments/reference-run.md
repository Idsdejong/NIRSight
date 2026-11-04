# Reference-run results and regressions

**Model regressions suspended (2026-11-02, M13.3).** Training was removed, so nothing produced the
S01R1 bundle they need. Training returned with model format v2, but these deleted tests have not:
`app/views/test_classify_reference.py` (the Classify view at 215 s), the reference replay in
`session/test_live_session.py`, the bundle replay in `test_replay_headless.py`, and the training and
batch reference tests in `tests/tools/`. Commit `0ccb1cf` holds them. Whichever test restores a model
regression sets a new, trial-locked target. The quality, Beer–Lambert and Signals regressions still
run.

The cross-subject preset comparison is recorded in [the M10.4 report](preset-comparison.md).

## Quality regression

- **Our numbers:** S01R1's baseline (78 samples) gives 47 good, 1 check (S3_D3), 0 bad, with S3_D3
  SCI 0.690, and 0.805 over the last 60 s; S01R2's has S3_D3 "check" at 0.796 and no bad channels. They match the design's prototype numbers to 0.01 (S4_D2's
  baseline SCI is 0.875 where the design shows 0.88), and its cardiac % (the 760 nm value) to 0.1.

## Label spacing

Protocols put their triggers on whole steps after the baseline. In the finger tapping runs,
every trigger lies within 0.192 s of the 1 s grid that starts at the baseline end. With
`first_end = b + W`, label times fell on trigger times, and `.nirs` onsets snapped to samples
decided labels by chance. Half a step off, every label time is at least 0.3 s from every trigger
in all runs, for any step whose multiple matches the trigger spacing.
`label_margins(triggers, ends, D)` measures this for other data. The current formula is in the
[specification](../../program/specification.md#classification).

This is why label times moved (M9.1). Before it the grid started at a trigger, so a window's label
time `e − D` fell on the nominal trigger times, and `.nirs` onsets snapped to samples (up to 0.128 s)
decided by chance whether a label switched one window early. Of the differences measured against the
earlier prototype, one change at a time, this one had the largest effect, so M9.1 moved the label
times half a step off the triggers.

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
