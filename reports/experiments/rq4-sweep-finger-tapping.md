# RQ4 sweep on finger-tapping-2025: which choices matter for rest vs tap

_Planned; nothing has run yet. The answer goes here once the test stage has run._

- **Status:** planned
- **RQ:** RQ4 (the model comparison included); its chosen configuration feeds RQ1–RQ3
- **Paper elements:** C4, F2 (rest-vs-tap panel), F3, R1, R2, R3
- **Plan committed:** _this commit_
- **Run:** –
- **Command, development:** `uv run --extra riemann python -m tools.experiments.sweep_dataset --dataset finger-tapping-2025 --stage develop --grid screen --n-jobs 8 --out reports/experiments/data/rq4-sweep-finger-tapping/develop`
- **Command, test:** `uv run --extra riemann python -m tools.experiments.sweep_dataset --dataset finger-tapping-2025 --stage test --grid screen --n-jobs 8 --development reports/experiments/data/rq4-sweep-finger-tapping/develop --out reports/experiments/data/rq4-sweep-finger-tapping/test`
- **Data:** `reports/experiments/data/rq4-sweep-finger-tapping/develop/` and `.../test/`

Steps 1 and 2 of the [order of work](../paper-structure.md#order-of-work). The selection rule and
its reasons are in the [sweep plan](../sweep-plan.md); this record doesn't restate them, it says
how they were applied. The development part is exploratory. The test part is confirmatory against
the choice committed before it ran.

## Plan

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, runs 1–3 only. S15 and S23 have one run and aren't used. S25 is in a dataset of its own and isn't read. |
| Subjects | **Development:** the 16 with three runs (S02, S04, S05, S06, S08, S09, S10, S11, S13, S14, S16, S17, S20, S21, S22, S24), whatever their signal. **Test:** all 22 with two runs, the primary result. **Good-signal subgroup**, fixed in advance and reported next to the 22: at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in run 1 and in run 2, which keeps S01, S05, S06, S09, S11 and S20 (the launcher refuses to run if the rule gives any other set). Bad-pair thresholds as a sweep axis never change who counts. |
| Labels | L1, rest vs tap, chance 0.50. Every score is a balanced accuracy. |
| Signal | The sweep plan's [signal axes](../sweep-plan.md#signal): filter family, low- and high-pass, order, OD/Beer–Lambert implementation, common-average reference, CBSI and bad-pair thresholds, as `SPACE` in `tools/experiments/grid.py`. Everything is causal. Baseline from the markers, as the dataset's settings. |
| Input | Windows of 2–10 s every 1 s, label delay D 0–4 s, measures, feature sets, features kept and spatial PCA, as the sweep plan's [window and input axes](../sweep-plan.md#window-and-labels). |
| Models | Shrinkage LDA, logistic regression, linear SVM, XGBoost, RBF SVM, kNN, Riemannian tangent space + LR, MiniRocket + ridge, with the settings of the [sweep plan](../sweep-plan.md#models). Each model gets the same budget: **151 configurations**, its one-factor-at-a-time points around the program's default, then a seeded random sample (100 points, seed 0) of its valid joint space, for 1208 in all (`GRIDS["screen"]` in `tools/experiments/sweep_dataset.py`). A model's first configuration is the program's default. |
| Selection | Develop on run 3: each of the 16 trains on run 1 and is scored on run 3, and the reverse (32 splits). A configuration's objective is the mean balanced accuracy over t = 1–10 s; each subject is first averaged over its two splits, then the 16 are averaged. Per model, the configuration with the best objective; overall, the best across models. A tie goes to the grid's first configuration. **The screen grid is the final grid**: no refine round is run (see Deviations). The chosen configurations, per model and overall, are committed in `develop/chosen.csv` before the test runs. |
| Test | Train on run 1, score run 2, for all 22: the [run-to-run](../../docs/development/experiments/run-to-run.md) split. In every split, development and test, a trial counts only when it starts at least W_max − ½ s (9.5 s) after the scored run's baseline ends, so every window length grades the same trials: this leaves out the trial at the baseline's end, which the default never graded within 1–10 s. Run once, from a clean tree, against the committed development record. Every configuration of the grid is scored (for F3a); `test/selected.csv` holds the chosen ones. In each stage, five seeded pairs of split and configuration are replayed in a headless session and must match exactly. |
| Default | The program's default, used as the reference: LDA's first configuration (Reference preset, Butterworth 0.01–0.2 Hz order 2, dataset thresholds, 10 s windows, D = 0, mean and slope of HbO and HbR, every feature, shrinkage auto). On the test split it is the run-to-run record's LDA (0.672 for the 22, 0.748 for the six, checked by a `data` test). |
| Metrics | Primary: the mean balanced accuracy over t = 1–10 s (the objective). Secondary: the values at t = 3 and 6 s. The curve from −5 to 10 s for F2's rest-vs-tap panel. |
| Statistics | Subjects as n, for the 22 and for the six separately. Each score: the mean, SD and t-based 95 % CI. **Chosen vs default** (paired, per subject): the mean difference with its t-based and bootstrap 95 % CIs and a two-sided Wilcoxon signed-rank test; a single test, no correction. **Models** (F3b): each model's chosen configuration minus the overall choice, paired, with the same CIs and Wilcoxon tests; the seven comparisons are one family, Holm-corrected, on the mean over t = 1–10 s. With n = 6 a Wilcoxon test can't go below p = 0.031, so the six's tests are reported but can't carry a claim. Values at 3 and 6 s are descriptive (mean and CI). |
| Specification curve (F3a) | Post hoc and descriptive: every configuration's mean test objective over the 22 against its total delay, the filter's group delay at 0.1 Hz plus W/2. A linear detrend has no known group delay; those points are placed at W/2 and marked. Which axes moved the objective is read from the development one-factor-at-a-time points, not from the test. |
| Fixed-timing check | Rest and tapping alternate on a fixed 20 s cycle, so a configuration can score by tracking the cycle. The chosen configuration's test curve is read before onset (t = −5 … 0 s) and at t = 1 s, next to the default's. A score well above chance there, or a very long window, is reported under Limits. It doesn't change the choice; step 5 checks the choice on jittered timing. |
| Tables | Generated from the record's files by a report script committed with the development results, before the test runs; nothing is typed by hand. |

Already seen, before this plan: run 2 under default settings in
[run to run](../../docs/development/experiments/run-to-run.md), and run 3 (the last run of 14 of
the 16) in the [classifier comparison](../../docs/development/experiments/classifier-comparison.md).
Nothing was chosen on them.

## Development

_To be filled after the development stage._

## Results

_To be filled after the test stage._

## Deviations

- **No refine round.** The sweep plan's search procedure allows a factorial refine round over the
  axes that mattered. None is built, so the screen grid is the final grid. This was decided
  before the development stage ran and is part of the committed plan above.
- **The Riemannian model takes 3 or more segments.** The first development run stopped after
  70 min, before it wrote anything, on a Riemannian point with 2 segment means and Ledoit–Wolf
  shrinkage: from 2 samples the centred points are x and −x, the shrinkage estimate is 0 and the
  covariance can't be inverted, on any data. 22 of its 152 points had that combination. A check
  that fitted all 1216 configurations once on S02 (run 1 → 3) found these 22 and no other
  failure. The grid now gives the Riemannian model segments-3, -5 and -10 only. Its sample was
  redrawn (123 of its 152 points kept, still 152). The other seven models' configurations are
  identical. No development or test number existed when this was changed.
- **Windows stop at 10 s, and the first trial after the baseline isn't scored.** The second
  development run scored every configuration (7 h on 8 processes) and then selection refused it:
  in every run the first trial starts at the baseline's end and the second 10 s later, and no
  window ends before the baseline's end + W. So a 2 s window grades the first trial from about
  t = 3 s, the default 10 s window only from t = 11 s, and a 12 s window grades the second trial
  late too: configurations were graded on different trials at t = 1–10 s. The launcher wrote
  nothing, since it wrote only after selection. Checked on all 32 development splits for every
  window length and D = 0 and 4 s; run 2 has the same marker timing, found from its markers alone,
  with no model. The fix: W = 12 s left the grid, and a trial counts only from 9.5 s after the
  baseline's end. The default's objective and its values at 3 and 6 s are unchanged by this (a
  `data` test still gives the run-to-run record's 0.748 and 0.672). Changing a window value redraws
  every model's random sample: each model now has 151 configurations, of which 97–108 were in the
  previous grid. The launcher now checks the graded trials on the first subject before a sweep and
  keeps the scores if selection refuses them. No development or test number was looked at: the
  run's scores were never written.

## Limits

_To be filled after the test stage._
