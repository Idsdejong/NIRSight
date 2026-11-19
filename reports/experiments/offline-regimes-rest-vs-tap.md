# What zero-phase filtering and random k-fold add to rest vs tap

_Planned; nothing has run._

- **Status:** planned (confirmatory once run as planned)
- **RQ:** RQ3
- **Paper elements:** C3, T2, R7
- **Plan committed:** this commit
- **Run:** not yet
- **Command:** `uv run python -m tools.experiments.offline_regimes --out reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 8`
- **Data:** `reports/experiments/data/offline-regimes-rest-vs-tap/`

Step 4 of the [order of work](../paper-structure.md#order-of-work), the "RQ3 regimes" decision.
The program is causal: every filter runs one sample at a time, and a model is scored on a run it
never saw. Two common offline practices are applied to the sweep's chosen configuration, one at a
time and then together, and **nothing is retuned**. Each difference from causal replay is
therefore a lower bound on what the practice adds: a configuration tuned under the practice could
gain more.

## Plan

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, runs 1 and 2. S15 and S23 have one run and aren't used; S25 isn't read. |
| Subjects | All 22 with two runs, the primary result. The good-signal subgroup of the [sweep](rq4-sweep-finger-tapping.md), fixed there in advance (at most 2 pairs flagged bad, SCI < 0.6 or CV > 15 % over the baseline, in run 1 and in run 2): S01, S05, S06, S09, S11, S20, reported next to the 22 and descriptive only. |
| Labels | L1, rest vs tap, chance 0.50. Every score is a balanced accuracy. |
| Configuration | The sweep's overall choice, `L1-logistic-047b7c4010`, unchanged: Sweep preset (OD, Beer–Lambert, Butterworth band-pass 0.02–0.2 Hz, order 2), the dataset's baseline and quality thresholds, 4 s windows every 1 s, D = 0, mean and slope of HbO and HbR, every feature, logistic regression C = 1, seed 0. It is taken from the sweep's own grid (`GRIDS["refine"]`), as `early_rise` does. |
| Regime 1, causal | The sweep's test: train on run 1, score run 2, through the sweep's own `predict_causal` and scoring. **It must reproduce `rq4-sweep-finger-tapping/test/selected.csv` exactly** (every subject, every t from −5 to 10 s); otherwise the tool writes nothing. |
| Regime 2, zero-phase | The same split, but in both runs the band-pass runs forwards and backwards over the whole run (`scipy.signal.sosfiltfilt`, the same second-order sections as the causal filter, scipy's default padding), in place of the causal filter. It is applied to each channel of the Beer–Lambert tap (`hb`), over the run from its first sample, as the causal filter is; non-finite samples stay NaN and the finite ones are filtered together, as the causal filter skips them. Everything before it (OD, Beer–Lambert, the baseline window and the frozen quality flags) and after it (windows, features, model, scoring) is the program's. A guard: the causal filter rerun on the `hb` tap must equal the program's `filtered` tap exactly, so the regime replaces that filter and nothing else. |
| Regime 3, random k-fold | Causal filtering, each run processed on its own as in regime 1. Per subject, the labelled windows (a class at e − D) of runs 1 and 2 are pooled and split into 10 folds, stratified by class, shuffled with seed 0 (`StratifiedKFold(10, shuffle=True, random_state=0)`, windows in time order, run 1 first). A model is fitted on each fold's complement. Every window of both runs, before onset too, gets its prediction from the model of the fold it is in, which didn't train on it. A window without a class was trained on by no model; it gets fold 1's model. |
| Regime 4, both | Zero-phase filtering (regime 2) and random k-fold (regime 3) together, as a typical offline study does. |
| Trials | In every regime and run, the sweep's rule: a trial counts when it starts at least 9.5 s (W_max − ½ s of the sweep's grid) after its run's baseline ends. Regimes 1 and 2 score run 2's trials. Regimes 3 and 4 score the trials of runs 1 and 2: each run is scored on its own predictions, and the two runs' trials are pooled into one balanced accuracy per t (per class, the right trials over the counted ones of both runs). |
| Scoring | Every window scored, from −5 to 10 s since onset, in 1 s steps (`within_trial=False`), as the sweep. |
| Metrics | Primary: the mean balanced accuracy over t = 1–10 s. Secondary: the values at t = 3 and 6 s. The curve from −5 to 10 s. |
| Statistics | Subjects as n. Each regime, for the 22 and for the six: the mean, SD and t-based 95 % CI of each metric. **Regimes 2–4 against causal**, paired per subject: the mean difference with its t-based and bootstrap (10 000 resamples of subjects, seed 0) 95 % CIs and the two-sided Wilcoxon signed-rank p. **The three comparisons on the mean over 1–10 s, for the 22, are one family, Holm-corrected**; that is the confirmatory test. The values at 3 and 6 s, and everything for the six (n = 6 can't give a Wilcoxon p below 0.031), are descriptive. |
| Over time | The paired difference of each regime from causal at every t from −5 to 10 s: the mean and its t-based 95 % CI, for the 22 and the six. Descriptive. The level before onset is read from these differences at t = −5 … 0 s. |
| Expected (R7) | Stated in advance: **zero-phase filtering adds most at early t**. The causal band-pass delays the signal by about 1.9 s at 0.1 Hz; the zero-phase filter has no delay, so the response should reach the windows sooner. R7 holds when regime 2's paired difference from causal is larger, on average, over t = 1–4 s than over t = 5–10 s. No expectation is fixed for k-fold or for the size of any difference. |
| Outputs | `settings.json`; `subjects.csv` (per subject and regime: the three metrics and their differences from causal); `curves-regimes.csv` (per subject, regime and t: the balanced accuracy, its trials and the difference from causal); `over-time.csv` (the paired differences over time, per group); `comparisons.csv` (per group and comparison: the statistics, with Holm's p); `numbers.tex` through `paper_numbers`. `curves.csv` isn't used as a name, since git ignores it. |
| Run | From a committed tree, once. |

## Results

Not run yet.

## Deviations

None yet.

## Limits

To be filled in after the run.
