# ruff: noqa: E402

from pathlib import Path

import mne
import numpy as np
import pytest

torch = pytest.importorskip("torch", reason="requires the offline optional dependencies")
pytest.importorskip("sklearn", reason="requires the offline optional dependencies")
pytest.importorskip("pandas", reason="requires the offline optional dependencies")

from fnirs_offline.config import S25_TRIGGER_MAP, STANDARD_TRIGGER_MAP
from fnirs_offline.datasets import GRUDDataset, compute_normalization_stats
from fnirs_offline.evaluation import ExperimentResult, comparison_table, evaluate_predictions
from fnirs_offline.features import FEATURE_NAMES, extract_temporal_features, feature_names
from fnirs_offline.loading import discover_runs, extract_task_annotations
from fnirs_offline.models.gru_d import GRUD
from fnirs_offline.preprocessing import check_signal_quality
from fnirs_offline.splitting import create_cv_splits


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()


def test_discover_runs_maps_subject_metadata_and_s07_typo(tmp_path):
    _touch(tmp_path / "S01" / "S01R1_TRIM_CC_filtered.snirf")
    _touch(tmp_path / "S07" / "S07S2_TRIM_CC_filtered.snirf")
    _touch(tmp_path / "S07" / "S07R1_TRIM_CC_filtered.snirf")
    _touch(tmp_path / "S25" / "S25R1_TRIM_CC_filtered.snirf")
    _touch(tmp_path / "S25" / "S25R1_TRIM.snirf")

    registry = discover_runs(tmp_path)

    assert list(registry) == ["S01", "S07", "S25"]
    assert [path.name for path in registry["S07"].run_files] == [
        "S07R1_TRIM_CC_filtered.snirf",
        "S07S2_TRIM_CC_filtered.snirf",
    ]
    assert registry["S01"].trigger_map == STANDARD_TRIGGER_MAP
    assert registry["S25"].trigger_map == S25_TRIGGER_MAP
    assert registry["S25"].is_s25


def test_extract_task_annotations_filters_rest_and_maps_zero_based_labels():
    raw = mne.io.RawArray(
        np.zeros((1, 200)),
        mne.create_info(["misc"], sfreq=10.0, ch_types=["misc"]),
        verbose="ERROR",
    )
    raw.set_annotations(
        mne.Annotations(
            onset=[0, 1, 2, 3, 4, 5],
            duration=[1] * 6,
            description=["2", "3", "4", "5", "6", "7"],
        )
    )

    events, event_id = extract_task_annotations(raw, STANDARD_TRIGGER_MAP)

    assert events[:, 0].tolist() == [10, 20, 30, 40, 50]
    assert events[:, 2].tolist() == [1, 2, 3, 4, 5]
    assert event_id["thumb"] == 1
    assert event_id["little"] == 5


def test_temporal_features_have_channel_major_1152_layout():
    rng = np.random.default_rng(4)
    data = rng.normal(size=(3, 96, 40))

    features = extract_temporal_features(data)

    assert features.shape == (3, 96 * len(FEATURE_NAMES))
    assert np.isfinite(features).all()
    names = feature_names(["c1", "c2"])
    assert names[:2] == ["c1__mean", "c1__std"]
    assert names[12] == "c2__mean"


def test_group_folds_have_no_subject_overlap_and_reject_s25():
    groups = np.repeat(["S01", "S02", "S03", "S04", "S05"], 5)
    labels = np.tile(np.arange(5), 5)
    data = np.zeros((25, 2))

    for train, test in create_cv_splits(data, labels, groups, n_splits=5):
        assert not (set(groups[train]) & set(groups[test]))

    groups[-1] = "S25"
    with pytest.raises(ValueError, match="holdout"):
        create_cv_splits(data, labels, groups, n_splits=5)


def test_grud_dataset_uses_training_stats_and_tracks_missing_delta():
    data = np.arange(2 * 3 * 4, dtype=np.float32).reshape(2, 3, 4)
    data[0, 1, 1:3] = np.nan
    labels = np.array([0, 1])
    stats = compute_normalization_stats(data)

    dataset = GRUDDataset(data, labels, stats=stats, sfreq=2.0)
    values, mask, delta, label = dataset[0]

    assert values.shape == mask.shape == delta.shape == (4, 3)
    assert mask[:, 1].tolist() == [1.0, 0.0, 0.0, 1.0]
    assert delta[:, 1].tolist() == [0.0, 0.5, 1.0, 1.5]
    assert torch.isfinite(values).all()
    assert label.item() == 0


def test_grud_forward_returns_five_logits():
    model = GRUD(input_size=4, hidden_size=8, n_classes=5)
    values = torch.randn(2, 6, 4)
    mask = torch.ones_like(values)
    delta = torch.zeros_like(values)

    assert model(values, mask, delta).shape == (2, 5)


def test_signal_quality_and_evaluation_reports_are_complete():
    rng = np.random.default_rng(2)
    hbo = rng.normal(size=(2, 1, 10))
    data = np.concatenate((hbo, -hbo), axis=1)
    quality = check_signal_quality(data, ["S1_D1 hbo", "S1_D1 hbr"])
    fold = evaluate_predictions(np.arange(5), np.arange(5), fold=1, subject_ids=np.repeat("S01", 5))
    result = ExperimentResult("test", folds=[fold], s25_result=fold)

    assert quality["all_finite"]
    assert quality["mean_hbo_hbr_correlation"] == pytest.approx(-1.0)
    assert fold.accuracy == 1.0
    assert comparison_table([result]).loc[0, "s25_accuracy"] == 1.0
