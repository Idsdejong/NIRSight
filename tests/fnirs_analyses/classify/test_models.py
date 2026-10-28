"""Tests for classify/models.py: every kind separates clusters, imputes NaN and is seeded."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.models import MODEL_KINDS, fit_model, make_model

N_PER_CLASS = 40
N_FEATURES = 6


def clusters(rng: np.random.Generator, n_classes: int = 2) -> tuple[np.ndarray, np.ndarray]:
    centres = 3.0 * np.eye(n_classes, N_FEATURES)
    features = np.vstack(
        [centre + rng.standard_normal((N_PER_CLASS, N_FEATURES)) for centre in centres]
    )
    classes = np.repeat(np.arange(n_classes), N_PER_CLASS)
    return features, classes


@pytest.mark.parametrize("kind", MODEL_KINDS)
def test_each_kind_separates_clusters(kind: str, rng: np.random.Generator) -> None:
    features, classes = clusters(rng)

    model = fit_model(kind, features, classes, 2, seed=0)
    probabilities = model.predict_proba(features)

    assert probabilities.shape == (2 * N_PER_CLASS, 2)
    np.testing.assert_allclose(probabilities.sum(axis=1), 1.0)
    assert np.mean(probabilities.argmax(axis=1) == classes) >= 0.95


@pytest.mark.parametrize("kind", MODEL_KINDS)
def test_nan_features_are_imputed(kind: str, rng: np.random.Generator) -> None:
    features, classes = clusters(rng)
    features[rng.random(features.shape) < 0.1] = np.nan
    features[:, 5] = np.nan

    model = fit_model(kind, features, classes, 2, seed=0)
    probabilities = model.predict_proba(features)

    assert np.all(np.isfinite(probabilities))


@pytest.mark.parametrize("kind", MODEL_KINDS)
def test_the_same_seed_gives_the_same_model(kind: str, rng: np.random.Generator) -> None:
    features, classes = clusters(rng)

    first = fit_model(kind, features, classes, 2, seed=3).predict_proba(features)
    second = fit_model(kind, features, classes, 2, seed=3).predict_proba(features)

    np.testing.assert_array_equal(first, second)


@pytest.mark.parametrize("kind", MODEL_KINDS)
def test_three_classes(kind: str, rng: np.random.Generator) -> None:
    features, classes = clusters(rng, n_classes=3)

    probabilities = fit_model(kind, features, classes, 3, seed=0).predict_proba(features)

    assert probabilities.shape == (3 * N_PER_CLASS, 3)
    assert np.mean(probabilities.argmax(axis=1) == classes) >= 0.9


def test_a_missing_class_is_refused(rng: np.random.Generator) -> None:
    features, classes = clusters(rng)

    with pytest.raises(ValueError, match="Class 2 has no training windows"):
        fit_model("lda", features, classes, 3, seed=0)


def test_class_indices_out_of_range_are_refused(rng: np.random.Generator) -> None:
    features, classes = clusters(rng)

    with pytest.raises(ValueError, match=r"\[0, 2\)"):
        fit_model("lda", features, classes - 1, 2, seed=0)


def test_an_unknown_kind_is_refused() -> None:
    with pytest.raises(ValueError, match="use one of lda, svm, logreg, xgboost"):
        make_model("forest", 0)
