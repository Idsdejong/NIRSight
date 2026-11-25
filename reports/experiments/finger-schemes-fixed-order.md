# The finger schemes on finger-tapping-2025, read against their level before onset

_Rerun on 2026-11-25 with the new RQ4 sweep's open-access choice `d3db289f1a`. Read against
their level before onset, neither L2b nor L3b rises significantly. L2b (thumb vs other)
scores 0.575 over 1–10 s (95 % CI 0.521–0.630, chance 0.50, Holm p = 0.011). It is at 0.553 before
onset and 0.559 at t = 0 s, on windows that end before onset, and its rise, +0.022, isn't
significant (Holm p = 0.71). L3b (thumb vs index–middle vs ring–little) scores 0.401 (0.354–0.448,
chance 0.33, Holm p = 0.009), from 0.364 before onset; rise +0.037 (Holm p = 0.51). L3 rises +0.224
(Holm p < 0.001) from a level before onset below chance (0.166, chance 0.25, Holm p = 0.018), the
same rest–tap cycle as L1. Rest's recall is 0.638; thumb's is 0.202, below chance._

- **Status:** confirmatory
- **RQ:** RQ1, RQ3
- **Paper elements:** F2 (finger panels, "fixed order"), R5
- **Plan committed:** `3f209b6`; the tool and L3b in `49d275f`
- **Run:** 2026-11-25, at `361c0bb` (the tool at `47d96f4`), clean tree (a worktree on branch `rerun-fingers`). First run 2026-11-19 at `49d275f` with the old sweep's choice `047b7c4010`; its data are in git history.
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.finger_schemes --out reports/experiments/data/finger-schemes-fixed-order --n-jobs 4`
- **Data:** `reports/experiments/data/finger-schemes-fixed-order/`

Step 3 of the [order of work](../paper-structure.md#order-of-work), under the "Fixed finger
order" decision. Every run of every subject taps the fingers in one order (thumb, index, middle,
ring, little, three times), with rest between, so in a held-out run the trial order predicts the
finger as well as it does in training. These scores are therefore an **order-confounded upper
bound**, labelled "fixed order", and never evidence of finger information (R5). Under the
[reading rule](../paper-structure.md#research-questions) each curve is read as its rise above its
own level before onset. That level measures the order shortcut. On this dataset it is a ramp,
not a flat line ([early rise](early-rise-rest-vs-tap.md)).

## Plan

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, runs 1 and 2. S15 and S23 have one run and aren't used; S25 isn't read. |
| Subjects | All 22 with two runs, the primary result. The good-signal subgroup of the [sweep](rq4-sweep-finger-tapping.md), fixed there in advance (at most 2 pairs flagged bad, SCI < 0.6 or CV > 15 % over the baseline, in run 1 and in run 2): S01, S05, S06, S09, S11, S20, reported next to the 22, descriptive only. |
| Labels | `LABEL_SCHEMES` in `tools/datasets/finger_tapping.py`. **L2b**, thumb vs another finger (tap trials, chance 0.50). **L3b**, thumb vs index–middle vs ring–little (tap trials, chance 0.33), new, added next to L2b without changing the other schemes. **L3**, rest vs thumb vs index–middle vs ring–little (all trials, chance 0.25), as it exists. **L1**, rest vs tap (chance 0.50), for reference only. Per scored run: L2b 3 thumb against 12 others; L3b 3 / 6 / 6; L3 15 rests (the trial at the baseline's end is left out, as in the sweep) / 3 / 6 / 6. Every score is a balanced accuracy. |
| Configuration | The sweep's overall choice `047b7c4010`, unchanged: Sweep preset (OD, Beer–Lambert, Butterworth band-pass 0.02–0.2 Hz, order 2), the dataset's baseline and quality thresholds, 4 s windows every 1 s, D = 0, mean and slope of HbO and HbR, every feature, no spatial PCA, logistic regression C = 1, seed 0. Each scheme's configuration is the same grid point built on that scheme's classes. A guard checks that its id is `047b7c4010` and that its setup equals L1's in everything but the classes. |
| Class weights | The sweep's logistic regression has no class weights (`logistic_regression` in `tools/training/training.py`). The plan requires them, so **every scheme is fitted with `class_weight="balanced"`** (`balanced_logistic_regression`, the same estimator otherwise). That is the one change. L1 is run twice: unweighted, which must reproduce `rq4-sweep-finger-tapping/test/selected.csv` exactly (every subject, every t from −5 to 10 s; otherwise the tool writes nothing), and balanced. |
| Test | The sweep's test split: train on run 1, score run 2, through the sweep's `predict_causal`. A training window counts for a scheme when its end lies in a trial of one of its classes; L2b and L3b train on tap windows only. The sweep's trial rule: a trial counts when it starts at least 9.5 s (W_max − ½ s of the sweep's grid) after the run's baseline ends. |
| Scoring | Every window scored (`within_trial=False`), as the sweep, from t = −5 to 10 s since onset in 1 s steps. |
| Metrics | Per subject and scheme. **Primary:** the mean balanced accuracy over t = 1–10 s. **The level before onset:** the mean over t = −5 to −1 s. **The rise:** the mean over 1–10 s minus the level before onset. **Secondary:** the values at 3 and 6 s; the peak of the group's mean curve over t = 0–10 s and its time (as in the [early rise](early-rise-rest-vs-tap.md) record), with the t-based CI at that time. |
| L3 recall | Per subject, each class's recall (rest, thumb, index–middle, ring–little) averaged over t = 1–10 s; its mean and t-based CI over the 22 and the six. Shows whether rest carries L3's margin. |
| L3b confusion | Per subject, the 3 × 3 matrix over t = 1–10 s: for each true class, the share of its scored (trial, t) cells predicted as each class (rows sum to 1); its mean over the 22 and the six. Shows whether the errors lie between index–middle and ring–little, as Ejaz 2015 (L11) predicts. |
| Statistics | Subjects as n, the 22. Per scheme (L2b, L3b, L3): the mean with its t-based 95 % CI of the mean over 1–10 s, the level before onset and the rise. Two-sided Wilcoxon signed-rank tests: **(a)** the mean over 1–10 s against the scheme's chance; **(b)** the level before onset against chance (the shortcut measured); **(c)** the rise against 0. **Each of (a), (b) and (c) is Holm-corrected over the three schemes.** The values at 3 and 6 s, the peak, the recall and the confusion are descriptive, as is everything for the six. L1 isn't tested against chance here. **Class weights:** L1 balanced minus unweighted, paired per subject, on the mean over 1–10 s: the mean difference with its t-based CI and the Wilcoxon p, one test, no correction. |
| Reading | A scheme whose level before onset is above chance (b) scores by the order. It shows finger information only if it rises after onset (c), and even then the rise is read as an upper bound, since the response to the previous finger also changes after onset. |
| Outputs | `settings.json`; `subjects.csv` (per subject and scheme: trials, the metrics, and the mean over 1–10 s and the level before onset minus chance); `curves-schemes.csv` (per subject, scheme and t: the balanced accuracy and its trials; `curves.csv` is git-ignored); `comparisons.csv` (per group and scheme: each quantity's mean, SD and CI, with the tests and Holm's p for the 22, and the peak); `recall-L3.csv`; `confusion-L3b.csv`; `numbers.tex` through `paper_numbers`. |
| Run | From a clean, committed tree, once. |

## Results

Run on 2026-11-25 at `361c0bb` from a clean tree. L1 reproduces the new sweep's
`rq4-sweep/open-test/selected.csv` (the `overall` rows) exactly: 352 values, 22 subjects × 16
times from −5 to 10 s. Per subject, run 2 scores 15 tap trials (3 thumb, 6 index–middle, 6
ring–little) and 15 rests. S19 and S20 have 14 rests, so 29 trials for L1 and L3; these are the
runs with the dataset's baseline exceptions. The tables come from the tool's output; the paper's
numbers are in `numbers.tex`. Every scheme is fitted with the sweep's `balanced_logistic_regression`.

The 22, mean (t-based 95 % CI):

| Scheme | Chance | Before onset (−5 to −1 s) | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|
| L1 (the sweep) | 0.500 | 0.286 (0.200–0.371) | 0.703 (0.652–0.754) | +0.417 (0.282–0.552) | 0.789 (0.737–0.841) | 0.772 (0.694–0.850) | 0.812 (0.753–0.870) (4 s) |
| L2b | 0.500 | 0.553 (0.490–0.617) | 0.575 (0.521–0.630) | +0.022 (−0.063 to 0.106) | 0.608 (0.533–0.683) | 0.597 (0.523–0.671) | 0.608 (0.533–0.683) (3 s) |
| L3b | 0.333 | 0.364 (0.310–0.418) | 0.401 (0.354–0.448) | +0.037 (−0.026 to 0.101) | 0.419 (0.366–0.473) | 0.427 (0.359–0.494) | 0.429 (0.357–0.502) (1 s) |
| L3 | 0.250 | 0.166 (0.112–0.219) | 0.390 (0.344–0.435) | +0.224 (0.133–0.315) | 0.411 (0.362–0.460) | 0.435 (0.369–0.501) | 0.448 (0.385–0.510) (5 s) |

The six with good signal, descriptive:

| Scheme | Chance | Before onset | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|
| L1 | 0.500 | 0.152 (0.046–0.257) | 0.797 (0.736–0.858) | +0.645 (0.485–0.806) | 0.855 (0.725–0.985) | 0.906 (0.825–0.987) | 0.928 (0.853–1.003) (5 s) |
| L2b | 0.500 | 0.657 (0.450–0.864) | 0.573 (0.500–0.646) | −0.084 (−0.300 to 0.131) | 0.569 (0.421–0.718) | 0.576 (0.458–0.695) | 0.625 (0.457–0.793) (1 s) |
| L3b | 0.333 | 0.413 (0.267–0.559) | 0.404 (0.312–0.495) | −0.009 (−0.161 to 0.143) | 0.370 (0.275–0.466) | 0.454 (0.324–0.584) | 0.500 (0.291–0.709) (0 s) |
| L3 | 0.250 | 0.121 (0.001–0.242) | 0.450 (0.408–0.493) | +0.329 (0.188–0.470) | 0.448 (0.385–0.511) | 0.530 (0.478–0.583) | 0.530 (0.478–0.583) (6 s) |

**Tests**, the 22: two-sided Wilcoxon signed-rank, each test Holm-corrected over the three
schemes:

| Scheme | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L2b | p = 0.011, Holm 0.011 | p = 0.13, Holm 0.25 | p = 0.71, Holm 0.71 |
| L3b | p = 0.004, Holm 0.009 | p = 0.22, Holm 0.25 | p = 0.26, Holm 0.51 |
| L3 | p = 6.7 × 10⁻⁶, Holm 2.0 × 10⁻⁵ | p = 0.006, Holm 0.018 | p = 2.1 × 10⁻⁴, Holm 6.4 × 10⁻⁴ |

**The curve**, mean balanced accuracy, the 22:

| Scheme | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.211 | 0.273 | 0.390 | 0.512 | 0.597 | 0.789 | 0.786 | 0.737 | 0.498 |
| L2b | 0.578 | 0.527 | 0.564 | 0.559 | 0.591 | 0.608 | 0.591 | 0.561 | 0.523 |
| L3b | 0.354 | 0.354 | 0.396 | 0.424 | 0.429 | 0.419 | 0.391 | 0.414 | 0.351 |
| L3 | 0.113 | 0.156 | 0.227 | 0.290 | 0.352 | 0.411 | 0.448 | 0.419 | 0.266 |

- **L2b holds its level from before onset.** It is 0.578 at −5 s, 0.564 at −1 s and 0.559 at
  t = 0 s (CI 0.495–0.622); every window scored at t = 0 ends before onset ([early
  rise](early-rise-rest-vs-tap.md)). After onset it reaches 0.608 at 3 s and falls to 0.523 at
  10 s. Its mean over 1–10 s is above chance (a); its rise isn't significant (c).
- **L3b** is above chance over 1–10 s (a), but it is already at 0.424 at t = 0 s (CI 0.346–0.503)
  and its rise isn't significant (c).
- **L3 rises from below chance**, as L1 does: rest and tapping alternate, so before onset the
  model reads the previous block (0.113 at −5 s).

**L3 recall per class**, averaged over 1–10 s (chance 0.25):

| Group | rest | thumb | index–middle | ring–little |
|---|---|---|---|---|
| the 22 | 0.638 (0.572–0.704) | 0.202 (0.118–0.285) | 0.388 (0.335–0.441) | 0.331 (0.271–0.391) |
| the six | 0.771 (0.689–0.853) | 0.222 (0.073–0.372) | 0.408 (0.294–0.523) | 0.400 (0.229–0.571) |

Rest has the highest recall. Thumb's recall is below chance, and the two finger pairs are above
it.

**L3b confusion** over 1–10 s, rows true, the mean share over the 22:

| True \ predicted | thumb | index–middle | ring–little |
|---|---:|---:|---:|
| thumb | 0.267 | 0.436 | 0.297 |
| index–middle | 0.150 | 0.508 | 0.342 |
| ring–little | 0.187 | 0.383 | 0.430 |

Index–middle and ring–little are taken for each other at 0.342 and 0.383. Thumb is taken for
index–middle more often than it is recognised (0.436 against 0.267), and is predicted least often.
The six: thumb 0.228 / 0.461 / 0.311, index–middle 0.133 / 0.500 / 0.367, ring–little
0.186 / 0.331 / 0.483.

## Deviations

- **The dataset entry isn't changed.** `DATASETS["finger-tapping-2025"]` still lists L1 only,
  since the sweep's report and launcher read exactly one grid from it. The tool builds each
  scheme's grid from L1's, with that scheme's classes, and checks that the configuration differs
  in nothing else. It sets no spatial-PCA class for L2b and L3b, which have no rest; the chosen
  point has no spatial PCA, so this changes nothing.
- **The tables were printed by a second, identical run (first run, 2026-11-19).** The first run
  wrote every file, then failed to print its tables, because the console's encoding (cp1252) has
  no "−". A second run of the same commit with UTF-8 output wrote byte-identical CSVs and
  `numbers.tex`. The record's files were the first run's (`settings.json`: clean tree).
- **Rerun with the new sweep's choice (2026-11-25).** The RQ4 sweep was redone
  ([sweep plan](../sweep-plan.md), `data/rq4-sweep/`); its open-access overall choice is
  `L1-logistic-d3db289f1a`: Butterworth 0.02–0.2 Hz order 2, common average on, 6 s windows,
  mean and slope per second, logistic regression C = 1. The record now uses that point, built on
  each scheme's classes from the new grid, in place of `047b7c4010`. L1 is checked against
  `rq4-sweep/open-test/selected.csv` (t = −5 to 10 s, 352 values) instead of
  `rq4-sweep-finger-tapping/test/selected.csv`.
- **The unweighted L1 run and the class-weights comparison are dropped.** Every model of the new
  grid already has balanced class weights (`balanced_logistic_regression`), so the sweep's own
  estimator is the balanced one: L1 balanced is the sweep's L1, and an unweighted run no longer
  reproduces anything. The paired "balanced minus unweighted" test of the Plan isn't run.

The first run's two deviations change no number.

## Limits

- **The level before onset is one summary of the shortcut.** The planned −5 to −1 s window
  averages the curve before onset: L2b is at 0.553 there and at 0.559 at t = 0 s on windows that
  end before onset, and (b) isn't significant for it. After onset L2b gains at most 0.05 over its
  t = 0 value (0.608 at 3 s).
- Each subject's score rests on 3 thumb, 6 index–middle and 6 ring–little trials, so the finger
  schemes are read at group level only. The six are descriptive.
- With one finger order in every run, the order and the finger can't be separated here. A rise
  after onset would still be an upper bound. The finger answer comes from the own recording
  (step 5).
- One configuration, chosen on L1 and not retuned: a configuration tuned on the finger labels
  could score higher, and would select for the order.
