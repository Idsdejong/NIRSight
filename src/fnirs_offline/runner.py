"""End-to-end orchestration for EDA, training, and S25 evaluation."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .config import DATA_ROOT, S25_SUBJECT_ID, TARGET_SFREQ
from .evaluation import ExperimentResult, FoldResult, comparison_table, evaluate_predictions
from .features import extract_temporal_features, feature_names
from .loading import discover_runs, load_run, load_subject_epochs
from .preprocessing import check_signal_quality, epochs_to_array
from .splitting import create_cv_splits, get_s25_test_data

ModelName = Literal["svm", "xgboost", "gru-d"]
MODEL_NAMES: tuple[ModelName, ...] = ("svm", "xgboost", "gru-d")


@dataclass(slots=True)
class CohortData:
    values: np.ndarray
    labels: np.ndarray
    subject_ids: np.ndarray
    ch_names: list[str]


def _json_default(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=_json_default), encoding="utf-8")


def _save_figure(figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass


def load_standard_cohort(
    data_root: str | Path = DATA_ROOT,
    *,
    subject_ids: list[str] | None = None,
) -> CohortData:
    """Load S01--S24 into one aligned array; S25 is always excluded."""

    registry = discover_runs(data_root)
    selected_subjects = (
        [subject_id for subject_id in sorted(registry) if subject_id != S25_SUBJECT_ID]
        if subject_ids is None
        else subject_ids
    )
    if not selected_subjects:
        raise ValueError("No standard-cohort subjects selected")
    if S25_SUBJECT_ID in {subject.upper() for subject in selected_subjects}:
        raise ValueError("S25 cannot be loaded into the standard training cohort")

    all_values = []
    all_labels = []
    all_groups = []
    reference_channels: list[str] | None = None
    for subject_id in selected_subjects:
        normalized_id = subject_id.upper()
        if normalized_id not in registry:
            raise KeyError(f"Unknown subject: {normalized_id}")
        epochs = load_subject_epochs(registry[normalized_id], target_sfreq=TARGET_SFREQ)
        values, labels, channels = epochs_to_array(epochs)
        if reference_channels is None:
            reference_channels = channels
        elif channels != reference_channels:
            if set(channels) != set(reference_channels):
                raise ValueError(f"Channel mismatch for {normalized_id}")
            order = [channels.index(channel) for channel in reference_channels]
            values = values[:, order, :]
        all_values.append(values)
        all_labels.append(labels)
        all_groups.extend([normalized_id] * len(labels))

    return CohortData(
        values=np.concatenate(all_values),
        labels=np.concatenate(all_labels),
        subject_ids=np.asarray(all_groups),
        ch_names=reference_channels or [],
    )


def run_eda(
    data_root: str | Path = DATA_ROOT,
    output_dir: str | Path = "outputs",
    *,
    subject_id: str = "S02",
) -> dict[str, object]:
    """Generate raw, task-average, and quality outputs for a representative subject."""

    from .visualization import (
        plot_all_finger_averages,
        plot_event_averaged_response,
        plot_raw_signals,
    )

    output = Path(output_dir) / "eda"
    registry = discover_runs(data_root)
    subject_id = subject_id.upper()
    if subject_id not in registry:
        raise KeyError(f"Unknown subject: {subject_id}")
    subject = registry[subject_id]
    raw = load_run(subject.run_files[0])
    figure, _ = plot_raw_signals(raw)
    _save_figure(figure, output / f"{subject_id}_raw_signals.png")

    epochs = load_subject_epochs(subject, target_sfreq=TARGET_SFREQ)
    values, labels, channels = epochs_to_array(epochs)
    for finger in range(5):
        figure, _ = plot_event_averaged_response(
            values, labels, channels, finger=finger, sfreq=TARGET_SFREQ
        )
        _save_figure(figure, output / f"{subject_id}_finger_{finger}_average.png")
    figure, _ = plot_all_finger_averages(values, labels, channels, sfreq=TARGET_SFREQ)
    _save_figure(figure, output / f"{subject_id}_all_finger_averages.png")

    quality = check_signal_quality(values, channels)
    summary = {
        "subject_id": subject_id,
        "runs": len(subject.run_files),
        "epochs": len(labels),
        "class_counts": np.bincount(labels, minlength=5),
        "sampling_frequency": TARGET_SFREQ,
        "quality": quality,
    }
    _write_json(output / f"{subject_id}_quality.json", summary)
    return summary


def _create_classical_model(model_name: str, seed: int):
    if model_name == "svm":
        from .models.svm import create_svm

        return create_svm(random_state=seed)
    if model_name == "xgboost":
        from .models.xgboost_model import create_xgboost

        return create_xgboost(random_state=seed)
    raise ValueError(f"Not a classical model: {model_name}")


def _run_classical(
    model_name: Literal["svm", "xgboost"],
    cohort: CohortData,
    output_dir: Path,
    *,
    n_splits: int,
    seed: int,
) -> ExperimentResult:
    import joblib

    from .visualization import plot_confusion_matrix, plot_cv_results, plot_feature_importance

    features = extract_temporal_features(cohort.values, sfreq=TARGET_SFREQ)
    splits = create_cv_splits(features, cohort.labels, cohort.subject_ids, n_splits=n_splits)
    result = ExperimentResult(model_name=model_name)
    for fold, (train_indices, test_indices) in enumerate(splits, start=1):
        model = _create_classical_model(model_name, seed + fold)
        model.fit(features[train_indices], cohort.labels[train_indices])
        predictions = model.predict(features[test_indices])
        result.folds.append(
            evaluate_predictions(
                cohort.labels[test_indices],
                predictions,
                fold=fold,
                subject_ids=cohort.subject_ids[test_indices],
            )
        )

    final_model = _create_classical_model(model_name, seed)
    final_model.fit(features, cohort.labels)
    model_dir = output_dir / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model_name": model_name,
            "model": final_model,
            "ch_names": cohort.ch_names,
            "sfreq": TARGET_SFREQ,
            "feature_names": feature_names(cohort.ch_names),
        },
        model_dir / f"{model_name}.joblib",
    )

    figure, _ = plot_cv_results(result)
    _save_figure(figure, output_dir / "plots" / f"{model_name}_cv.png")
    aggregate_matrix = sum(
        (fold.confusion_matrix for fold in result.folds), np.zeros((5, 5), dtype=int)
    )
    figure, _ = plot_confusion_matrix(
        aggregate_matrix, normalize=True, title=f"{model_name}: cross-validation"
    )
    _save_figure(figure, output_dir / "plots" / f"{model_name}_cv_confusion.png")
    if model_name == "xgboost":
        from .models.xgboost_model import get_feature_importance

        figure, _ = plot_feature_importance(
            get_feature_importance(final_model), feature_names(cohort.ch_names)
        )
        _save_figure(figure, output_dir / "plots" / "xgboost_feature_importance.png")
    return result


def _group_validation_indices(indices: np.ndarray, groups: np.ndarray, seed: int):
    from sklearn.model_selection import GroupShuffleSplit

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    train_relative, validation_relative = next(splitter.split(indices, groups=groups[indices]))
    return indices[train_relative], indices[validation_relative]


def _make_loader(dataset, batch_size: int, shuffle: bool, seed: int):
    import torch
    from torch.utils.data import DataLoader

    generator = torch.Generator().manual_seed(seed)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        generator=generator,
        num_workers=0,
    )


def _run_grud(
    cohort: CohortData,
    output_dir: Path,
    *,
    n_splits: int,
    seed: int,
    max_epochs: int,
    batch_size: int,
    device: str | None,
) -> ExperimentResult:
    import torch

    from .datasets import GRUDDataset, compute_normalization_stats
    from .models.gru_d import GRUD, GRUDTrainer
    from .visualization import plot_confusion_matrix, plot_cv_results

    _seed_everything(seed)
    splits = create_cv_splits(cohort.values, cohort.labels, cohort.subject_ids, n_splits=n_splits)
    result = ExperimentResult(model_name="gru-d")
    selected_epoch_counts = []
    for fold, (training_pool, test_indices) in enumerate(splits, start=1):
        train_indices, validation_indices = _group_validation_indices(
            training_pool, cohort.subject_ids, seed + fold
        )
        stats = compute_normalization_stats(cohort.values[train_indices])
        train_dataset = GRUDDataset(
            cohort.values[train_indices], cohort.labels[train_indices], stats=stats
        )
        validation_dataset = GRUDDataset(
            cohort.values[validation_indices], cohort.labels[validation_indices], stats=stats
        )
        test_dataset = GRUDDataset(
            cohort.values[test_indices], cohort.labels[test_indices], stats=stats
        )
        _seed_everything(seed + fold)
        model = GRUD(input_size=cohort.values.shape[1])
        trainer = GRUDTrainer(model, device=device)
        history = trainer.fit(
            _make_loader(train_dataset, batch_size, True, seed + fold),
            _make_loader(validation_dataset, batch_size, False, seed + fold),
            max_epochs=max_epochs,
        )
        selected_epoch_counts.append(max(1, history.best_epoch + 1))
        predictions = trainer.predict(_make_loader(test_dataset, batch_size, False, seed + fold))
        result.folds.append(
            evaluate_predictions(
                cohort.labels[test_indices],
                predictions,
                fold=fold,
                subject_ids=cohort.subject_ids[test_indices],
            )
        )

    final_epochs = max(1, int(np.median(selected_epoch_counts)))
    final_stats = compute_normalization_stats(cohort.values)
    full_dataset = GRUDDataset(cohort.values, cohort.labels, stats=final_stats)
    _seed_everything(seed)
    final_model = GRUD(input_size=cohort.values.shape[1])
    final_trainer = GRUDTrainer(final_model, device=device)
    final_trainer.fit_fixed(_make_loader(full_dataset, batch_size, True, seed), epochs=final_epochs)
    model_dir = output_dir / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_name": "gru-d",
            "model_state": final_trainer.model.cpu().state_dict(),
            "input_size": cohort.values.shape[1],
            "hidden_size": final_model.hidden_size,
            "n_classes": 5,
            "dropout": final_model.dropout.p,
            "stats_mean": torch.from_numpy(final_stats.mean),
            "stats_std": torch.from_numpy(final_stats.std),
            "ch_names": cohort.ch_names,
            "sfreq": TARGET_SFREQ,
            "trained_epochs": final_epochs,
        },
        model_dir / "gru-d.pt",
    )
    figure, _ = plot_cv_results(result)
    _save_figure(figure, output_dir / "plots" / "gru-d_cv.png")
    aggregate_matrix = sum(
        (fold.confusion_matrix for fold in result.folds), np.zeros((5, 5), dtype=int)
    )
    figure, _ = plot_confusion_matrix(
        aggregate_matrix, normalize=True, title="gru-d: cross-validation"
    )
    _save_figure(figure, output_dir / "plots" / "gru-d_cv_confusion.png")
    return result


def run_training(
    data_root: str | Path = DATA_ROOT,
    output_dir: str | Path = "outputs",
    *,
    models: tuple[ModelName, ...] = MODEL_NAMES,
    n_splits: int = 5,
    seed: int = 42,
    max_epochs: int = 100,
    batch_size: int = 64,
    device: str | None = None,
) -> list[ExperimentResult]:
    """Run subject-level CV and train full S01--S24 artifacts."""

    invalid = set(models) - set(MODEL_NAMES)
    if invalid:
        raise ValueError(f"Unknown models: {sorted(invalid)}")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    cohort = load_standard_cohort(data_root)
    quality = check_signal_quality(cohort.values, cohort.ch_names)
    _write_json(
        output / "cohort_summary.json",
        {
            "subjects": sorted(np.unique(cohort.subject_ids).tolist()),
            "epochs": len(cohort.labels),
            "class_counts": np.bincount(cohort.labels, minlength=5),
            "shape": cohort.values.shape,
            "quality": quality,
        },
    )

    results = []
    for model_name in models:
        if model_name in {"svm", "xgboost"}:
            result = _run_classical(model_name, cohort, output, n_splits=n_splits, seed=seed)
        else:
            result = _run_grud(
                cohort,
                output,
                n_splits=n_splits,
                seed=seed,
                max_epochs=max_epochs,
                batch_size=batch_size,
                device=device,
            )
        _write_json(output / "results" / f"{model_name}.json", result.to_dict())
        results.append(result)
    comparison_table(results).to_csv(output / "model_comparison.csv", index=False)
    return results


def _align_channels(values: np.ndarray, channels: list[str], expected: list[str]) -> np.ndarray:
    if channels == expected:
        return values
    if set(channels) != set(expected):
        missing = sorted(set(expected) - set(channels))
        extra = sorted(set(channels) - set(expected))
        raise ValueError(f"S25 channel mismatch; missing={missing}, extra={extra}")
    return values[:, [channels.index(channel) for channel in expected], :]


def _evaluate_classical_s25(
    model_name: Literal["svm", "xgboost"],
    values: np.ndarray,
    labels: np.ndarray,
    channels: list[str],
    output_dir: Path,
) -> FoldResult:
    import joblib

    artifact_path = output_dir / "models" / f"{model_name}.joblib"
    if not artifact_path.is_file():
        raise FileNotFoundError(f"Train {model_name} first; missing {artifact_path}")
    artifact = joblib.load(artifact_path)
    aligned = _align_channels(values, channels, artifact["ch_names"])
    features = extract_temporal_features(aligned, sfreq=artifact["sfreq"])
    predictions = artifact["model"].predict(features)
    return evaluate_predictions(
        labels, predictions, fold=0, subject_ids=np.full(len(labels), S25_SUBJECT_ID)
    )


def _evaluate_grud_s25(
    values: np.ndarray,
    labels: np.ndarray,
    channels: list[str],
    output_dir: Path,
    *,
    batch_size: int,
    device: str | None,
) -> FoldResult:
    import torch

    from .datasets import GRUDDataset, NormalizationStats
    from .models.gru_d import GRUD, GRUDTrainer

    artifact_path = output_dir / "models" / "gru-d.pt"
    if not artifact_path.is_file():
        raise FileNotFoundError(f"Train gru-d first; missing {artifact_path}")
    artifact = torch.load(artifact_path, map_location="cpu", weights_only=True)
    aligned = _align_channels(values, channels, artifact["ch_names"])
    stats = NormalizationStats(
        mean=artifact["stats_mean"].numpy(), std=artifact["stats_std"].numpy()
    )
    dataset = GRUDDataset(aligned, labels, stats=stats, sfreq=artifact["sfreq"])
    model = GRUD(
        input_size=artifact["input_size"],
        hidden_size=artifact["hidden_size"],
        n_classes=artifact["n_classes"],
        dropout=artifact["dropout"],
    )
    model.load_state_dict(artifact["model_state"])
    trainer = GRUDTrainer(model, device=device)
    predictions = trainer.predict(_make_loader(dataset, batch_size, False, 0))
    return evaluate_predictions(
        labels, predictions, fold=0, subject_ids=np.full(len(labels), S25_SUBJECT_ID)
    )


def run_s25_evaluation(
    data_root: str | Path = DATA_ROOT,
    output_dir: str | Path = "outputs",
    *,
    models: tuple[ModelName, ...] = MODEL_NAMES,
    batch_size: int = 64,
    device: str | None = None,
) -> dict[str, FoldResult]:
    """Evaluate saved full-cohort models on S25 without mixing its metrics into CV."""

    from .visualization import plot_confusion_matrix

    output = Path(output_dir)
    values, labels, channels = get_s25_test_data(data_root, target_sfreq=TARGET_SFREQ)
    results: dict[str, FoldResult] = {}
    for model_name in models:
        if model_name in {"svm", "xgboost"}:
            result = _evaluate_classical_s25(model_name, values, labels, channels, output)
        elif model_name == "gru-d":
            result = _evaluate_grud_s25(
                values,
                labels,
                channels,
                output,
                batch_size=batch_size,
                device=device,
            )
        else:
            raise ValueError(f"Unknown model: {model_name}")
        results[model_name] = result
        _write_json(output / "results" / f"{model_name}_s25.json", result.to_dict())
        figure, _ = plot_confusion_matrix(
            result.confusion_matrix,
            normalize=True,
            title=f"{model_name}: S25 OOD holdout",
        )
        _save_figure(figure, output / "plots" / f"{model_name}_s25_confusion.png")
    return results


def run_full(
    data_root: str | Path = DATA_ROOT,
    output_dir: str | Path = "outputs",
    *,
    models: tuple[ModelName, ...] = MODEL_NAMES,
    n_splits: int = 5,
    seed: int = 42,
    max_epochs: int = 100,
    batch_size: int = 64,
    device: str | None = None,
) -> list[ExperimentResult]:
    """Run EDA, cross-validation, full training, S25 evaluation, and comparison."""

    from .visualization import plot_model_comparison

    output = Path(output_dir)
    run_eda(data_root, output)
    results = run_training(
        data_root,
        output,
        models=models,
        n_splits=n_splits,
        seed=seed,
        max_epochs=max_epochs,
        batch_size=batch_size,
        device=device,
    )
    holdout_results = run_s25_evaluation(
        data_root, output, models=models, batch_size=batch_size, device=device
    )
    for result in results:
        result.s25_result = holdout_results[result.model_name]
        _write_json(output / "results" / f"{result.model_name}.json", result.to_dict())
    comparison_table(results).to_csv(output / "model_comparison.csv", index=False)
    figure, _ = plot_model_comparison(results)
    _save_figure(figure, output / "plots" / "model_comparison.png")
    return results
