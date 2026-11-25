# Development tools

Run these modules from the repository root after `uv sync --locked`. This installs the default
`dev` dependency group, which includes the `tools` group (workbook support via `openpyxl`). For
tools without test/lint dependencies, use `uv sync --locked --no-dev --group tools`.

| Directory | Responsibility |
|---|---|
| `datasets/` | Dataset discovery, exceptions, demographics, the label schemes, each dataset's fixed protocol, the conversions to BIDS, the position presets, and the own NIRSport2 dataset with its run designs (`failed_attempt_own`) |
| `turbosatori/` | Export and acquisition audits, the `.ntc` and GLM export readers and the GLM comparison; numerical compatibility code stays in `src/` |
| `training/` | Models fitted on dataset recordings and tested in a headless session; see [training and evaluation](../docs/development/tools.md#training-and-evaluation) |
| `experiments/` | Questions answered with `training/`; see [experiments](../docs/development/tools.md#experiments) |
| `figures/` | The paper's figures (F2, and the sweep's F4 through `rq4_figure`), T2 and the curve macros from the committed records, checked against the records' numbers: `uv run python -m tools.figures.make_figures` writes `reports/figures/` and `reports/tables/t2-regimes.tex` |
| `diagnostics/` | UI rendering and measurements |

The batch tools and the earlier experiment tools were removed in M13.3, and `experiments/` now
holds what replaces them; see
[development tools](../docs/development/tools.md#batch-and-experiments-removed).

Edit the launchers' `# EDIT THESE CONSTANTS` blocks before a run. Use module invocation (`-m`)
so imports resolve from the checkout without modifying `PYTHONPATH`. Inputs and output paths
resolve relative to the repository, not the shell's working directory.

The program wheel excludes this package. Tools import shared code from `fnirs_analyses`; program
modules never import tools. Tool tests live in `tests/tools/`; shared test fixtures live in
`tests/conftest.py`.

## Training and evaluation

Each trainer saves its model in the models folder of the dataset it trained on
(`derivatives/nirsight/models/<NAME>.json` and `.joblib`) and refuses a taken name; the evaluators
replay a recording at max speed through the program with the dataset's `nirsight.json` settings
and print the checks and the scores. The classes are rest vs tapping. S25 is never used.

| Command (`uv run python -m …`) | Constants | Output |
|---|---|---|
| `tools.training.train_finger_tapping` | `data/bids/finger-tapping-2025`, `sub-01` run-01, the whole run, SVM, `s01r1-svm` | The model in the dataset; windows per class and the trained span on the console |
| `tools.training.evaluate_finger_tapping` | The same dataset, `sub-01` run-02, `s01r1-svm` | The checks and the scores on the console |
| `tools.training.train_sport2` | `data/bids/sport2`, `sub-Sub12` run-01, window ends up to 250 s, XGBoost, `sub12-250s-xgboost` | The model in the dataset; windows per class and the trained span on the console |
| `tools.training.evaluate_sport2` | The same dataset and run, `sub12-250s-xgboost`: scored after the trained span only | The checks and the scores on the console |
| `tools.training.train_failed_attempt_own` | `data/bids/failed-attempt-own`, `sub-01` run-02, the whole run, the sweep's choice (Sweep preset, W = 4 s, logistic regression) with balanced class weights, rest = the cued rest `still` (`CLASSES`; `ANY_REST_VS_TAPPING` adds the rests between trials), `s01r2-sweep-lr-balanced` | The model in the dataset; windows per class and the trained span on the console |
| `tools.training.train_eps_finger_tapping_2026` | `data/bids/eps-finger-tapping-2026`, `sub-01` runs 1–5, the sweep's choice with balanced class weights, rest = `still` and the last 10 s of each rest after a still (`LATE_REST_SECONDS`, added in memory as `late rest`), `sara-r1-5-still-latest-vs-tap-lr` | The model in the dataset; late rests per run, windows per class and the trained spans on the console |

## Experiments

`run_to_run_finger_tapping` prints its results and writes nothing; its models stay in a temporary
folder, so they don't join the dataset's model list. Its results are recorded in
[`docs/development/experiments/`](../docs/development/experiments/). A paper experiment writes its
record to `reports/experiments/data/<record>/` ([how a record works](../reports/experiments/README.md)):
`objectives.csv`, `chosen.csv`, `selected.csv` and `settings.json` are committed, and git ignores
`curves.csv`, which rerunning the record's command at its commit regenerates.

The shared modules have no commands of their own; launchers call them. See
[experiments](../docs/development/tools.md#experiments).

| Module | Responsibility |
|---|---|
| `subjects.py` | Each dataset's subjects and runs, and the inclusion rule from the baseline flags |
| `splits.py` | What each subject trains and is tested on, from the markers: between runs, or within a run by groups of trials |
| `batch_scoring.py` | Predictions on cut windows, the program's scoring of them, and the exact check against a session |
| `sweep.py`, `signal_cache.py`, `sweep_estimate.py` | Every configuration scored once per split, a subject's splits in one job with its processed signals cached, a seeded sample replayed in a session, and a dry run that estimates the time |
| `grid.py` | A sweep's configurations from named axes: one factor at a time and a seeded sample, with the same budget per model |
| `selection.py` | Development selection (the best mean on development splits, per model and overall, with the test scores attached after), and nested leave-one-subject-out selection |
| `sweep_dataset.py` | The sweep's launcher: a dataset's development or test stage under a named grid, into a record |
| `subject_statistics.py` | Statistics over subjects: CIs, paired differences, Wilcoxon, Holm per family, tests against chance |
| `trial_average.py` | The processed signal averaged per class and channel around onset |
| `last_run_held_out.py` | Each subject's models trained on the runs before the last and tested on the last, per label scheme, preset and algorithm |
| `results.py` | A record's files: long-format CSVs, the objectives, the choice and the reported curves, and `settings.json` with the commit and whether the tree was dirty; an experiment's numbers as text |
| `paper_numbers.py` | Named numbers from a record's CSVs as `\newcommand` lines of a `.tex` file |

| Command (`uv run python -m …`) | Constants | Output |
|---|---|---|
| `tools.experiments.run_to_run_finger_tapping` | `data/bids/finger-tapping-2025`, at most 2 bad pairs, LDA, SVM and XGBoost, seed 0 | Each subject's trial-locked balanced accuracy on run 2 (its mean over t = 1–10 s and its values at t = 3, 6 and 10 s) and each group's mean, SD and 95 % CI on the console |
| `tools.experiments.sweep_dataset --dataset finger-tapping-2025 --stage develop --grid screen --out <record>` | The dataset's entry in `DATASETS` (develop on run 1 → 3 and 3 → 1, test run 1 → 2), the grid from `GRIDS`, seed 0, 5 replays, 4 jobs | The record's files; the choice and the best configurations on the console. `--stage test --development <record>` scores the test once; `--dry-run` only estimates the time |
| `tools.experiments.last_run_held_out_finger_tapping` | `data/bids/finger-tapping-2025`, rest vs tapping and which finger, Reference and TS-inspired, LDA, SVM, logistic regression and XGBoost, seed 0 | Each subject's trial-locked balanced accuracy on their last run, the summaries and the paired differences on the console |

## Audits and reviews

These preserve the reusable scripts previously stored beside ignored artifacts. They do not run
on import. Their inputs remain local; generated reports and images remain under `outputs/`.

| Command (`uv run python -m …`) | Required local inputs | New output |
|---|---|---|
| `tools.turbosatori.verify_exports` | Published S01/S03 inputs and the complete `data/raw/ts-exports` collection documented in the TS report | `outputs/turbosatori/export-audit/` |
| `tools.turbosatori.compare_glm` | The Sport2 `none` and `default` exports in `data/raw/comparison-data` | The Response GLM against TS's GLM results and AR orders, on the console |
| `tools.datasets.export_montages` | `data/bids/finger-tapping-2025` and `data/bids/sport2` | The position presets `data/montages/<name>_optodes.tsv` and `_coordsystem.json` |
| `tools.datasets.finger_tapping_to_bids` | The published SNIRF dataset in `data/raw/FingerTappingDataset_Published2025` | `data/bids/finger-tapping-2025/` (S01–S24), `data/bids/finger-tapping-2025-s25/` (S25) and a report on the console; validated when `bids-validator-deno` is installed |
| `tools.datasets.sport2_to_bids` | The original Sport2 dataset in `data/raw/Sport2FingerTapping` | `data/bids/sport2/` and a loss report on the console; validated when `bids-validator-deno` is installed |
| `tools.datasets.balanced_order_search` | Design `balanced` in `data/bids/eps-finger-tapping-2026/stimulus.json` (read only), runs 1–5; `--recorded` reads sub-01's `events.tsv` | `--stills N --seed S`: the design's JSON, run table and balance tables with the late rests in the rest class; `--search`: per number of stills (10–18), the seed of 200 000 with the smallest Δ_rest that the app calls balanced, with \|Δ_thumb\| ≤ 3 pp and mean positions in 0.45–0.55; on the console, nothing written |
| `tools.diagnostics.render_review` | S01R2 and the finger-tapping marker map; optional `QT_SCALE_FACTOR` | `outputs/diagnostics/theme-review/scale-<scale>/` |
| `tools.diagnostics.colour_spacing_review` | Same as theme review; optionally the original theme screenshot for comparison | `outputs/diagnostics/colour-spacing-review/` |

The reviews render the app without a model.
Existing reports in the original output folders remain historical evidence; new reports use the
folders above.

One-time data repair scripts in `outputs/sport2-trigger-import/` remain with their original
backups and hash manifests. They modify acquisition files and are not general audit tools.
Documentation-migration scratch scripts and dependency caches are also not maintained tools.
The standalone SNIRF-to-NIRS converter remains a supported headless utility at
`src/scripts/snirf-nirs.py`; streaming utilities retain their existing locations and entry
points.
