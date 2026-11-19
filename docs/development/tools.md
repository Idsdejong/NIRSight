# Development tools

Dataset helpers, Turbo-Satori audits and diagnostics live in `tools/` under the accepted
[repository boundary](../program/decisions.md#repository-separation-2026-10-30). Run them as
modules from the checkout root after `uv sync --locked` (default `dev` includes the `tools`
dependency group and the official BIDS validator, `bids-validator-deno`). For tooling without
test/lint packages, use
`uv sync --locked --no-dev --group tools`. The program wheel excludes tools and workbook support.
The commands, inputs and outputs are listed in the [tools README](../../tools/README.md).

## Training and evaluation

`tools/training/` fits models on dataset recordings and tests them through the program itself.

A recording's windows come in three steps, so a window's features are the numbers the session
computes at the same end, and a caller can keep an earlier step while it varies a later one:

1. **Prepare** (`session.dataset.prepare_recording`, a `PreparedRun`): `read_bids_recording`, the
   session axis (s since the first sample), the baseline from the setup's rule, the recording's
   markers and its dataset's marker map, and the quality flags frozen with the setup's
   thresholds. `session/preparation.py` holds these steps; the session calls the same functions,
   and a test checks that a prepared run equals a session that received every sample.
2. **Process** (`session.preparation.process_run`, a `ViewPipeline`): one push through the preset.
   It is the expensive step, and depends only on the prepared run, the preset and the processing
   rate.
3. **Cut and label** (`cut_windows`, then `label_windows`): the model's tap cut by the live model's
   `WindowCutter`, the pairs flagged bad set to NaN (the estimator's imputer fills them), and the
   class of each end at `e − D` (`expected_classes`).

A `TrainingSetup` is the same for every recording: the classes, the preset, the baseline rule,
the processing sample rate, the windows, the model input (tap, measures, features), for
example `measures=("hbo",), features=("mean", "minimum", "mean_last_third")`, and the quality
thresholds that flag a pair bad (None: the dataset's). `TrainingSetup.from_dataset` reads the
preset, the baseline rule, the processing rate and the thresholds from a dataset's
`nirsight.json`. Per dataset comes only its marker map. A model doesn't hold its thresholds, so a
session that runs it needs the same ones in its settings; a replay sets them
(`replay_settings`).

- `recording_windows(path, setup)` gives every window, doing the three steps;
  `training_windows(path, setup, until)`
  keeps the windows with a class whose end is at most `until` (None: the whole run).
- `fit(windows, setup, name, algorithm, factory, seed)` (or `train` from `TrainingItem`s) fits
  `factory(seed)` and records, per recording, the span its windows cover: from the first
  window's start (first end − W) to the last end. The recordings need the same model input and
  wavelengths, and rates within 1 %; every class needs a window.
- `shrinkage_lda` (LDA with Ledoit–Wolf shrinkage), `svm` (a linear SVC with Platt scaling over
  5 folds), `logistic_regression` and `xgboost` (200 trees of depth 3, one thread) are
  `SimpleImputer → StandardScaler → model`. An XGBoost model loads only with the xgboost version
  it was saved with. `rbf_svm` (an RBF SVC, γ `"scale"`, Platt scaling as `svm`) and `knn`
  (k = 5) are built the same way.
- `riemann_lr` (`SimpleImputer → TangentSpaceFeatures → LogisticRegression`; the `riemann`
  extra) and `minirocket` (`SimpleImputer → MiniRocket → StandardScaler →` a ridge classifier with
  Platt scaling) read each channel's features as a series, such as its 10 segment means. Their
  input's layout is set with `set_params` before fitting (`tangentspacefeatures__features_per_channel`
  and `__blocks`, the measures; `minirocket__features_per_channel`, at least 9); unset, fitting
  refuses. The steps are the program's (`classify/steps.py`, `minirocket.py`, `riemann.py`), so
  the app loads these models.
- `spatial_pca(factory, components, features_per_channel, fit_class)` gives a factory whose
  estimator first removes the first `components` principal components across channels from each
  feature (`SimpleImputer → SpatialPCA → the estimator of factory`), fitted on the training windows
  of class `fit_class` (None: every window). It is a `WithSpatialPCA` value, as `SelectBest`, and
  goes outside a `select_best`, which loses the layout.
- `select_best(factory, count)` gives a factory whose estimator reads only the `count` features
  with the highest ANOVA F (`SimpleImputer → SelectKBest → the estimator of factory`). The
  selection is fitted with the model, so it sees the training windows alone. The model's input
  still names every channel, so a session needs them all. It is a `SelectBest` value, not a
  closure, so two with the same factory and count are one configuration in a sweep, and
  `describe()` names it in a record.
- `save_in_datasets` saves the model in `derivatives/nirsight/models/` of every dataset it was
  trained on, so each dataset's app finds it. It checks that the name is free in all of them
  before writing any.

`evaluation.py` tests a model the way the app runs it: `evaluate(recording, model)` opens the
recording with `open_session` and its dataset's settings, replays it at max speed with the model
loaded, and returns the model's status once every sample is processed. `settings=` replaces the
dataset's: the model classifies the session's signal, so a model trained on another preset is
tested on that preset only when the settings say so (else the Preset check warns). `report` prints the
checks, the pairs filled from training, the first prediction, the trial-locked balanced accuracy
(its mean over t = 1–10 s) against chance with the recall and the confusion matrix pooled over those
times, and the blocks with the median switch delay. On a recording the model was trained on, the session predicts and scores only after the
trained span ([model files](../program/formats.md#model)), so the scores are of held-out time.
The span ends at the last window with a class, so a model trained on a whole run may still
predict an unlabelled tail of it (a final rest), unscored; it is blocked only when no window
fits after the span.

The tests check that on a recording not trained on, the session's probabilities equal
`predict_proba` of the training features at the same ends.

The launchers and their constants are listed in the [tools README](../../tools/README.md).

## Experiments

`tools/experiments/` answers a question with `tools/training/`: shared modules without dataset
words, and launchers holding the dataset, its classes and the constants. Every number comes from the
program's own causal pipeline and scoring, so the results are what the app computes live.

**Subjects and inclusion** (`subjects.py`): the rule fixed in advance, replicable from code. A
subject is included when every run used has at most `MAX_BAD_PAIRS` (2) pairs flagged bad by the
program's baseline flags.

- `subject_runs(dataset)` gives each subject's recordings in run order; `first_runs(dataset, count)`
  each subject's `count` lowest-numbered runs, leaving out a subject with fewer.
- `bad_pair_count(prepared)` is `BaselineQuality.counts()[Flag.BAD]`, which counts all the pairs,
  not only those a model reads, and refuses a run without flags.
- `apply_inclusion(runs)` gives each subject's counts and whether it is included;
  `included_subjects` the ones that are. Sport2 keeps 13 of 20 and finger-tapping-2025 runs 1–2 keep
  6 of 22; `data` tests check both. S25 is in a dataset of its own, so it is never listed.

**Splits** (`splits.py`): what a subject's model trains on and is tested on, from the recordings'
own markers, never from hard-coded times.

- `within_run_split(subject, path, group_size, calibration_groups, longest_window_seconds)`: a run
  with no other run has held-out time. Its task markers fall into groups (Sport2: every 5th tap
  onset starts a round). The first groups calibrate, and training stops W_max, the grid's longest
  window (`sweep.longest_window_seconds(configurations)`), before the onset of the first test group's
  first task (`TrainingItem.until_seconds`: 320 s on Sport2 with W_max = 10 s, round 4's first tap
  being at 330 s). `Split.test_trials` holds the test trials together (`ALL_TRIALS`) and per group
  (`"4"`, `"5"`), so round 5, which breaks the predecessor pattern, is scored apart from round 4.
- `between_runs_split(subject, train, test, group_size, longest_window_seconds=None)`: train on
  one whole run, test on another (finger-tapping-2025: run 1, then run 2, rest vs tapping only,
  since its fixed finger order makes finger labels untestable). The test run starts with its own
  baseline and no window ends before the baseline's end + W, so a longer window grades a trial near
  it later. With W_max, a test trial counts only from `first_gradable_offset(W_max)` = W_max − ½ s
  after the baseline's end, where every window length has a prediction by 1 s after its onset.
  Without it every marker counts, which is right for one window length only. On
  finger-tapping-2025 the first trial starts at the baseline's end and the second 10 s later, which
  is why the grid's windows stop at 10 s.
- A split has a `name`, from its runs and groups: `"run-1-to-3"` between runs,
  `"run-1-from-group-4"` within one (`run_number` reads the BIDS run). A subject can have several
  splits in one sweep, such as the development splits run 1 → 3 and 3 → 1.
- `group_onsets` refuses a marker file that isn't the protocol: task markers that don't fill whole
  groups, or a group that repeats one.
- `window_groups` and `leave_one_group_out` give a model tuning itself its folds inside the
  calibration data: leave-one-round-out on Sport2, leave-one-trial-group-out on run 1. A training
  window overlapping the left-out group's span is dropped from that fold. This is deliberate:
  neighbouring windows share 9 of 10 s, so without the drop the inner folds leak and tuning favours
  overfitted hyperparameters.

Why calibration ends W_max early: a session predicts only from the end of what a model trained on +
its W, so no test window overlaps trained samples. With the margin and a step of at most 1 s, every
window length has a prediction by 1 s after the first test trial's onset, so every configuration of
a sweep trains up to one calibration end and is graded on the same trials at every t of the objective
(1–10 s), and a window-length sweep stays a fair comparison. Before onset a longer window can still
have one trial fewer, since its first prediction comes later, so pre-onset times aren't comparable
across window lengths for that one trial. The cost is what the margin
takes from calibration: with W_max = 10 s and D = 5 s, 10 windows, the 5 of the rest before round 4
that ended by its onset and the 5 labelled in the last 5 s of the tap before it. A longer W_max takes
more. `sweep` and `dry_run` refuse splits cut for
another grid (`check_calibration`), and selection refuses configurations graded on different
trials (`check_same_trials`). W_max, the rule and each split's end go to `settings.json`.

**The scoring path** (`batch_scoring.py`): a headless replay is the reference, but it is too slow
for a sweep.

- `held_out_predictions(model, windows)` predicts what a session issues over a recording's windows:
  those in a trial (a session with markers predicts only during trials), or after the trained span
  on a recording the model was trained on. It goes through `Model.predict_proba`, the live model's
  call, one window at a time. `every_window=True` keeps the windows outside trials too, for the
  paper's pre-onset control.
- `score_groups` scores named sets of trial markers with the program's `score_trials`;
  `within_trial=False` scores from −5 s and past each trial, the pre-onset control's rule.
- The sweep predicts on every window and scores with `within_trial=False`, as when its record was
  committed; its replay check compares the predictions in trials, what a session issues. On rest
  vs tap both scorings agree over t = 1–10 s.
- `replay(model, path, setup, folder)` saves the model and replays the recording in a session
  computing the setup's signal. `check_against_session` raises `SessionMismatch` unless the session
  issued exactly the same predictions and its trial curve is exactly the same; any difference at
  all fails.

**Statistics over subjects** (`subject_statistics.py`), with subjects as `n`, since every comparison
is paired within subject:

- `summarize`: the mean, sample SD and t-based 95 % CI. `bootstrap_interval`: the percentile
  bootstrap 95 % CI of the mean, from a seed. It is too narrow with few subjects, so report it next
  to the t-based CI.
- `paired_comparison(first, second, seed)` takes `{subject: score}`, refuses different subjects, and
  gives the differences with both CIs and `wilcoxon_test` (two-sided, signed-rank).
- `against_chance(scores, chance, seed)`: one-sample t and signed-rank tests, two-sided, since
  pre-onset scores can fall below chance.
- `holm(family)`: Holm-adjusted p, with a NaN p refused. The correction is Holm, not FDR, and it is
  applied per family: a family is the set of p-values one claim rests on, such as schemes × models
  against chance, or the model pairs of one scheme, never every test in a run. So each family gets
  its own call, and the caller names what is in it.
- `with_differences` gives named scores, then each one's paired difference from the first.

**Selection** (`selection.py`), pure functions of the stored curves, so it needs no retraining.
A `ConfigurationScore` is one split of a subject under one configuration.

- `selection_objective(curve)`, the program's own (`classify/scoring.py`), is the mean balanced
  accuracy over t = 1–10 s, both included, which is also the balanced accuracy the app shows. A time
  in it without a trial gives NaN, and selection refuses that rather than favour a curve with fewer
  points.
- `development_selection(development, test=())`, the sweep's rule
  ([sweep plan](../../reports/sweep-plan.md#data-policy-choices-never-see-the-reported-test)): per
  label scheme, the configuration of each model with the best mean objective on the development
  splits, and the best across models (`OVERALL`). Each is a `Choice` with its `objective_on_dev`
  and its scores on `test`. A subject's objective is averaged over its splits first, so it counts
  once. The test scores never enter the choice, and a split in both is refused. Given `delays`
  (each configuration's total delay, `total_delay_seconds`: the group delay plus W/2), the
  tie-breaker chooses the smallest delay within `DELAY_MARGIN` (1 pp) of a pool's best; one whose
  delay isn't known can't win on delay. A tie goes to the first configuration of the grid.
  - It is `development_objectives` (each configuration's `Objective`), then `choose`, then
    `with_test_scores`. `objectives_of` computes the objectives from `ScoredObjective` rows, as a
    record's `objectives.csv` holds them, so the test stage can recompute a committed choice.
  - It refuses a configuration that lacks a split another configuration of its scheme has, and one
    scored twice on a split.
- `nested_selection(scores)` gives, per label scheme, model and target subject, the configuration
  with the best mean objective on the *other* subjects, and the target's curves under it. It takes
  one split per subject. No experiment uses it now: it is fair only when the sweep runs once without
  anyone looking, and it gives each subject its own configuration.
- Both refuse configurations that a subject's split has graded on different trials at a time of the
  objective (`check_same_trials`).

**The sweep** (`sweep.py`):

- The label delay D is part of a configuration, in the setup's `WindowSpec`. Training labels a
  window by the class at `e − D`. D is swept like any other setting, and `chosen.csv` and
  `selected.csv` give each chosen configuration's `delay_seconds`. `Configuration.identity` includes
  it, and
  `check_budget` refuses one configuration listed under two ids. The program's window grid depends
  on D (`WindowSpec.first_end` keeps label times half a step off the baseline's end), so a D that
  isn't a whole number of steps from another would move the windows by part of a step, changing the
  features and how much data a prediction has at a given t. `check_window_grids` refuses such a grid.
  The cache cuts once for all the delays on one grid.
- A `Configuration` is a `TrainingSetup` plus an estimator factory and its `parameters`
  (`set_params`), for a label scheme and a model. `inner_grid` holds hyperparameters the model tunes
  itself inside the calibration data (`GridSearchCV`, by `leave_one_group_out`, scored by balanced
  accuracy). They are part of its fitting, so they don't count towards the budget. `values` holds
  the grid's axis values it was made from, for the record; they aren't part of its identity.
- `sweep(splits, configurations, seed=, times_seconds=, replays=, regime=, n_jobs=)` scores each
  configuration once per split and stores the whole t-curve, per set of test trials. It takes the
  grid as data and returns the scores; the launcher applies the selection rule. A subject can have
  several splits, each named once. One job scores all of a subject's splits, so they share its
  processed signals. A model's name holds its split, so two splits' replays never share a file.
- `check_budget` fails a grid in which the models of a scheme have different numbers of
  configurations.
- `SignalCache` (`signal_cache.py`) prepares a subject's run once per baseline rule and set of
  thresholds, processes it once per preset and cuts it once per feature set and set of thresholds,
  for that subject's job only. Thresholds change only which pairs a cut leaves missing, so every
  set of them shares one processed signal. Subjects run in parallel with joblib, with `seed` passed
  to every estimator.
- In every run, `replays` pairs of split and configuration, chosen from `seed`, are replayed in a
  headless session (at least one, or the sweep refuses to run). Any prediction that differs raises
  `SessionMismatch` and fails the run. `SweepResults.replayed` names each as (subject, split,
  configuration).
- `progress=True` prints each subject's job about every 5 % of its configurations, with the time
  so far and an estimate of what is left for that subject, and joblib's line as each subject ends.
  It silences sklearn's warnings about constant features (`SelectKBest` on a pair filled with one
  value, which it ranks last), so the lines stay readable.
- A `Regime` produces the test predictions: `CAUSAL` is the program's own, and another way to
  produce them (zero-phase filtering, random k-fold) is one more `Regime`, with `replayable=False`
  when no session can reproduce it. None of those regimes exists yet.
- `dry_run(splits, configurations, …)` (`sweep_estimate.py`) times the first split under the first
  configuration and estimates the total, counting what the cache reuses: a subject's recordings once,
  its fits once per split. `.text()` is what a launcher prints. It reads one subject and writes
  nothing.

**Grids** (`grid.py`): a sweep's configurations from named axes, the
[sweep plan](../../reports/sweep-plan.md#what-is-tuned)'s.

- A point gives each axis a plain value (`filter`, `low_pass_hz`, `high_pass`, `order`, `method`,
  `common_average`, `cbsi`, `quality`, `window_seconds`, `delay_seconds`, `measures`, `features`,
  `kept`, `spatial_pca`) plus the model's `setting`. `Grid.configuration(model, point)` builds the
  configuration: the preset from the signal axes (the dataset's own when the stages are the same),
  the quality thresholds, the windows, the input and the model. Its id is the first 10 hex digits
  of a hash of the values, so the same point always gets the same id.
  - The common average and CBSI, when `"on"`, come after the filter, in that order.
  - `quality` is `"dataset"` (the setup's thresholds) or a label of `QUALITY`: `"none"` flags no
    pair (SCI below −1 or CV above 10⁹ %), `"sci-0.75-cv-10"` and `"sci-0.8-cv-7.5"`.
  - A feature set is features joined by `+` (`"mean+slope"`) or `"segments-k"`, the k segment
    means (`feature_names`).
  - `spatial_pca` (0, 1 or 2) wraps the factory in `spatial_pca`, fitted on the grid's `rest`
    class (`"rest"`, from the launcher's dataset entry; None: every window), outside any
    `select_best`.
- `Grid.configurations(one_at_a_time=, random_per_model=, seed=)`: for every model, its base point
  and every other value of each axis in turn, then a seeded random sample of its valid joint space
  that fills every model up to the same count. A model's sample is seeded by the seed and its name,
  so adding a model doesn't change another's.
- Points are normalised: values with no effect become None (the cutoffs and order of a detrend-only
  signal), and `kept` at or above the input's number of features becomes `"all"`. A point no stage
  can build is left out: the standard Butterworth is a band-pass, so it needs a high-pass edge. The
  moving average and EMA can turn their high-pass off or replace it with a linear detrend.
- A `ModelSpec` gives a model's factory, its settings by label (the first is its default), the
  feature sets it accepts and its `layout`: the `set_params` names that take the input's features
  per channel or its number of measures, for a model that reads each channel's features as a series.
  Such a model keeps every feature. A `kept` other than `"all"` wraps the factory in `select_best`,
  and each wrapper's estimator is its pipeline's last step, so the settings' names get one
  `pipeline__` before them per wrapper.
- `SPACE`, `BASE` and `MODELS` are the sweep plan's axes, the program's defaults and the eight
  models: LDA, logistic regression, linear SVM, XGBoost, RBF SVM, kNN, the Riemannian tangent space
  with logistic regression (the segment means) and MiniRocket (the 10 segment means).
  `Grid.record()` is what `settings.json` holds of a grid. `group_delay_seconds(preset, context)`
  gives a preset's filter delay at 0.1 Hz, None when a stage's isn't known (a linear detrend; the
  common average and CBSI add none).

**Results** (`results.py`, `paper_numbers.py`), so a paper's numbers are never copied by hand:

- `tree_state(repo_root)` gives the commit and whether anything differs from it, untracked files
  included. Call it before a run, since what the run writes must not count.
- `write_record(folder, results, state, constants, choices=(), exploratory=, group_delays=)`
  writes a record's files to `reports/experiments/data/<record>/` and refuses to overwrite one:
  - `curves.csv`, every split under every configuration. Long format: subject, split, dataset,
    scheme, model, configuration, round (`all`, or a test round's number), t_seconds,
    balanced_accuracy, trials.
  - `objectives.csv`, each split's objective under each configuration, one row each.
  - `chosen.csv`, with `choices`: per scheme and pool (each model, and `overall`), the chosen
    configuration with `objective_on_dev`, `delay_seconds` and `group_delay_seconds`. A development
    record's is the pre-registration of its test.
  - `selected.csv`, when the choices hold test scores: the chosen configurations' test curves, with
    `pool`, `objective_on_dev` and `delay_seconds`. These are the numbers to report.
  - `settings.json` (format `fnirs-analyses/experiment-settings`, version 2): the commit, `dirty`,
    `exploratory` (true for a dirty tree, or when the launcher says so, as for development), the
    dataset, the regime, the seed, the times, the objective, `calibration` (W_max and the end rule),
    the subjects, each split (its name, files and calibration end), the replayed triples, the
    launcher's `constants` and each configuration in full, with its values and group delay.
  - `read_objectives` and `read_chosen` read a record's files back.
- `objectives.csv`, `chosen.csv`, `selected.csv`, `settings.json` and the numbers `.tex` are
  committed. Git ignores `curves.csv`, which grows with the grid (splits × configurations × sets of
  trials × times). A record's
  `settings.json` and its commit are enough to regenerate it: check out that commit and rerun the
  record's command into a new folder, since a record is never overwritten; its `selected.csv` should
  match the committed one. A number or figure that reads `curves.csv` needs that file or that rerun.
- `write_numbers(path, folder, numbers)` writes each `NamedNumber` as a `\newcommand` line of a
  `.tex` file: its name, the CSV and rows it comes from, the column, the statistic (`STATISTICS`) and
  the format. It writes nothing when any number can't come from the data: a missing CSV, no matching
  row, a missing column, a value that isn't finite.
- `group_lines` writes each group's summaries as text.

Figures are experiment-specific, so a launcher's own.

**The trial-averaged signal** (`trial_average.py`):
`trial_average(prepared, signal, classes, tap)` averages a processed signal per class and channel
around onset (−5 … 20 s, at the sample period), for the check of onset alignment and the response
figures. Each trial is interpolated onto one grid of times since onset. NaN means no value: before
the baseline's end, beyond the recording, and for the pairs the run's flags call bad. `n_trials`
gives the trials with a value per class and time.

**Run to run** (`run_to_run.py`) trains on a subject's first run and tests on their second
([results](experiments/run-to-run.md)), composed from the modules above:

- `score_subject(subject, first, second, setup, algorithms, folder, seed, times_seconds)` fits one
  model per algorithm on the whole first run and scores it with `evaluate`, checking the session
  against the scoring path: the mean over t = 1–10 s, and the values at `times_seconds`. It also
  counts the pairs flagged bad in each run. `run_to_run(dataset, setup, algorithms, seed,
  times_seconds)` does this for every subject, with a temporary folder.
- `split_by_quality(results, max_bad_pairs)` groups the subjects: at most that many bad pairs in
  both runs, the others, and everyone. `scores(results, at_seconds)` gives what is summarized, and
  `results_text(results, max_bad_pairs)` writes it all out: the mean, then each time.
- A `data` test reproduces S01's and S05's documented numbers exactly, through these modules.

**Last run held out** (`last_run_held_out.py`) trains on every run of a subject before the last and
tests on the last, per label scheme, preset and algorithm
([classifier results](experiments/classifier-comparison.md),
[preset results](experiments/preset-comparison.md)):

- `score_subject(subject, runs, setups, algorithms, seed, times_seconds, replayed)` gives a
  `HeldOutScore` per combination: the mean over t = 1–10 s, the values at `times_seconds`, the blocks
  right and the median switch delay. A combination in `replayed` is replayed in a session, and any
  prediction that differs fails the run.
- `last_run_held_out(dataset, schemes, presets, algorithms, ...)` does this for every subject with
  two or more runs, on the dataset's signal settings, with a seeded sample replayed.
- `results_text(scores, reference_algorithm, reference_preset, seed)` writes out each subject, the
  summaries, and the paired differences with the Wilcoxon test.

**Sanity run** (`sanity_run.py`), the check before a sweep ([results](experiments/sanity-run.md)):
shrinkage LDA, one configuration per label scheme, through `sweep` with replays, and the
trial-averaged tapping HbO's peak per subject. Its datasets are entries of `DATASETS`, each with
its folder, the runs a subject needs, how its split is cut and the schemes it can test, so a new
dataset is one more entry.

**Live-path check** (`live_path_check.py`), step 6's instrument check
([results](experiments/live-path-check.md)): trains rest (`still`) vs tap on the own recording's
runs 1–4 with the sweep's choice, starts `fnirs_streaming.replay_stream` on run 5 in a subprocess
(tools don't import `fnirs_streaming`), runs the program's headless live path on its streams with
a capture into a dataset under `outputs/live-path-check/`, and replays the capture and the source
headlessly. It compares samples and markers by sample index and predictions by the sample that
completes their window, and times each prediction from its sample's arrival.

**The sweep's launcher** (`sweep_dataset.py`), the [sweep plan](../../reports/sweep-plan.md)'s two
stages on a BIDS dataset:

- `--stage develop` scores every development split under a named grid (`GRIDS`: `default`,
  `one-at-a-time`, `screen`, and `refine`: the screen plus the `REFINE` factorial around each
  model's base point), applies `development_selection` with each configuration's total delay and
  writes a record whose `chosen.csv` is the choice. Development records are exploratory.
  `--stage test` recomputes the choice from the record's own recorded delays.
- `--stage test --development <record>` scores the test splits once, from a clean tree, after the
  development record is committed. It refuses a record of another stage, dataset or grid, a grid
  whose configurations differ from the record's, and a `chosen.csv` that its `objectives.csv`
  doesn't give. It scores every configuration, for the specification curve, and `selected.csv`
  holds the chosen ones.
- `--dry-run` prints `dry_run`'s estimate and writes nothing.
- Before either stage, `check_graded_trials` scores the first subject's splits with the first model
  at its base point under every window length and label delay of the grid
  (`graded_trial_checks`; which trials a configuration grades depends only on its windows), and
  refuses the run unless they grade the same trials. Selection checks this too, but only once every
  configuration is scored. Its scores are thrown away.
- The sweep runs with `progress`. When selection refuses the scores at the end, the launcher still
  writes the record, without a choice and marked exploratory, and then fails, so hours of scores
  aren't lost.
- A `SweepDataset` is one dataset: its folder, schemes, a subject's development and test splits
  from its runs by number, the runs the inclusion rule reads, the subjects the rule must give (a
  guard against data or settings changing without notice) and the rest class spatial PCA fits
  on. finger-tapping-2025 develops on run
  1 → 3 and 3 → 1 of the 16 with three runs, and tests run 1 → 2 of all 22. Sport2 and the own
  recording are placeholders.
- `check_no_leak` refuses a development split that trains on or scores what a test split of its
  subject scores: a whole test run, or the part of a run from its first test trial on.
- `data` tests check that finger-tapping-2025's development splits never read run 2, that the rule
  keeps the six, that every window length and label delay of the screen grid grades the same trials
  on the development splits, and that the default LDA on the test splits gives the run-to-run
  record's 0.748 (the six) and 0.672 (all 22).

## Batch and experiments (removed)

Batch evaluation and the preset comparison were deleted in M13.3 (2026-11-02), as part of
[dataset-owned BIDS experiments](plans/bids-datasets.md), together with the training tools of
the old bundle format. Training returned with model format v2, and experiments with
[`tools/experiments/`](#experiments), whose sweep replaces batch evaluation. The deleted code (`tools/training/`, `tools/batch/`, `tools/experiments/`, their tests and
the M7/M8 validation drives) and this document's description of it are in commit `0ccb1cf`.
[Last run held out](#experiments) reproduces its comparisons' setup.

## Dataset helpers

`tools/datasets/finger_tapping.py` holds what is specific to the
[finger-tapping dataset](datasets/finger-tapping-2025.md): run discovery (`discover_runs`,
`find_run`), the runs' documented exceptions, and the participants' ages from the dataset's
demographics workbook (`read_ages`, which refuses missing or invalid ages).

`LABEL_SCHEMES` (L1–L4, `LabelScheme`, next to `REST_VS_TAPPING`) group the marker names into
classes from coarse to fine, with their chance levels (1 / the classes, since the metric is balanced
accuracy). Sport2 was converted with the same names, so the schemes serve both datasets. "rest" is
the between-trial rest only: the initial and final rests have names of their own.

| Scheme | Classes | Chance |
|---|---|---|
| L1 | rest, tapping | 1/2 |
| L2 | rest, thumb, other | 1/3 |
| L2b | thumb, other | 1/2 |
| L3 | rest, thumb, index_middle, ring_little | 1/4 |
| L4 | index_middle, ring_little | 1/2 |

`tools/datasets/sport2.py` holds Sport2's fixed protocol: five rounds of one tap per finger
(`ROUNDS`, `TAPS_PER_ROUND`), of which three calibrate (`CALIBRATION_ROUNDS`). A *round* is a group of
five taps with the rests after them; the program's scoring keeps its own word, a *block*, for the
stretch one marker starts. finger-tapping-2025's fixed T I M R L order repeats three times per run
(`TAPS_PER_GROUP`).

`tools/datasets/finger_tapping_to_bids.py` converts the
[published SNIRF dataset](datasets/finger-tapping-2025.md) (`SOURCE`) with the program's own
importer into two datasets, because a dataset has one marker map and S25's values mean something
else: `data/bids/finger-tapping-2025` (`TARGET`, S01–S24 with `MARKERS` and the marker baseline)
and `data/bids/finger-tapping-2025-s25` (`TARGET_S25`, S25 with `S25_MARKERS` and the first 20 s
as baseline). It takes under a minute, and needs no steps of its own: unlike Sport2, the datasets
open with the right names and baseline. A target that exists is refused; delete it to convert
again, which also deletes the models trained in it.

- A `_TRIM.snirf` becomes a recording, byte for byte; its `_CC_filtered` twin goes to
  `derivatives/satori/` as `…_desc-ccfiltered_nirs.snirf`.
- The workbook's columns become `participants.tsv`, and the workbook must agree with the folders on
  every subject's run count. The notes, the workbook and S02's event averages stay in `sourcedata/`.
- `dataset_description.json` and the `README.md` take the citation, ethics approvals and exceptions
  from the paper and notes. The paper states no licence for the data, so there is no `License`.
- `trial_type` follows the marker map, but rests sharing a value are named by position (the last 1
  of S02R4–R6 and S20, the first and last 0 of S25). `value` stays raw.

The report lists every original file with its destination. The 2026-11-04 run carried all 142
files. The official validator reported no errors and 1359 + 49 warnings, all for recommended fields
the dataset doesn't have. S01R1's `optodes.tsv` equals the preset in `data/montages/`.

`tools/datasets/sport2_to_bids.py` converts the Sport2 dataset (`SOURCE`, the untouched original
in `data/raw/Sport2FingerTapping`) into `data/bids/sport2` (`TARGET`) with the program's own
importer: each subject's SNIRF with the finger-tapping marker names, then its optode files
(`write_positions`). It
carries over everything else the original supplies (participants, description fields,
`optodes.json`, extra sidecar keys, `acq_time`, `sourcedata/` and the in-folder `.nirs` exports,
which go to `sourcedata/`) and prints a loss report: every original file with its destination,
then every JSON key or TSV column that didn't survive. Runs are numbered from `run-01` per
subject (the original numbers each subject's only run by the subject). The original
`events.tsv` holds one row of zeros, so events are written again from the SNIRF's stim groups.

The 2026-11-02 run carried every file and lost no key or column. The official validator reported
no errors and 705 warnings: recommended fields the dataset doesn't have, and the original
`optodes.json` redefining the x, y and z columns.

`tools/datasets/failed_attempt_own.py` holds the own NIRSport2 recording's
([protocol](../../reports/own-recording-protocol.md)) marker map (`MARKERS`: finger-tapping-2025's
values with 2 the pause between trials, role ignore, and 9 a cued rest trial, role rest) and its
run designs (`DESIGNS`: random and pilot in shuffled rounds that never repeat a cue, fixed
order and resting state listed). `uv run python -m tools.datasets.failed_attempt_own` creates
`data/bids/failed-attempt-own` with `nirsight.json` and `stimulus.json`, each only when absent, so a
hand edit stays; then it prints, for `SEED`, how often each condition follows each other one
over `RUNS` random runs (an empty diagonal), how many of `RATE_SEEDS` seeds from `SEED` give a
balanced session, and the first of them. The Experiment tab draws the same runs from the same seed.

`tools/datasets/eps_finger_tapping_2026.py` holds the second own NIRSport2 dataset, a new subject on
18 November 2026: failed-attempt-own's marker map, with a random run of three cycles of 3 still,
2 thumb and 1 of each other finger (27 trials, about 13 min) and a one-cycle pilot; their
initial and final rests show "INITIAL REST" and "FINAL REST" in place of the cross, and a rest
follows the last trial too (`gap_after_last`). `uv run
python -m tools.datasets.eps_finger_tapping_2026` gives `data/bids/eps-finger-tapping-2026` the marker map and the
baseline-markers rule when its marker map is empty, and `stimulus.json` when absent; then it
prints the same pair table and balance rate. About 1 seed in 10 000 balances a three-run
session; 758 is the first from 1.
