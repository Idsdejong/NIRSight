"""Classification: tasks, windows, features, models, bundles, checks, scoring, the live model,
training and evaluation. Training and live prediction share this code, so their numbers match.

May import: core, processing, analysis. Third-party: scikit-learn, xgboost, joblib; torch only
inside the GRU adapter, imported when a GRU bundle is loaded.

Extension points: FEATURES (features.py) and MODEL_KINDS (models.py).
"""
