# The four label schemes on the own recording, leaving one run out

_Planned; not yet run._

- **Status:** planned (confirmatory once run as below)
- **RQ:** RQ1, RQ2, RQ3, RQ4
- **Paper elements:** F2 (own-recording panels), R6, R8, R9 (rerun with the paper's rest class)
- **Plan committed:** this commit
- **Run:** not yet
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --out reports/experiments/data/own-recording-schemes`
- **Data:** `reports/experiments/data/own-recording-schemes/`

Step 5 of the [order of work](../paper-structure.md#order-of-work). finger-tapping-2025 taps the
fingers in one order, so its finger scores are an order-confounded upper bound
([finger schemes](finger-schemes-fixed-order.md), R5). The own recording varies the order, but
not freely: no condition follows itself (`max_in_a_row=1`), so every still follows a tap and no
thumb follows a thumb. Its level before onset is therefore not at chance by design
([order confound](order-confound-own-recording.md), R9). Under the
[reading rule](../paper-structure.md#research-questions) every curve is read as its rise above
its own level before onset, with the value at t = 0 next to it, and for the schemes with a rest
class (L1, L3) also on the matched control. The same run checks the sweep's choice against the
default on timing a model can't predict (R8).

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-01, runs 1–5 (5.09 Hz, 48 pairs), recorded 18 November 2026; final. `failed-attempt-own` isn't used. |
| Rest | The paper's rest class: the cued rest `still` plus the **late rest**, the last 10 s of each rest that follows a still, added in memory by `with_late_rests` (`tools/training/train_eps_finger_tapping_2026.py`) before the windows are labelled, in training and in the held-out run alike. Per run: 18 taps (6 thumb, 3 of each other finger), 9 stills and 9 late rests, so 18 rests against 18 taps (a test checks this on the data). |
| Labels | `LABEL_SCHEMES` of `tools/datasets/finger_tapping.py` with its `rest` class accepting `still` and `late rest` (the recording's between-trial `rest` is in no class). **L1** rest vs tap (all trials, chance 0.50); **L2b** thumb vs another finger (tap trials, 0.50); **L3b** thumb vs index–middle vs ring–little (tap trials, 0.33); **L3** rest vs thumb vs index–middle vs ring–little (all trials, 0.25). Every score is a balanced accuracy. |
| Split | **Leave one run out**: each of the 5 runs is held out once and scored by a model trained on the whole of the other 4 (every window with a class). Not in time order; the paper says so. |
| Trials | The sweep's rule: a held-out trial counts when it starts at least W_max − ½ s = 9.5 s after its run's baseline ends (W_max = 10 s, the grid's longest window), so C and D grade the same trials. Every run's first trial starts at the baseline's end (two taps, ring–little, in runs 1 and 2; three stills in runs 3–5), so these five are left out: **88 taps (30 thumb, 30 index–middle, 28 ring–little) and 87 rests (42 stills, 45 late rests)**. |
| Configurations | **C**, the sweep's overall choice `047b7c4010` (logistic regression C = 1; Butterworth band-pass 0.02–0.2 Hz order 2 after OD and Beer–Lambert; 4 s windows every 1 s, D = 0; mean and slope of HbO and HbR; every feature; no spatial PCA), and **D**, the program's default `d97983d73e` (shrinkage LDA, auto; Butterworth 0.01–0.2 Hz order 2; 10 s windows, D = 0; mean and slope of HbO and HbR). Both are the same grid points (`tools/experiments/grid.py`), built on this dataset's setup and each scheme's classes; a guard checks their ids. The setup: the dataset's OD and Beer–Lambert stages and quality thresholds (`nirsight.json`: SCI < 0.6 or CV > 15 % flags a pair), its source rate, and the baseline from the markers (the initial rest), not `nirsight.json`'s first 20 s. |
| Class weights | Balanced for every scheme under both configurations (step 3 found they don't move L1 on finger-tapping-2025): C's logistic regression with `class_weight="balanced"` (`balanced_logistic_regression`); D's LDA, which has no class weights, with uniform priors (`priors` = 1/k for each class), which weighs each class the same in its pooled covariance and in its decision. That is the one change to each configuration. |
| Scoring | Every window of the held-out run predicted and scored (`within_trial=False`), t = −5 to 10 s since onset in 1 s steps; the five held-out runs' trials pooled into one curve per scheme (each trial tested once). |
| Metrics | Per scheme and configuration. **Primary:** the mean over t = 1–10 s. **Secondary:** the values at 3 and 6 s; the peak over t = 0–10 s and its time (first on a tie). **The level before onset:** the mean over t = −5 to −1 s. **The value at t = 0** (windows that end before onset), next to it, since step 3 found the order shortcut there. **The rise:** the mean over 1–10 s minus the level before onset. |
| Matched control | L1 and L3: only the trials whose previous trial is a tap, i.e. stills (42) and taps after a tap (44); late rests and taps after a still or a late rest are left out. "Previous trial" is the previous cued trial (a tap or a still), so the tap after a late rest is the tap after a still. Same model; only the scored trials change. |
| Groups | L1, per group, the share of trials predicted right at each t: still (42), late rest (45), tap after a tap (44), tap after a still (44), with the trial counts; plus all and matched (balanced). The [order-confound](order-confound-own-recording.md) table, rerun with the paper's rest class. |
| Onset | L1, matched curve only: the first t ≥ 1 s whose 95 % bootstrap interval lies above the matched level before onset (its point value), or "none". |
| L3 recall, L3b confusion | L3's recall per class averaged over 1–10 s (bootstrap CI); L3b's 3 × 3 confusion over 1–10 s, for each true class the share of its scored (trial, t) cells predicted as each class (rows sum to 1), as in step 3. |
| Statistics | One subject, so trials, not subjects. **CIs:** a bootstrap over trials, resampled within class, 10 000 draws, seed 0, percentile 95 %; every quantity is recomputed from the resampled trials (the peak's at its fixed time). **p values:** (a) the mean over 1–10 s against chance and (b) the level before onset against chance: the test labels permuted within each held-out run (among the scheme's, or the matched, trials of that run), the predictions kept, 10 000 permutations, seed 0, two-sided around chance, p = (1 + #extreme) / (1 + 10 000). (c) The rise against 0: a per-trial sign-flip permutation (10 000, seed 0, two-sided) of each trial's rise (its share right over 1–10 s minus over −5 to −1 s), weighted 1 / (k · n_class) so that the statistic is the balanced rise. **Holm** over L1, L2b, L3b and L3 within each of (a), (b) and (c), under C. The matched curves' (a)–(c) are reported uncorrected, outside the families, as the control's reading. D is descriptive except for R8. **Smallest detectable accuracy:** per scheme (and matched curve), under C, the 95th percentile of the permutation null for the mean over 1–10 s and for a single t (t = 5 s). |
| R8 | C against D on L1, on all trials and on the matched trials: the paired per-trial difference in the mean over 1–10 s. Its value is C's minus D's mean over 1–10 s; bootstrap CI (the same resampled trials for both); sign-flip p on the per-trial differences, weighted as in (c). A single test each, no correction. The choice holds if C beats D. |
| Reading | A scheme scores by the order when its level before onset (b), or its value at t = 0, is above chance. It shows a response only if it rises above that level after onset (c). For L1 and L3 the matched curve says how much survives with the previous trial held fixed. L3's recall says whether rest carries its margin, L3b's confusion whether its errors lie between index–middle and ring–little (Ejaz 2015, L11). |
| Outputs | `settings.json`; `trials.csv` (per configuration, scheme, run, trial and t: the trial's class, group, whether matched, the prediction and whether it is right, so later checks don't need a rerun); `curves-schemes.csv` (per configuration, curve and t: balanced accuracy, bootstrap CI, trials); `groups.csv`; `comparisons.csv` (per configuration, curve and quantity: value, CI, the tests with Holm's p; R8; the onset); `recall-L3.csv`; `confusion-L3b.csv`; `null.csv` (the smallest detectable accuracies); `numbers.tex` through `paper_numbers`. |
| Run | From a clean, committed tree, once. |

## Results

Not yet run.

## Deviations

Not yet run.

## Limits

Not yet run.
