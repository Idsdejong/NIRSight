"""Classification: tasks, windows, features, models, bundles, checks, scoring, the live model,
training and evaluation. Training and live prediction share this code, so their numbers match.

- ``tasks.py``: ``Task`` (named classes of protocol labels) and ``Classes`` (resolved to values).
- ``windows.py``: ``WindowSpec``, the grid of window ends, window bounds, the class at ``e − D``.
- ``features.py``: ``FEATURES``, ``FeatureInput`` and ``extract``.
- ``feature_stream.py``: ``FeatureStream``, raw chunks in, the features of completed windows out.
- ``models.py``: ``MODEL_KINDS``, ``make_model`` and ``fit_model``.
- ``bundle.py``: ``BundleInfo``, ``Bundle``, ``save_bundle`` and ``load_bundle``.
- ``predictions.py``: ``Predictions`` (read-only arrays) and ``PredictionLog`` (append-only).
- ``scoring.py``: per-second and per-block scores, switch delay and behaviour (pure).
- ``checks.py``: the six bundle checks and the channels a model fills in (pure).
- ``live.py``: ``LiveModel``, a bundle predicting on a session's raw chunks.
- ``training.py``: ``TrainingSettings``, ``run_windows`` and ``train_bundle``.

May import: core, processing, analysis. Third-party: scikit-learn, xgboost, joblib; torch only
inside the GRU adapter, imported when a GRU bundle is loaded.

Extension points: FEATURES (features.py) and MODEL_KINDS (models.py).
"""
