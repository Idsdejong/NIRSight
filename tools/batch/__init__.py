"""Batch evaluation: candidates trained and replayed over folds of runs, with every output file.

- ``settings.py``: ``Candidate`` (a model kind and its input), ``BatchRun`` (an input file),
  ``BatchSettings``.
- ``runner.py``: ``run_batch``, the folds × candidates × seeds loop and the output folder.
- ``tables.py``: the rows of ``features``, ``folds.csv``, ``predictions.csv`` and ``results.csv``.
- ``summary.py``: ``summary.md`` from the results.
- ``evaluation.py``: folds, evaluation schemes, replay through LiveModel and score reports.
- ``batch_run.py``: dataset-specific launcher with editable constants.

The batch knows no dataset: the launcher turns a dataset's runs and label schemes into
``BatchRun``s and tasks. A test run is replayed through the live model, so a batch's predictions
equal the app's for the same file and bundle.

May import: runtime algorithms and tools.training; dataset helpers only in the launcher.
Extension points: ``EVALUATIONS`` here, factories in tools.training.models and runtime
``FEATURES`` in fnirs_analyses.classify.features; a candidate names them.
"""

from __future__ import annotations
