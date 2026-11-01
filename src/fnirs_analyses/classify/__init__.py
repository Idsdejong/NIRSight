"""Runtime classification: tasks, windows, features, bundles, checks, scoring and live inference.

Training and evaluation tools reuse this code, so their numbers match live prediction.

- ``tasks.py``: ``Task`` (named classes of protocol labels) and ``Classes`` (resolved to values).
- ``windows.py``: ``WindowSpec``, the grid of window ends, window bounds, the class at ``e − D``.
- ``features.py``: ``FEATURES``, ``FeatureInput`` and ``extract``.
- ``feature_stream.py``: ``FeatureStream``, raw chunks in, the features of completed windows out.
- ``models.py``: supported ``MODEL_KINDS`` identifiers and the ``Classifier`` inference contract.
- ``bundle.py``: ``BundleInfo``, ``Bundle``, ``save_bundle`` and ``load_bundle``.
- ``predictions.py``: ``Predictions`` (read-only arrays) and ``PredictionLog`` (append-only).
- ``scoring.py``: per-second and per-block scores, switch delay and behaviour (pure).
- ``checks.py``: the six bundle checks and the channels a model fills in (pure).
- ``live.py``: ``LiveModel``, a bundle predicting on a session's raw chunks.

May import: core, processing, analysis. Third-party: scikit-learn, xgboost, joblib; torch only
inside the GRU adapter, imported when a GRU bundle is loaded.

Extension point: FEATURES (features.py). Model factories, fitting and prepared runs live in
tools/training/; folds and evaluation orchestration live in tools/batch/. This package never
imports them. Add a model's supported identifier here alongside its factory in tools.
"""

from __future__ import annotations
