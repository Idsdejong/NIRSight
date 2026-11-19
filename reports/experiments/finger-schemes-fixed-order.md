# The finger schemes on finger-tapping-2025, read against their level before onset

_Planned; nothing has run._

- **Status:** planned (confirmatory once run as planned)
- **RQ:** RQ1, RQ3
- **Paper elements:** F2 (finger panels, "fixed order"), R5
- **Plan committed:** this commit
- **Run:** not yet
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

Not run yet.

## Deviations

None yet.

## Limits

To be filled in after the run.
