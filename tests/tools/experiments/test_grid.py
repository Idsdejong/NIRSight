"""Grids: points from axes, one factor at a time and a seeded sample, with the same budget."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace

import pytest

from fnirs_analyses.analysis.quality import QualityThresholds
from fnirs_analyses.classify.features import segment_names
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.presets import REFERENCE
from tools.datasets.finger_tapping import L1
from tools.experiments.grid import (
    ALL_FEATURES,
    AXES,
    BASE,
    BUTTERWORTH,
    DETREND,
    MODELS,
    MOVING_AVERAGE,
    NO_HIGH_PASS,
    ON,
    QUALITY,
    SETTING,
    SIGNAL_AXES,
    SPACE,
    TS_IMPLEMENTATION,
    Grid,
    ModelSpec,
    feature_names,
    group_delay_seconds,
    point_id,
)
from tools.experiments.sweep import check_budget, check_window_grids
from tools.training.training import SelectBest, TrainingSetup, WithSpatialPCA, shrinkage_lda

SETUP = TrainingSetup(L1.classes)  # the Reference preset, as the datasets' own
N_PAIRS = 48
CONTEXT = PipelineContext(describe_channels(["S1_D1 760", "S1_D1 850"]), 7.8125)
LAYOUT_MODELS = ("riemann", "minirocket")  # they read the segment means as series


def grid(**changes: object) -> Grid:
    """Return the sweep plan's grid on ``SETUP``, with ``changes`` to its fields."""
    return replace(Grid("L1", SETUP, SPACE, BASE, MODELS, N_PAIRS, "rest"), **changes)


def model(name: str) -> ModelSpec:
    return next(item for item in MODELS if item.name == name)


def test_every_model_gets_the_same_number_of_configurations() -> None:
    found = grid().configurations(random_per_model=7, seed=3)

    counts = Counter(item.model for item in found)
    assert set(counts) == {model.name for model in MODELS}
    assert len(set(counts.values())) == 1
    check_budget(found)
    check_window_grids(found)


def test_the_same_grid_and_seed_give_the_same_configurations_and_ids() -> None:
    first = grid().configurations(random_per_model=5, seed=1)
    again = grid().configurations(random_per_model=5, seed=1)
    other = grid().configurations(random_per_model=5, seed=2)

    assert [item.name for item in first] == [item.name for item in again]
    assert [item.name for item in first] != [item.name for item in other]
    assert all(len(item.id) == 10 for item in first)
    assert first[0].id == point_id(first[0].values)


def test_a_models_sample_doesnt_depend_on_the_other_models() -> None:
    alone = grid(models=MODELS[:1]).sample(MODELS[0], 5, 0)
    together = grid().sample(MODELS[0], 5, 0)

    assert alone == together


def test_the_base_is_the_programs_default_setup() -> None:
    found = grid().configurations(one_at_a_time=False)

    assert [item.model for item in found] == [model.name for model in MODELS]
    for item, spec in zip(found, MODELS, strict=True):
        if spec.name in LAYOUT_MODELS:  # they start from the first feature set they read
            assert item.setup == replace(SETUP, features=segment_names(10))
        else:
            assert item.setup == SETUP
        assert item.setup.preset is REFERENCE
        assert item.values[SETTING] == spec.default_setting


def test_one_factor_at_a_time_changes_one_axis_from_the_base() -> None:
    model = MODELS[0]
    space = grid()
    base, *others = space.one_at_a_time(model)

    assert base == space.base_of(model)
    for point in others:
        changed = {key for key in point if point[key] != base[key]}
        if point["filter"] == DETREND:
            assert changed <= set(SIGNAL_AXES), point
        else:
            assert len(changed) == 1, point
    varied = {key for point in others for key in point if point[key] != base[key]}
    assert varied == {*AXES, SETTING}


def test_points_that_make_one_configuration_are_one_point() -> None:
    space, model = grid(), MODELS[0]
    base = space.base_of(model)

    detrended = space.normalise(model, {**base, "filter": DETREND, "order": 4})
    assert detrended == {
        **base,
        "filter": DETREND,
        "low_pass_hz": None,
        "high_pass": None,
        "order": None,
    }
    # 48 pairs × HbO × mean: 48 features, so keeping 80 keeps them all.
    assert (
        space.normalise(model, {**base, "measures": "hbo", "features": "mean", "kept": 80})["kept"]
        == ALL_FEATURES
    )
    assert space.normalise(model, {**base, "kept": 80})["kept"] == 80  # 192 features
    # The standard Butterworth is a band-pass: no point without a high-pass edge.
    assert space.normalise(model, {**base, "high_pass": NO_HIGH_PASS}) is None
    assert space.normalise(model, {**base, "filter": MOVING_AVERAGE, "high_pass": NO_HIGH_PASS})


def test_every_filter_family_and_method_builds_its_preset() -> None:
    space = grid()
    base = space.base_of(MODELS[0])

    detrend = space.preset({**base, "filter": DETREND, "low_pass_hz": None, "high_pass": None})
    averaged = space.preset({**base, "filter": MOVING_AVERAGE, "high_pass": DETREND})
    ts = space.preset({**base, "method": TS_IMPLEMENTATION})

    assert [stage.kind for stage in detrend.stages][2:] == ["linear_detrend"]
    assert [stage.kind for stage in averaged.stages][2:] == ["moving_average", "linear_detrend"]
    assert averaged.stages[2].params.high_pass is False
    assert [stage.method for stage in ts.stages] == [
        TS_IMPLEMENTATION,
        TS_IMPLEMENTATION,
        "standard",
    ]
    assert detrend.name.startswith("Sweep: filter detrend")


@pytest.mark.parametrize("components", [0, 2])
def test_keeping_fewer_features_wraps_the_model_and_its_settings_still_apply(
    components: int,
) -> None:
    space = grid()
    for spec in MODELS:
        for kept in (ALL_FEATURES, 20):
            for setting in spec.settings:
                point = space.normalise(
                    spec,
                    {
                        **space.base_of(spec),
                        "kept": kept,
                        "spatial_pca": components,
                        SETTING: setting,
                    },
                )
                if spec.layout and kept != ALL_FEATURES:
                    assert point is None, spec.name  # selecting columns loses the layout
                    continue
                configuration = space.configuration(spec, point)
                estimator = configuration.factory(0)
                estimator.set_params(**configuration.parameters)  # names its own steps
                inner = configuration.factory
                if components:
                    assert isinstance(inner, WithSpatialPCA)
                    assert (inner.components, inner.fit_class) == (components, 0)  # rest
                    inner = inner.factory
                assert isinstance(inner, SelectBest) == (kept != ALL_FEATURES)


def test_a_model_that_reads_the_layout_is_given_it() -> None:
    space = grid()

    for name, step in (("riemann", "tangentspacefeatures"), ("minirocket", "minirocket")):
        point = {**space.base_of(model(name)), "measures": "hbo", "spatial_pca": 1}
        configuration = space.configuration(model(name), space.normalise(model(name), point))
        parameters = configuration.parameters
        assert parameters[f"pipeline__{step}__features_per_channel"] == 10
        assert configuration.factory(0).set_params(**parameters)
    assert parameters.get("pipeline__tangentspacefeatures__blocks") is None
    riemann = space.configuration(model("riemann"), space.base_of(model("riemann")))
    assert riemann.parameters["tangentspacefeatures__blocks"] == 2  # HbO and HbR
    assert space.base_of(model("minirocket"))["features"] == "segments-10"


def test_the_riemannian_model_needs_three_or_more_segments() -> None:
    space = grid()
    riemann = model("riemann")
    base = space.base_of(riemann)

    assert space.normalise(riemann, {**base, "features": "segments-2"}) is None
    assert space.normalise(riemann, {**base, "features": "segments-3"}) is not None
    for spec, point in space.points(random_per_model=20):
        assert spec is not riemann or point["features"] != "segments-2"


def test_the_new_signal_axes_add_stages_after_the_filter() -> None:
    space = grid()
    base = space.base_of(MODELS[0])

    both = space.preset({**base, "common_average": ON, "cbsi": ON})
    detrended = space.preset({**base, "filter": MOVING_AVERAGE, "high_pass": DETREND, "cbsi": ON})

    assert [stage.kind for stage in both.stages][2:] == ["butterworth", "common_average", "cbsi"]
    assert [stage.kind for stage in detrended.stages][2:] == [
        "moving_average",
        "linear_detrend",
        "cbsi",
    ]
    assert group_delay_seconds(both, CONTEXT) == group_delay_seconds(REFERENCE, CONTEXT)


def test_quality_sets_the_thresholds_and_the_dataset_keeps_its_own() -> None:
    own = QualityThresholds(sci_bad=0.5)
    space = grid(setup=replace(SETUP, thresholds=own))
    base = space.base_of(MODELS[0])

    assert space.configuration(MODELS[0], base).setup.thresholds == own
    for label, thresholds in QUALITY.items():
        found = space.configuration(MODELS[0], {**base, "quality": label}).setup
        assert found.thresholds == thresholds
    assert QUALITY["none"].sci_bad == -1.0  # an SCI is never below −1
    with pytest.raises(ValueError, match="Unknown quality 'strict'"):
        grid(axes={**SPACE, "quality": ("dataset", "strict")})


def test_a_feature_set_names_its_features() -> None:
    assert feature_names("mean+slope") == ("mean", "slope")
    assert feature_names("segments-5") == segment_names(5)
    space = grid()
    base = space.base_of(MODELS[0])
    assert space.n_features({**base, "features": "segments-10"}) == N_PAIRS * 2 * 10


def test_spatial_pca_needs_a_rest_class_the_scheme_has() -> None:
    with pytest.raises(ValueError, match="fits on the baseline class"):
        grid(rest="baseline")
    plain = grid(rest=None)
    point = {**plain.base_of(MODELS[0]), "spatial_pca": 1}
    assert plain.configuration(MODELS[0], point).factory.fit_class is None


def test_a_model_reads_only_the_feature_sets_it_accepts() -> None:
    segments = ModelSpec("segments", shrinkage_lda, {"auto": {}}, frozenset({"mean", "mean+peak"}))
    space = grid(models=(MODELS[0], segments))

    points = [point for model, point in space.points(random_per_model=20) if model is segments]

    assert space.base_of(segments)["features"] == "mean"
    assert {point["features"] for point in points} <= {"mean", "mean+peak"}
    assert Counter(model.name for model, _ in space.points(random_per_model=20)) == {
        "lda": len(points),
        "segments": len(points),
    }


def test_a_sample_larger_than_the_space_is_refused() -> None:
    tiny = {axis: (BASE[axis],) for axis in AXES}
    space = grid(axes=tiny, models=MODELS[:1])

    with pytest.raises(ValueError, match="draws found 3 new points of 5"):
        space.sample(MODELS[0], 5, 0, exclude=[space.base_of(MODELS[0])])


def test_a_grid_needs_its_axes_and_a_base_among_their_values() -> None:
    with pytest.raises(ValueError, match="axes need exactly"):
        grid(axes={"filter": (BUTTERWORTH,)})
    with pytest.raises(ValueError, match="base's order 9 isn't one of its values"):
        grid(base={**BASE, "order": 9})
    with pytest.raises(ValueError, match="each named once"):
        grid(models=(MODELS[0], MODELS[0]))


def test_the_grids_record_holds_its_axes_base_and_models() -> None:
    record = json.loads(json.dumps(grid().record()))

    assert record["axes"]["window_seconds"] == list(SPACE["window_seconds"])
    assert record["base"] == BASE
    assert record["models"]["lda"]["factory"] == "shrinkage_lda"
    assert record["models"]["lda"]["settings"]["shrinkage-auto"] == {
        "lineardiscriminantanalysis__shrinkage": "auto"
    }
    assert record["models"]["minirocket"]["layout"] == {
        "minirocket__features_per_channel": "features_per_channel"
    }
    assert record["n_pairs"] == N_PAIRS
    assert record["rest"] == "rest"
    assert record["quality"]["sci-0.8-cv-7.5"]["sci_bad"] == 0.8


def test_a_filters_group_delay_is_known_and_a_detrends_isnt() -> None:
    space = grid()
    base = space.base_of(MODELS[0])

    assert group_delay_seconds(REFERENCE, CONTEXT) > 0
    detrend = space.preset({**base, "filter": DETREND, "low_pass_hz": None, "high_pass": None})
    assert group_delay_seconds(detrend, CONTEXT) is None
