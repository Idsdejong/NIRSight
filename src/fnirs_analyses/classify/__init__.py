"""Runtime classification: models, windows, features, checks, scoring and live inference.

Training code, when it returns, reuses this code, so its numbers match live prediction.

- ``model.py``: ``Classes``, ``ModelInfo`` with its training data (``RecordingRef``,
  ``TrainedRecording``), ``Model``, ``save_model`` and ``load_model``.
- ``windows.py``: ``WindowSpec``, the grid of window ends, window bounds, the training label at
  ``e − D`` and the marker in force at a time.
- ``features.py``: ``FEATURES``, ``FeatureInput`` and ``extract``.
- ``feature_stream.py``: ``WindowCutter``, a tap's rows in, the features of completed windows out.
- ``predictions.py``: ``Predictions`` (read-only arrays) and ``PredictionLog`` (append-only).
- ``scoring.py``: trial-locked scores from the onset, the objective, per-block scores, switch
  delay and behaviour (pure).
- ``checks.py``: the seven model checks and the channels a model fills in (pure).
- ``live.py``: ``LiveModel``, a model predicting on the rows of the session's tap it reads.
- ``steps.py``, ``minirocket.py``, ``riemann.py``: the estimator steps the program ships
  (``SpatialPCA``, ``MiniRocket``, ``TangentSpaceFeatures``), so a model that uses them loads.

May import: core, processing, analysis. Third-party: scikit-learn, joblib; pyriemann only in
``riemann.py``, when it is used (the ``riemann`` extra).

Extension point: FEATURES (features.py). A model's ``algorithm`` is informational: there is no
list of supported kinds, and any fitted estimator with ``predict_proba`` loads.
"""

from __future__ import annotations
