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
   markers and its dataset's marker map, and the quality flags frozen with the dataset's
   thresholds. `session/preparation.py` holds these steps; the session calls the same functions,
   and a test checks that a prepared run equals a session that received every sample.
2. **Process** (`session.preparation.process_run`, a `ViewPipeline`): one push through the preset.
   It is the expensive step, and depends only on the prepared run, the preset and the processing
   rate.
3. **Cut and label** (`cut_windows`, then `label_windows`): the model's tap cut by the live model's
   `WindowCutter`, the pairs flagged bad set to NaN (the estimator's imputer fills them), and the
   class of each end at `e − D` (`expected_classes`).

A `TrainingSetup` is the same for every recording: the classes, the preset, the baseline rule,
the processing sample rate, the windows and the model input (tap, measures, features), for
example `measures=("hbo",), features=("mean", "minimum", "mean_last_third")`.
`TrainingSetup.from_dataset` reads the first three of the signal settings from a dataset's
`nirsight.json`. Per dataset come only its marker map and its quality thresholds.

- `recording_windows(path, setup)` gives every window, doing the three steps;
  `training_windows(path, setup, until)`
  keeps the windows with a class whose end is at most `until` (None: the whole run).
- `fit(windows, setup, name, algorithm, factory, seed)` (or `train` from `TrainingItem`s) fits
  `factory(seed)` and records, per recording, the span its windows cover: from the first
  window's start (first end − W) to the last end. The recordings need the same model input and
  wavelengths, and rates within 1 %; every class needs a window.
- `shrinkage_lda` (LDA with Ledoit–Wolf shrinkage), `svm` (a linear SVC with Platt scaling over
  5 folds) and `xgboost` (200 trees of depth 3, one thread) are
  `SimpleImputer → StandardScaler → model`. An XGBoost model loads only with the xgboost version
  it was saved with.
- `select_best(factory, count)` gives a factory whose estimator reads only the `count` features
  with the highest ANOVA F (`SimpleImputer → SelectKBest → the estimator of factory`). The
  selection is fitted with the model, so it sees the training windows alone. The model's input
  still names every channel, so a session needs them all.
- `save_in_datasets` saves the model in `derivatives/nirsight/models/` of every dataset it was
  trained on, so each dataset's app finds it. It checks that the name is free in all of them
  before writing any.

`evaluation.py` tests a model the way the app runs it: `evaluate(recording, model)` opens the
recording with `open_session` and its dataset's settings, replays it at max speed with the model
loaded, and returns the model's status once every sample is processed. `settings=` replaces the
dataset's: the model classifies the session's signal, so a model trained on another preset is
tested on that preset only when the settings say so (else the Preset check warns). `report` prints the
checks, the pairs filled from training, the first prediction, the per-second balanced accuracy
against chance with the recall and confusion matrix, and the blocks with the median switch
delay. On a recording the model was trained on, the session predicts and scores only after the
trained span ([model files](../program/formats.md#model)), so the scores are of held-out time.
The span ends at the last window with a class, so a model trained on a whole run may still
predict an unlabelled tail of it (a final rest), unscored; it is blocked only when no window
fits after the span.

The tests check that on a recording not trained on, the session's probabilities equal
`predict_proba` of the training features at the same ends.

The launchers and their constants are listed in the [tools README](../../tools/README.md).

## Experiments

`tools/experiments/` answers a question with `tools/training/`: a library without dataset words,
and a launcher holding the dataset, its classes and the constants.

`run_to_run.py` trains on a subject's first run and tests on their second
([results](experiments/run-to-run.md)):

- `first_two_runs(dataset)` gives each subject's two lowest-numbered runs; a subject with one run
  is left out.
- `score_subject(subject, first, second, setup, algorithms, folder, seed)` fits one model per
  algorithm on the whole first run, saves it in `folder` and scores it with `evaluate`. It also
  counts the pairs flagged bad in each run. `run_to_run(dataset, setup, algorithms, seed)` does this
  for every subject, with a temporary folder.
- `split_by_quality(results, max_bad_pairs)` groups the subjects: at most that many bad pairs in
  both runs, the others, and everyone.
- `summarize(values)` gives the mean, the sample SD and the t-based 95 % confidence interval of the
  mean. `scores(results)` gives what is summarized: each algorithm's accuracies, then the paired
  differences of the others from the first. `results_text` writes it all out.

## Batch and experiments (removed)

Batch evaluation and the preset comparison were deleted in M13.3 (2026-11-02), as part of
[dataset-owned BIDS experiments](plans/bids-datasets.md), together with the training tools of
the old bundle format. Training returned with model format v2, and experiments with
[`tools/experiments/`](#experiments); batch has not. The deleted code (`tools/training/`, `tools/batch/`, `tools/experiments/`, their tests and
the M7/M8 validation drives) and this document's description of it are in commit `0ccb1cf`. The
results it produced stay in [classifier comparison](experiments/classifier-comparison.md),
[preset comparison](experiments/preset-comparison.md) and the
[reference run](experiments/reference-run.md).

## Dataset helpers

`tools/datasets/finger_tapping.py` holds what is specific to the
[finger-tapping dataset](datasets/finger-tapping-2025.md): run discovery (`discover_runs`,
`find_run`), the runs' documented exceptions, and the participants' ages from the dataset's
demographics workbook (`read_ages`, which refuses missing or invalid ages).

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
