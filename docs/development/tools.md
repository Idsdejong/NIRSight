# Training and batch tools

Training, batch runs and experiment launchers live in `tools/` under the accepted
[repository boundary](../program/decisions.md#repository-separation-2026-10-30). Run them as
modules from the checkout root after `uv sync --locked` (default `dev` includes the `tools`
dependency group). For tooling without test/lint packages, use
`uv sync --locked --no-dev --group tools`. The program wheel excludes tools and workbook support.
See the [code migration record](plans/code-separation.md) and
[audit/review command inventory](../../tools/README.md#audits-and-reviews).

Run commands from the repository root after [setup](../program/setup.md). These workflows
use the [finger-tapping dataset](datasets/finger-tapping-2025.md). Shared processing and
inference follow the [program specification](../program/specification.md); references to
causality rule 1 below refer to that specification. `leave_one_run_out`, the GRU, GLM
features and the TS prediction importer/comparison remain future work (M11/M12).

## Train a bundle

To train a classifier bundle, edit the constants at the top of
`tools/training/train_bundle.py` (`FILES`, `SCHEME`, `MODEL_KIND`, `BASELINE`, `WINDOW`,
`OUTPUT`) and run it. By default it trains LDA rest vs tapping on S01R1 and saves it to
`bundles/s01r1_lda_rest_vs_tapping/` (git-ignored). The accuracy it prints is in-sample, not a
test score.

```powershell
uv run python -m tools.training.train_bundle
```

## Run a classifier comparison

To compare classifiers, edit the constants at the top of `tools/batch/batch_run.py`
(`SUBJECTS`, `SCHEMES`, `CANDIDATES`, `REFERENCE`, `BASELINE`, `WINDOW`, `SEEDS`, `NAME`) and run
it. By default it compares LDA, the linear SVM, logistic regression and XGBoost on S01–S03 for
both label schemes: per subject it trains on the earlier runs and tests on the last, replaying it
through the live model, so the numbers are the ones the app shows for that file and bundle. It
prints a line per result and writes `outputs/analyses/<time>_<name>/` (git-ignored): the settings
with input hashes, features, folds, predictions, results, the bundles and `summary.md` (mean ± SD
per model and paired differences against the SVM). Set `SUBJECTS = None` for every subject.
Both batch launchers read ages from the published dataset's `SubjectDemographics.xlsx` and
refuse missing or invalid ages; the values are saved per input in `settings.json`.

```powershell
uv run python -m tools.batch.batch_run
```

## Compare presets

For the M10.4 comparison of `REFERENCE` and `TS_INSPIRED`, run:

```powershell
uv run python -m tools.experiments.compare_presets
```

This uses `data/NIRS-FingerTappingDataset_Published2025`, S01–S24, both label schemes and all
four model kinds. S15 and S23 have only one run and no held-out fold; S25 is excluded. It writes
the batch artifacts plus `summary-<model>.md` with paired preset differences within each model,
and `demographics.txt` with the workbook hash. When loading a saved model into a Session, also
set the participant age from the workbook: the bundle does not store this session setting.

## Training, evaluation and batch

- **Prepared runs** (`tools/training/runs.py`): `prepare_run(recording, protocol, rule, thresholds,
  participant_age_years=, processing_sample_rate_hz=)` puts a run on the session axis (seconds since
  its first sample, triggers moved with it), resolves its baseline from its own triggers (a run
  whose baseline can't be resolved is an error naming it) and freezes its baseline flags as a
  session does. The age and the processing sample rate go to the pipeline, as the session settings
  do; a bundle stores neither. Training and evaluation both start from a `PreparedRun`.
- **Training** processes each training run in one chunk through the causal pipeline (identical to
  live by rule 1), cuts windows on the grid, extracts features and fits. Everything learned
  (scaling, imputation, selection) is fit on training runs only.
  - `tools/training/training.py`, in steps that batch reuses: `run_features(run, preset, window,
    feature_input)` (no task needed), `with_classes(features, run, classes, D)`, and
    `fit_bundle(windows, classes, feature_input, settings, sfreq=, wavelengths_nm=,
    protocol_name=, …)`. `run_windows(recording, protocol, classes, settings, feature_input)` and
    `train_bundle(recordings, protocol, settings)` chain them. `TrainingSettings` holds the name,
    task, model kind, preset, baseline rule, windows, tap, measures (`hbo`, `hbr`), features
    (`mean`, `slope`), quality thresholds and seed.
  - **Bad pairs are masked per run:** the run's own baseline flags make the features of its bad
    pairs NaN before fitting, as live does; the imputer fills them.
  - The model reads the tap's channels of the chosen measures, in tap order, from the first run
    (`model_input`). All runs need the same channels and wavelengths, and rates within 1 % of the
    first (`check_alike`).
  - Training metrics: `windows`, `windows ⟨class⟩` per class, and `training balanced accuracy`
    (in-sample, never a test score). `bundle.json` also keeps each file's SHA-256 and the git
    commit (`core/provenance.py`).
  - Launcher `train_bundle.py`: constants for the files, scheme, model kind, preset, baseline,
    windows, seed, the participant's age and the processing sample rate, and output folder; it
    refuses to overwrite a bundle unless `OVERWRITE`. `train_bundle(..., participant_age_years=,
    processing_sample_rate_hz=)` trains on one participant's runs.
- **Evaluation** (`tools/batch/evaluation.py`):
  - A `Fold` names its group (a subject), a unique name, its training runs and its test run.
    `EVALUATIONS` maps a scheme to a function from groups (group → run names in recording order)
    to folds; a scheme is one function and one entry.
  - `last_run_held_out` (primary): per group, train on every earlier run, test on the last; a group
    with one run gives no fold (S15, S23). `leave_one_run_out` (secondary, M11.2) also trains on
    runs recorded after the test run.
  - `replay(bundle, run)`: the bundle checks against the run (a failure raises `ValueError`
    "Model blocked on S03R2: …"), then a `LiveModel` with the run's bad pairs filled in, pushed the
    whole run in one chunk. It is the session's code path, so batch numbers equal what the app
    shows for the same file and bundle; a test proves it exactly, with a filled-in pair.
  - `run_scores(predictions, classes, triggers, D)` → `RunScores`: predictions and scored seconds,
    accuracy, balanced accuracy, chance, recall per class, the confusion matrix, blocks right of
    completed, median switch delay, switches per minute, the uncertain share and the smallest
    label margin.
  - Tuning, if any, uses nested run-level validation, never the reported test results: inner
    folds over a fold's training runs are a function of `Fold.train`.
- **Against TS's SVM:** TS predicts per trial, so comparison uses block-level scores on the same
  trials. TS's predictions are typed into `ts_predictions.csv` (subject, run, trial onset,
  predicted label); there is no TS importer.
- **Batch** (`tools/batch/`, no dataset knowledge: the launcher passes the runs and tasks):
  - `Candidate(name, model_kind, preset=REFERENCE, tap="filtered", measures, features)`: a model
    and its input, so one batch can compare model kinds, presets (M10), feature sets (M12) and the
    GRU (M11). Candidates with the same input share their features.
  - `BatchRun(group, name, path, notes, participant_age_years=None)`: an input file; a group's
    runs are listed in recording order.
  - `BatchSettings(name, protocol, tasks, candidates, evaluation="last_run_held_out",
    reference="svm", baseline_rule, window, thresholds, seeds=(0,), write_features=True,
    processing_sample_rate_hz=None)`.
  - `run_batch(settings, runs, output_root, repo_root=, now=, on_result=)`: each run is read and
    prepared once (named after its `BatchRun`, not its file), and its features computed once per
    model input. A run whose baseline can't be resolved, or whose channels, wavelengths or rate
    differ from the first usable run's, is left out and listed. For each task × fold × candidate ×
    seed it fits a bundle on the training windows, saves it, replays the test run and scores it.
    An error in one fold (a blocked model, a class without training windows) becomes a results
    row with its text; the batch goes on. The same inputs give byte-identical tables.
  - Launcher `batch_run.py`: constants for the subjects, schemes, candidates, reference, evaluation,
    baseline, windows, seeds, the processing sample rate, and output; ages are read from the
    dataset's demographics workbook. It
    prints a line per result (`S03 · rest vs tapping · lda: bal. acc 0.57 (chance 0.50, 305 s) · 19
    of 31 blocks`) and the folder.
  - Launcher `compare_presets.py`: the M10.4 comparison, both presets for each of LDA, SVM,
    logistic regression and XGBoost, both label schemes, S01–S24, seed 0. Same baseline, window,
    features and quality handling as `batch_run.py`; age from the workbook, source rate used.
    `summary-<model>.md` compares presets within that model, using the existing summary writer;
    `demographics.txt` records the workbook's path and SHA-256. No GUI or LSL is required.
- **Batch outputs** in `outputs/analyses/<YYYY-MM-DD_HH-MM-SS>_<name>/` (UTC; git-ignored). A
  window is `<run>#<k>`, `k` its index on the run's grid; empty cells are missing, NaN or
  infinite numbers.

| File | Contents |
|---|---|
| `settings.json` | Format `fnirs-analyses/batch` v2: the settings (protocol, tasks, candidates with their full presets and features file, evaluation, reference, baseline rule, windows, thresholds, seeds, the processing sample rate), the inputs (group, name, file, SHA-256, notes, participant age, why left out), the folds, the groups without a fold and why, Python and package versions, git commit and dirty flag, start and finish times |
| `features/<candidate>.csv` | Once per distinct model input, for every run in a fold: `window_id, group, run, end_seconds, label` (the raw value at `e − D`), `class(<task>)` per task, then the features |
| `folds.csv` | `task, fold, role, window_id`: the training windows a model is fitted on (those with a class) and every test window |
| `predictions.csv` | `candidate, task, evaluation, seed, group, fold, run, window_id`, then `end_seconds, predicted` and `P(<class>)` for every class of any task (as a recording's predictions.csv starts), then `expected` |
| `results.csv` | One row per candidate × task × fold × seed: the keys, `test_run, train_runs, n_train_windows`, the `RunScores` (recall as `recall(<class>)`, the confusion as JSON) and `error` |
| `summary.md` | Per task: per candidate the mean ± SD over groups of each metric, with chance; paired differences against the reference candidate; errors |
| `models/<candidate>_<task>/<fold>[_seed<k>]/` | The bundles; any one loads in the app |

- **Summary** (`tools/batch/summary.py`, `summarize(folder)` regenerates it from `results.csv` and
  `settings.json`):
  - Seeds are averaged per group first; failed results are listed, not scored; empty values are
    left out of every mean.
  - Per task and candidate: groups, then mean ± SD (sample SD) of balanced accuracy, accuracy,
    share of blocks right, median switch delay, switches per minute and scored seconds; chance in
    the heading.
  - Paired against the reference (the linear SVM by default), for balanced accuracy and the share
    of blocks right: mean ± SD of the per-group differences over the groups both have, how many
    groups are better, equal or worse, a two-sided Wilcoxon signed-rank p (exploratory, not
    corrected; none below 6 groups), and the per-group table.
  - `METRICS` lists the metrics: one entry per metric. TS's per-trial predictions (M11.2) join as
    a candidate with block metrics only.
