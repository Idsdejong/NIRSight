# The finger schemes on finger-tapping-2025, read against their level before onset

_Read against their level before onset, none of the finger schemes shows finger information.
L2b (thumb vs other) scores 0.583 over 1–10 s (95 % CI 0.528–0.637, chance 0.50, Holm p = 0.012).
But it is already at 0.595 at t = 0 s, on windows that end before onset, and its rise over the
level before onset, +0.058, isn't significant (Holm p = 0.14). L3b (thumb vs index–middle vs
ring–little) stays at chance: 0.387 (0.338–0.436, chance 0.33, Holm p = 0.12), rise +0.053 (Holm
p = 0.14). L3 rises clearly, +0.224 (Holm p < 0.001), from a level before onset below chance (0.155,
chance 0.25, Holm p = 0.007), the same rest–tap cycle as L1. Its margin is rest's: rest's recall is
0.579, while thumb's is 0.217, below chance. Balanced class weights don't move L1 (−0.000 pp,
CI −0.2 to +0.1 pp)._

- **Status:** confirmatory
- **RQ:** RQ1, RQ3
- **Paper elements:** F2 (finger panels, "fixed order"), R5
- **Plan committed:** `3f209b6`; the tool and L3b in `49d275f`
- **Run:** 2026-11-19, at `49d275f`, clean tree (a detached worktree of that commit, since the main checkout held another session's uncommitted report edits)
- **Command:** `uv run python -m tools.experiments.finger_schemes --out reports/experiments/data/finger-schemes-fixed-order --n-jobs 8`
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

Run on 2026-11-19 at `49d275f` from a clean tree. L1 unweighted reproduces the sweep's
`selected.csv` exactly (462 values: 22 subjects × 21 times). Per subject, run 2 scores 15 tap
trials (3 thumb, 6 index–middle, 6 ring–little) and 15 rests. S19 and S20 have 14 rests, so 29
trials for L1 and L3; these are the runs with the dataset's baseline exceptions. The tables come
from the tool's output; the paper's numbers are in `numbers.tex`.

The 22, mean (t-based 95 % CI):

| Scheme | Chance | Before onset (−5 to −1 s) | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|
| L1, unweighted (the sweep) | 0.500 | 0.311 (0.230–0.392) | 0.673 (0.619–0.727) | +0.362 (0.229–0.495) | 0.736 (0.680–0.791) | 0.737 (0.653–0.821) | 0.760 (0.684–0.836) (5 s) |
| L1, balanced | 0.500 | 0.312 (0.231–0.394) | 0.673 (0.619–0.726) | +0.360 (0.226–0.494) | 0.737 (0.683–0.792) | 0.734 (0.650–0.818) | 0.758 (0.682–0.835) (5 s) |
| L2b | 0.500 | 0.525 (0.469–0.581) | 0.583 (0.528–0.637) | +0.058 (−0.016 to 0.132) | 0.617 (0.546–0.689) | 0.555 (0.479–0.631) | 0.638 (0.563–0.713) (4 s) |
| L3b | 0.333 | 0.334 (0.288–0.380) | 0.387 (0.338–0.436) | +0.053 (−0.006 to 0.111) | 0.427 (0.350–0.504) | 0.369 (0.305–0.432) | 0.427 (0.350–0.504) (3 s) |
| L3 | 0.250 | 0.155 (0.110–0.200) | 0.379 (0.332–0.426) | +0.224 (0.139–0.308) | 0.429 (0.375–0.483) | 0.406 (0.336–0.477) | 0.438 (0.375–0.500) (4 s) |

The six with good signal, descriptive:

| Scheme | Chance | Before onset | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|
| L1, unweighted | 0.500 | 0.172 (0.061–0.282) | 0.777 (0.718–0.837) | +0.606 (0.446–0.765) | 0.827 (0.700–0.955) | 0.899 (0.814–0.985) | 0.905 (0.834–0.976) (7 s) |
| L1, balanced | 0.500 | 0.172 (0.061–0.282) | 0.777 (0.718–0.837) | +0.606 (0.446–0.765) | 0.827 (0.700–0.955) | 0.899 (0.814–0.985) | 0.905 (0.834–0.976) (7 s) |
| L2b | 0.500 | 0.556 (0.371–0.740) | 0.601 (0.515–0.686) | +0.045 (−0.159 to 0.250) | 0.618 (0.509–0.727) | 0.639 (0.488–0.790) | 0.701 (0.621–0.782) (5 s) |
| L3b | 0.333 | 0.365 (0.231–0.499) | 0.381 (0.264–0.497) | +0.016 (−0.128 to 0.160) | 0.389 (0.205–0.573) | 0.380 (0.226–0.534) | 0.463 (0.295–0.631) (5 s) |
| L3 | 0.250 | 0.108 (0.024–0.192) | 0.440 (0.380–0.499) | +0.332 (0.215–0.449) | 0.455 (0.316–0.595) | 0.528 (0.451–0.604) | 0.528 (0.451–0.604) (6 s) |

**Tests**, the 22: two-sided Wilcoxon signed-rank, each test Holm-corrected over the three
schemes:

| Scheme | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L2b | p = 0.006, Holm 0.012 | p = 0.40, Holm 0.80 | p = 0.12, Holm 0.14 |
| L3b | p = 0.12, Holm 0.12 | p = 0.83, Holm 0.83 | p = 0.069, Holm 0.14 |
| L3 | p = 1.2 × 10⁻⁵, Holm 3.6 × 10⁻⁵ | p = 0.002, Holm 0.007 | p = 9.9 × 10⁻⁵, Holm 3.0 × 10⁻⁴ |

**The curve**, mean balanced accuracy, the 22:

| Scheme | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1, unweighted | 0.245 | 0.290 | 0.418 | 0.492 | 0.606 | 0.736 | 0.760 | 0.714 | 0.514 |
| L1, balanced | 0.246 | 0.291 | 0.418 | 0.492 | 0.608 | 0.737 | 0.758 | 0.713 | 0.514 |
| L2b | 0.500 | 0.508 | 0.553 | 0.595 | 0.606 | 0.617 | 0.608 | 0.523 | 0.551 |
| L3b | 0.331 | 0.323 | 0.361 | 0.376 | 0.404 | 0.427 | 0.389 | 0.361 | 0.366 |
| L3 | 0.121 | 0.153 | 0.206 | 0.277 | 0.338 | 0.429 | 0.434 | 0.393 | 0.272 |

- **L2b is a ramp that tops out at onset.** It climbs from chance at −5 s to 0.595 at t = 0 s
  (CI 0.533–0.657). Every window scored at t = 0 ends before onset ([early
  rise](early-rise-rest-vs-tap.md)), so that value is the order alone. From there it gains 0.01
  at 1 s and 0.02 at 3 s, then falls to 0.52 at 7 s. Its mean over 1–10 s is above chance (a),
  but the planned level before onset (−5 to −1 s) averages the ramp's foot, and even against that
  the rise isn't significant (c).
- **L3b doesn't leave chance** (a), before or after onset. The same small ramp to 0.376 at 0 s
  is there too.
- **L3 rises from below chance**, as L1 does: rest and tapping alternate, so before onset the
  model reads the previous block (0.121 at −5 s).

**L3 recall per class**, averaged over 1–10 s (chance 0.25):

| Group | rest | thumb | index–middle | ring–little |
|---|---|---|---|---|
| the 22 | 0.579 (0.505–0.653) | 0.217 (0.131–0.302) | 0.368 (0.316–0.420) | 0.352 (0.291–0.414) |
| the six | 0.723 (0.629–0.816) | 0.261 (0.077–0.445) | 0.400 (0.314–0.486) | 0.375 (0.206–0.544) |

Rest carries L3's margin. Thumb's recall is below chance, and the two finger pairs are a little
above it.

**L3b confusion** over 1–10 s, rows true, the mean share over the 22:

| True \ predicted | thumb | index–middle | ring–little |
|---|---:|---:|---:|
| thumb | 0.276 | 0.435 | 0.289 |
| index–middle | 0.154 | 0.463 | 0.383 |
| ring–little | 0.170 | 0.408 | 0.422 |

The errors lie between index–middle and ring–little (0.38 and 0.41), as the prediction (L11)
has it. But thumb isn't the distinct one either: it is taken for index–middle more often than
it is recognised (0.435 against 0.276). With balanced weights thumb is predicted least often.
The six: thumb 0.233 / 0.406 / 0.361, index–middle 0.097 / 0.453 / 0.450, ring–little
0.164 / 0.381 / 0.456.

**Class weights.** The sweep's logistic regression had none. With `class_weight="balanced"`, L1's
mean over 1–10 s moves by −0.000 (CI −0.002 to +0.001, Wilcoxon p = 0.64) for the 22, and not at
all for the six. Rest and tap windows are nearly balanced in L1. What the weights do to the
finger schemes isn't measured here: they were planned for those schemes from the start.

## Deviations

- **The dataset entry isn't changed.** `DATASETS["finger-tapping-2025"]` still lists L1 only,
  since the sweep's report and launcher read exactly one grid from it. The tool builds each
  scheme's grid from L1's, with that scheme's classes, and checks that the configuration differs
  in nothing else. It sets no spatial-PCA class for L2b and L3b, which have no rest; the chosen
  point has no spatial PCA, so this changes nothing.
- **The tables were printed by a second, identical run.** The first run wrote every file, then
  failed to print its tables, because the console's encoding (cp1252) has no "−". A second run
  of the same commit with UTF-8 output wrote byte-identical CSVs and `numbers.tex`. The record's
  files are the first run's (`settings.json`: clean tree).

Neither changes a number, so the record stays confirmatory.

## Limits

- **The level before onset understates the shortcut.** The planned −5 to −1 s window averages a
  ramp that is still climbing: L2b is at 0.525 there, but at 0.595 at t = 0 s on windows that end
  before onset. So "not above chance before onset" (b) doesn't mean the order adds nothing. It
  means the order's effect sits close to onset, where the previous trial's response decays. The
  flat curve after onset is the stronger evidence: L2b gains about 0.01–0.02 over its t = 0 value.
- Each subject's score rests on 3 thumb, 6 index–middle and 6 ring–little trials, so the finger
  schemes are read at group level only. The six are descriptive.
- With one finger order in every run, the order and the finger can't be separated here. A rise
  after onset would still be an upper bound. The finger answer comes from the own recording
  (step 5).
- One configuration, chosen on L1 and not retuned: a configuration tuned on the finger labels
  could score higher, and would select for the order.
