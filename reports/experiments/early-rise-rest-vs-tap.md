# Rest vs tap's early rise on finger-tapping-2025

_The rise from 0.51 at t = 0 to 0.60 at t = 1 s is the previous block's response at its phase in
the fixed 20 s cycle (B), not a scoring switch (A) or a fast change at onset (C). The sweep scores
every window throughout, and a session's scoring gives the same values from t = 0.75 s. The step
into t = 1 s (+0.09) is smaller than the steps into 0 s (+0.12) and 2 s (+0.13). Both classes'
recall rises from 0 to 1 s, rest more than tap (+0.11 and +0.06). The model's P(tap) keeps its
pre-onset course through onset, and the tap trials' HbO and HbR don't leave their pre-onset trend
within 3 s of onset. The rest trials' HbO does, upward from 0.12 s: the previous tap's fall slows,
and the quadratic trend doesn't follow the turn. Before onset the curve is a ramp, not a level
(0.27 at −3 s to 0.51 at 0 s), so RQ2's onset can't be read on this dataset. Its time to peak
can: 4 s for the 22 (0.812, chance 0.50)._

- **Status:** exploratory
- **RQ:** RQ2
- **Paper elements:** R12, P14
- **Run:** 2026-11-25, at `3ecbc79`, clean tree
- **Command:** `uv run python -m tools.experiments.early_rise --out reports/experiments/data/early-rise-rest-vs-tap --n-jobs 4`
- **Data:** `reports/experiments/data/early-rise-rest-vs-tap/` (`modes.csv`, `recall.csv`,
  `decision.csv`, `average.csv`, `departures.csv`, `rq2.csv`, `pairs.csv`, `settings.json`)

Step 0 of the [order of work](../paper-structure.md#order-of-work).

## Plan

| | |
|---|---|
| Data | finger-tapping-2025, the RQ4 sweep's open-access test split ([sweep plan](../sweep-plan.md), records in `data/rq4-sweep/open-test/`): train run 1, score run 2, with the sweep's splits for its longest window of 10 s |
| Subjects | The 22 with two runs. The six good-signal subjects (S01, S05, S06, S09, S11, S20) are summarised apart, as description only |
| Labels | L1, rest vs tap, chance 0.50 |
| Configuration | The sweep's open-access choice, logistic regression `d3db289f1a`, frozen on development before the test: Butterworth band-pass 0.02–0.2 Hz order 2, then a common average reference, W = 6 s, D = 0, mean and slope of HbO and HbR per second (six 1 s parts of the window), every training window, C = 1 with balanced class weights. It is taken from the sweep's own grid (`rq4_sweep.unit_configurations("open-test")`) and fitted by its `predict_causal` with seed 0. The every-window curves at whole seconds equal the sweep's `selected.csv` (its `overall` rows; 352 values, checked by the tool) |
| 1. Scoring modes | Balanced accuracy from −3 to 3 s in 0.25 s steps: every window scored (`within_trial=False`, the sweep's curve) and a session's scoring (the latest prediction issued during the trial), for t > 0 |
| 2. Recall | Per class at t = −2 … 3 s, every window scored |
| 3. P(tap) | The fitted model's P(tap) on windows cut every sample (0.256 s; the features and the model are unchanged: each per-second feature is computed over a sixth of the window's own samples, wherever it ends), trial-locked from −5 to 5 s, mean per class and their difference |
| 4. Grand average | The configuration's processed HbO and HbR on run 2 (band-pass and common average reference), per class, −5 to 10 s, over each subject's 5 most responsive good pairs per measure. The pairs are chosen on run 1 alone: the tapping trials' mean over 4–10 s minus their mean over −2–0 s, largest rise for HbO and largest fall for HbR (`pairs.csv`) |
| Pre-onset trend | For 3 and 4: per subject, a quadratic fitted over −3 to 0 s and extended. The departure is the first t > 0 from which the 95 % CI of the mean residual excludes 0 on one side for 1 s, all of it by 3 s (the fit's own length) |
| 5. Marker timing | What the dataset notes document |
| RQ2 | The rule "the first t whose paired CI of the rise from a reference time lies above 0", from t = 0 and from t = −3 s, and the time to peak of the mean curve over t = 0–10 s, on the 1 s grid |
| Statistics | Subjects as n; t-based 95 % CIs over the 22 |

## Results

**1. Scoring modes (A).** The two modes give the same values from t = 0.75 s. They differ only at
t = 0.5 s, where the session's value is 0.009 higher: window ends lie at onset + k + ½ s, and about
half the onsets are 0.01 s later than the grid, so the first window ending after onset comes
0.01 s after t = 0.5 s; the every-window value at 0.5 s still uses the window ending 0.5 s before
onset for those trials, while the session doesn't count them yet. Before t = 0.5 s a session has
no prediction from the trial at all. The sweep scores every window throughout (`rq4_sweep.py`,
with `within_trial=False` over its whole curve), so its curve has no switch at onset. **Reach:**
none on the sweep's objective (t = 1–10 s) or on F2.

The 22, mean (95 % CI):

| t (s) | every window | session |
|---:|---|---|
| −3 | 0.273 (0.178–0.369) | – |
| −2.5 | 0.322 (0.217–0.426) | – |
| −2 | 0.326 (0.217–0.435) | – |
| −1.5 | 0.385 (0.262–0.508) | – |
| −1 | 0.390 (0.266–0.513) | – |
| −0.5 | 0.507 (0.401–0.613) | – |
| 0 | 0.512 (0.408–0.615) | – |
| 0.25 | 0.512 (0.408–0.615) | – |
| 0.5 | 0.585 (0.496–0.675) | 0.594 (0.507–0.681) |
| 0.75 | 0.597 (0.509–0.685) | 0.597 (0.509–0.685) |
| 1 | 0.597 (0.509–0.685) | 0.597 (0.509–0.685) |
| 1.5 | 0.719 (0.657–0.781) | 0.719 (0.657–0.781) |
| 2 | 0.731 (0.671–0.791) | 0.731 (0.671–0.791) |
| 2.5 | 0.786 (0.731–0.840) | 0.786 (0.731–0.840) |
| 3 | 0.789 (0.737–0.841) | 0.789 (0.737–0.841) |

Every 0.25 s point is in `modes.csv`; the curve steps once a second, at onset + k + ½ s. Its steps
from −3 to 3 s are +0.05, +0.06, +0.12, **+0.09**, +0.13, +0.06. The step into t = 1 s is smaller
than the steps into 0 s and 2 s.

**2. Recall per class.** Both classes carry the rise. From t = 0 to 1 s rest gains 0.11 and tap
0.06; from −1 to 0 s rest gains 0.13 and tap 0.12; from 1 to 2 s rest gains 0.12 and tap 0.15.
Every window scored:

| t (s) | rest, 22 | tap, 22 | rest, six | tap, six |
|---:|---|---|---|---|
| −2 | 0.298 (0.171–0.424) | 0.355 (0.255–0.454) | 0.156 | 0.233 |
| −1 | 0.386 (0.244–0.527) | 0.394 (0.280–0.507) | 0.302 | 0.300 |
| 0 | 0.514 (0.394–0.634) | 0.509 (0.410–0.608) | 0.461 | 0.489 |
| 1 | 0.628 (0.532–0.723) | 0.567 (0.472–0.661) | 0.664 | 0.578 |
| 2 | 0.747 (0.674–0.820) | 0.715 (0.656–0.774) | 0.755 | 0.722 |
| 3 | 0.772 (0.705–0.838) | 0.806 (0.760–0.852) | 0.866 | 0.844 |

**3. P(tap) (B against C): no kink at onset.** The class difference in mean P(tap) (tap trials
minus rest trials) rises steadily through onset, from −0.41 at −2.95 s to +0.10 at 0.12 s and
+0.35 at 1.14 s. It crosses 0 before onset: between −0.65 and −0.39 s for the 22, and between
−0.39 and −0.14 s for the six. Its rise per sample is 0.032–0.063 from −1.9 to −0.6 s,
0.041–0.056 from −0.4 to 0.4 s and 0.048–0.071 from 0.6 to 1.9 s; the steepest step within 3 s
of onset, 0.071, ends at 0.63 s, in line with the pre-onset trend's slope at 0 (0.26 per s,
0.066 per sample). The rest trials' P(tap) falls from 0.55 at −0.90 s to 0.43 at 0.12 s and 0.34
at 0.89 s; the tap trials' rises from 0.44 to 0.53 and 0.63. Against the quadratic pre-onset
trend, no class and no difference departs within 3 s, for the 22 or the six. The 22, residual at
1 s: rest +0.050 (−0.041 to +0.141), tap −0.009 (−0.074 to +0.056), difference −0.059 (−0.187
to +0.068).

**4. Grand average (C): no change in the tap trials at onset beyond the trend.** For the 22
neither the tap trials' HbO nor their HbR departs from its quadratic pre-onset trend within 3 s
of onset, and neither does the rest trials' HbR. The rest trials' HbO departs from 0.12 s, upward,
and with it the difference. Residuals at 1.5 s, in µM:

| | HbO | HbR |
|---|---|---|
| tap trials | +0.0004 (−0.005 to +0.006) | −0.002 (−0.004 to +0.001) |
| rest trials | +0.011 (+0.003 to +0.019) | −0.001 (−0.004 to +0.001) |
| tap − rest | −0.011 (−0.019 to −0.003) | −0.0001 (−0.004 to +0.004) |

The rest trials' departure is the previous tap's fall slowing. Their HbO peaks at −2.4 s and
falls fastest across onset (−0.004 µM from −0.39 to 0.12 s), then slower (−0.003 per 0.5 s to
1.1 s, −0.001 from 2.2 to 2.7 s). The quadratic fitted over −3 to 0 s holds the peak and keeps
bending down, so it falls below the curve after onset. The departure lies in the class with no
new event at onset, and it is upward, against the tap trials' direction. Among the six, the rest
trials' HbO doesn't depart; only their HbR departs, from 0.89 s, by −0.002 µM at 1 s
(description only).

For scale, the tap trials' HbO rises 0.049 µM from its minimum to its peak at 7.5 s, and their HbR
falls 0.019 µM to its trough at 6.8 s. The tap trials' HbR residual reaches −0.003 µM at 2 s
(−0.006 to +0.001), where the response would begin.

The pre-onset shape is the previous tap's response. In rest trials (the previous tap ended at
onset) HbO peaks at −2.4 s and HbR bottoms at −3.2 s, 7.6 and 6.8 s after the previous tap's
onset at −10 s, the same latency as the current tap's own peak (HbO 7.5 s, HbR 6.8 s). In tap
trials (the previous tap was at −20 to −10 s) HbO bottoms at −1.2 s and turns up before onset,
and HbR peaks at −0.4 s. That is the recovery from the previous tap's undershoot.

**5. Marker timing.** The dataset notes ([finger-tapping-2025](../../docs/development/datasets/finger-tapping-2025.md))
give the conditions and their durations (initial rest 20 s, rest 10 s × 16, each finger 10 s × 3,
final rest 20 s). They also say that the SNIRF onsets are exact (20.0 s), while `.nirs` snaps them
to samples (up to 0.128 s apart). The source's `Experimental notes.txt` calls the events
"stimuli". Neither says whether an onset marks the cue or the movement, or how long the reaction
time is.

**RQ2.** The rule can't be used on this dataset's rest vs tap. From t = 0 it gives 1 s for both
groups. From t = −3 s it gives −1 s (the 22) and 0 s (the six). So it detects the ramp that starts
before onset, not a response. The time to peak of the mean curve (t = 0–10 s) is 4 s for the 22
(0.812) and 5 s for the six (0.928).

## Deviations

- **Rerun with the new RQ4 sweep's choice.** The first run (2026-11-19, at `438409f`, dirty tree)
  used the old sweep's choice, logistic `047b7c4010` (W = 4 s, whole-window mean and slope, no
  common average reference). This run uses the redone sweep's open-access choice, `d3db289f1a`,
  and checks its curves against that sweep's committed `selected.csv` instead of the old sweep's
  local `curves.csv`. In the first run the rest trials' HbO residual at 1.5 s was +0.013 µM
  (−0.001 to +0.027), its CI just including 0.
- **The program's default configuration is dropped.** The first run also scored LDA
  `d97983d73e` (Reference preset, W = 10 s); it isn't in the new grid.
- **The grand average's signal has a common average reference.** Item 4 reads the configuration's
  filtered tap, which now holds the common average reference stage after the band-pass. Its
  amplitudes are smaller than the first run's (tap HbO rises 0.049 µM against 0.080 µM) and its
  peaks later (HbO 7.5 s against 6.3 s).
- **The trend is a quadratic, chosen after the first run's first pass with a straight line.** A
  straight line fitted over −3 to 0 s flagged a departure at 0.12 s for the tap trials' HbO and
  P(tap). The curves showed why: the tap trials' HbO bottoms before onset and is already rising
  at onset, so a line fitted across the bend misses at its own end. A quadratic follows the bend.
  The departure search was then limited to the first 3 s, the fit's own length, since beyond that
  the quadratic extrapolates the response itself.
- **P(tap) per sample** comes from windows cut every sample, with the model fitted on the sweep's
  1 s windows; a session predicts once a second. The per-sample ends don't coincide with the 1 s
  grid's (up to 0.124 s apart), so the two can't be compared value for value.

## Limits

- Exploratory: the trend model, the pair rule (5 pairs, 4–10 s against −2–0 s) and the 1 s hold
  were chosen here, not committed beforehand.
- A quadratic over 3 s can absorb a slow change starting at onset. It can't absorb a step or a
  kink within 1.5 s, which is what C predicts. It also can't follow a smooth turn from a peak into
  a slowing fall, which is what the rest trials' HbO shows.
- Item 4 shows the configuration's processed signal (band-pass and common average reference)
  only, over the pairs that respond most in run 1. Other pairs could show what these don't.
- The marker timing is undocumented. A late marker would shift every curve, but nothing at onset
  calls for one.
