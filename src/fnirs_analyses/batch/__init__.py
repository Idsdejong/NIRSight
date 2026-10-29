"""Batch evaluation: candidates trained and replayed over folds of runs, with every output file.

- ``settings.py``: ``Candidate`` (a model kind and its input), ``BatchRun`` (an input file),
  ``BatchSettings``.
- ``runner.py``: ``run_batch``, the folds × candidates × seeds loop and the output folder.
- ``tables.py``: the rows of ``features``, ``folds.csv``, ``predictions.csv`` and ``results.csv``.
- ``summary.py``: ``summary.md`` from the results.

The batch knows no dataset: the launcher turns a dataset's runs and label schemes into
``BatchRun``s and tasks. A test run is replayed through the live model, so a batch's predictions
equal the app's for the same file and bundle.

May import: everything below it (core, formats, processing, analysis, classify). Extension points
live in ``classify``: ``EVALUATIONS``, ``MODEL_KINDS`` and ``FEATURES``; a candidate names them.
"""
