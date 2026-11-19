# Rest vs tap's early rise on finger-tapping-2025

_The rise from 0.49 at t = 0 to 0.61 at t = 1 s is the previous block's response at its phase in
the fixed 20 s cycle (B), not a scoring switch (A) or a fast change at onset (C). The sweep scores
every window throughout, and a session's scoring gives the same values from t = 0.75 s. Both
classes' recall rises by the same amount (rest +0.11, tap +0.12 from 0 to 1 s). The model's P(tap)
keeps its pre-onset course through onset, and the filtered HbO and HbR don't leave their
pre-onset trend within 3 s of onset. Before onset the curve is a ramp, not a level (0.29 at −3 s
to 0.49 at 0 s), so RQ2's onset can't be read on this dataset. Its time to peak can: 5 s for the
22 under both configurations (0.760 and 0.775, chance 0.50)._

- **Status:** exploratory
- **RQ:** RQ2
- **Paper elements:** R12, P14
- **Run:** 2026-11-19, at `438409f`, dirty tree (unrelated uncommitted report edits; this tool and
  record were uncommitted)
- **Command:** `uv run python -m tools.experiments.early_rise --out reports/experiments/data/early-rise-rest-vs-tap --n-jobs 8`
- **Data:** `reports/experiments/data/early-rise-rest-vs-tap/` (`modes.csv`, `recall.csv`,
  `decision.csv`, `average.csv`, `departures.csv`, `rq2.csv`, `pairs.csv`, `settings.json`)

Step 0 of the [order of work](../paper-structure.md#order-of-work).

## Plan

| | |
|---|---|
| Data | finger-tapping-2025, the [RQ4 sweep](rq4-sweep-finger-tapping.md)'s test split: train run 1, score run 2, with the sweep's splits (a trial counts from 9.5 s after the scored run's baseline ends) |
| Subjects | The 22 with two runs. The six good-signal subjects of the sweep's record (S01, S05, S06, S09, S11, S20) are summarised apart, as description only |
| Labels | L1, rest vs tap, chance 0.50 |
| Configurations | The sweep's choice, logistic regression `047b7c4010` (Sweep preset: Butterworth 0.02–0.2 Hz order 2, W = 4 s, D = 0, mean and slope of HbO and HbR), and the program's default, LDA `d97983d73e` (Reference preset, W = 10 s). Both are taken from the sweep's own grid and fitted by its `predict_causal` with seed 0. The every-window curves at whole seconds equal the sweep's `curves.csv` (704 values, checked by the tool) |
| 1. Scoring modes | Balanced accuracy from −3 to 3 s in 0.25 s steps: every window scored (`within_trial=False`, the sweep's curve) and a session's scoring (the latest prediction issued during the trial), for t > 0 |
| 2. Recall | Per class at t = −2 … 3 s, every window scored |
| 3. P(tap) | The fitted model's P(tap) on windows cut every sample (0.256 s; the features and the model are unchanged), trial-locked from −5 to 5 s, mean per class and their difference |
| 4. Grand average | The chosen configuration's filtered HbO and HbR on run 2, per class, −5 to 10 s, over each subject's 5 most responsive good pairs per measure. The pairs are chosen on run 1 alone: the tapping trials' mean over 4–10 s minus their mean over −2–0 s, largest rise for HbO and largest fall for HbR (`pairs.csv`) |
| Pre-onset trend | For 3 and 4: per subject, a quadratic fitted over −3 to 0 s and extended. The departure is the first t > 0 from which the 95 % CI of the mean residual excludes 0 on one side for 1 s, all of it by 3 s (the fit's own length) |
| 5. Marker timing | What the dataset notes document |
| RQ2 | The rule "the first t whose paired CI of the rise from a reference time lies above 0", from t = 0 and from t = −3 s, and the time to peak of the mean curve over t = 0–10 s, on the 1 s grid |
| Statistics | Subjects as n; t-based 95 % CIs over the 22 |

## Results

**1. Scoring modes (A).** The two modes give the same values from t = 0.75 s. They differ only at
t = 0.5 s, where the session's value is 0.01 higher: window ends lie at onset + k + ½ s, and about
half the onsets are 0.01 s later than the grid, so the first window ending after onset comes
0.01 s after t = 0.5 s; the every-window value at 0.5 s still uses the window ending 0.5 s before
onset for those trials, while the session doesn't count them yet. Before t = 0.5 s a session has
no prediction from the trial at all. The sweep scores every window throughout (`sweep.py`, with
`within_trial=False` over its whole curve), so its curve has no switch at onset. **Reach:** none
on the sweep's objective (t = 1–10 s) or on F2. The [order confound](order-confound-own-recording.md)
tool switches mode at onset, but scores from 1 s, where the modes agree.

The 22, mean (95 % CI):

| t (s) | chosen, every window | chosen, session | default, every window | default, session |
|---:|---|---|---|---|
| −3 | 0.290 (0.200–0.380) | – | 0.319 (0.234–0.403) | – |
| −2.5 | 0.334 (0.235–0.433) | – | 0.363 (0.268–0.457) | – |
| −2 | 0.337 (0.237–0.437) | – | 0.366 (0.272–0.460) | – |
| −1.5 | 0.415 (0.317–0.512) | – | 0.448 (0.353–0.544) | – |
| −1 | 0.418 (0.318–0.517) | – | 0.455 (0.356–0.554) | – |
| −0.5 | 0.486 (0.391–0.581) | – | 0.511 (0.418–0.604) | – |
| 0 | 0.492 (0.400–0.585) | – | 0.514 (0.423–0.606) | – |
| 0.25 | 0.492 (0.400–0.585) | – | 0.514 (0.423–0.606) | – |
| 0.5 | 0.594 (0.522–0.667) | 0.605 (0.536–0.674) | 0.602 (0.525–0.680) | 0.613 (0.536–0.689) |
| 0.75 | 0.606 (0.536–0.677) | 0.606 (0.536–0.677) | 0.609 (0.533–0.686) | 0.609 (0.533–0.686) |
| 1 | 0.606 (0.536–0.677) | 0.606 (0.536–0.677) | 0.609 (0.533–0.686) | 0.609 (0.533–0.686) |
| 1.5 | 0.664 (0.598–0.731) | 0.664 (0.598–0.731) | 0.704 (0.638–0.769) | 0.704 (0.638–0.769) |
| 2 | 0.673 (0.608–0.739) | 0.673 (0.608–0.739) | 0.714 (0.651–0.777) | 0.714 (0.651–0.777) |
| 2.5 | 0.733 (0.675–0.791) | 0.733 (0.675–0.791) | 0.743 (0.694–0.792) | 0.743 (0.694–0.792) |
| 3 | 0.736 (0.680–0.791) | 0.736 (0.680–0.791) | 0.749 (0.702–0.796) | 0.749 (0.702–0.796) |

Every 0.25 s point is in `modes.csv`; the curve steps once a second, at onset + k + ½ s. Its steps
from −3 to 3 s are +0.05, +0.08, +0.07, **+0.11**, +0.07, +0.06 (chosen) and +0.05, +0.09, +0.06,
+0.10, +0.10, +0.04 (default). The step into t = 1 s is the chosen configuration's largest, but
not by much, and the default's next step is as large.

**2. Recall per class.** Both classes carry the rise, by the same amount: from t = 0 to 1 s rest
gains 0.11 and tap 0.12, and from −1 to 0 s rest gains 0.10 and tap 0.05. Chosen configuration,
every window scored:

| t (s) | rest, 22 | tap, 22 | rest, six | tap, six |
|---:|---|---|---|---|
| −2 | 0.301 (0.190–0.412) | 0.373 (0.279–0.467) | 0.167 | 0.211 |
| −1 | 0.423 (0.305–0.541) | 0.412 (0.321–0.503) | 0.382 | 0.300 |
| 0 | 0.521 (0.424–0.618) | 0.464 (0.366–0.562) | 0.517 | 0.367 |
| 1 | 0.631 (0.551–0.711) | 0.582 (0.502–0.662) | 0.630 | 0.567 |
| 2 | 0.680 (0.607–0.753) | 0.667 (0.595–0.738) | 0.720 | 0.711 |
| 3 | 0.738 (0.680–0.797) | 0.733 (0.668–0.798) | 0.810 | 0.844 |

**3. P(tap) (B against C): no kink at onset.** The class difference in mean P(tap) (tap trials
minus rest trials) rises steadily through onset, from −0.36 at −3 s to +0.11 at 0.1 s and +0.26
at 1.1 s. It crosses 0 before onset: between −0.65 and −0.39 s for the chosen configuration and
between −0.90 and −0.65 s for the default (the 22). Its rise per sample is 0.033–0.046 from −1.9
to −0.6 s and 0.029–0.040 from 0.4 to 1.9 s. Its steepest step, 0.057, ends at −0.14 s, on
windows with no sample after onset. For the default the steps are 0.035–0.050 from −1.9 to 1.7 s,
with no step out of line at onset. Against
the quadratic pre-onset trend, no class and no difference departs within 3 s, in either
configuration, for the 22 or the six. Chosen, the 22, residual at 1 s: rest +0.068 (−0.012 to
+0.148), tap +0.016 (−0.026 to +0.059), difference −0.052 (−0.155 to +0.051). The one CI that
excludes 0 is the default's tap trials at 1 s (+0.031, +0.001 to +0.062), and only there.

**4. Grand average (C): no change at onset beyond the trend.** For the 22 neither HbO nor HbR
departs from its quadratic pre-onset trend within 3 s of onset, in either class or in their
difference. Residuals at 1.5 s, in µM:

| | HbO | HbR |
|---|---|---|
| tap trials | −0.0001 (−0.006 to +0.006) | −0.002 (−0.005 to +0.001) |
| rest trials | +0.013 (−0.001 to +0.027) | −0.001 (−0.004 to +0.003) |
| tap − rest | −0.013 (−0.030 to +0.004) | −0.001 (−0.005 to +0.002) |

For scale, the tap trials' HbO rises 0.080 µM from its minimum to its peak at 6.3 s, and their HbR
falls 0.027 µM to its trough at 6.5 s. The tap trials' HbR residual reaches −0.004 µM at 2 s
(−0.008 to +0.0004), where the response would begin. Among the six, only the rest trials' HbR
departs, from 0.12 s, by −0.002 µM at 1 s (description only).

The pre-onset shape is the previous tap's response. In rest trials (the previous tap ended at
onset) HbO peaks at −3.7 s and HbR bottoms at −3.5 s, 6.3–6.5 s after the previous tap's onset at
−10 s, the same latency as the current tap's own peak (HbO 6.3 s, HbR 6.5 s). In tap trials
(the previous tap was at −20 to −10 s) HbO bottoms at −1.4 s and turns up before onset, and HbR
peaks at +0.1 s. That is the recovery from the previous tap's undershoot.

**5. Marker timing.** The dataset notes ([finger-tapping-2025](../../docs/development/datasets/finger-tapping-2025.md))
give the conditions and their durations (initial rest 20 s, rest 10 s × 16, each finger 10 s × 3,
final rest 20 s). They also say that the SNIRF onsets are exact (20.0 s), while `.nirs` snaps them
to samples (up to 0.128 s apart). The source's `Experimental notes.txt` calls the events
"stimuli". Neither says whether an onset marks the cue or the movement, or how long the reaction
time is.

**RQ2.** The rule can't be used on this dataset's rest vs tap. From t = 0 it gives 1 s for both
configurations and both groups. From t = −3 s it gives −2 s (the 22, both configurations; the six,
default) and −1 s (the six, chosen). So it detects the ramp that starts before onset, not a
response. The time to peak of the mean curve (t = 0–10 s):

| Configuration | 22 | six |
|---|---|---|
| chosen | 5 s (0.760) | 7 s (0.905) |
| default | 5 s (0.775; 4 s 0.775 too) | 5 s (0.894) |

## Deviations

- **The trend is a quadratic, chosen after a first run with a straight line.** A straight line
  fitted over −3 to 0 s flagged a departure at 0.12 s for the tap trials' HbO (+0.015 µM at 1 s,
  CI +0.006 to +0.025) and P(tap) (+0.061 at 1 s). The curves showed why: the tap trials' HbO
  bottoms at −1.4 s and is already rising at onset, so a line fitted across the bend misses at
  its own end. A quadratic follows the bend. The departure search was then limited to the first
  3 s, the fit's own length, since beyond that the quadratic extrapolates the response itself.
- **P(tap) per sample** comes from windows cut every sample, with the model fitted on the sweep's
  1 s windows; a session predicts once a second.

## Limits

- Exploratory: the trend model, the pair rule (5 pairs, 4–10 s against −2–0 s) and the 1 s hold
  were chosen here, not committed beforehand.
- A quadratic over 3 s can absorb a slow change starting at onset. It can't absorb a step or a
  kink within 1.5 s, which is what C predicts.
- Item 4 shows the chosen configuration's filtered signal (Sweep preset) only, over the pairs that
  respond most in run 1. Other pairs could show what these don't.
- The marker timing is undocumented. A late marker would shift every curve, but nothing at onset
  calls for one.
