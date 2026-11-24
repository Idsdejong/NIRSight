"""RQ4's grid: the sweep plan's axes, base point, input factorial and models
(``reports/sweep-plan.md#search-procedure``).

Two blocks per model, the same size for every model (``Grid.blocks``):

1. **The input factorial**: window 1–10 s × feature set × resolution × features kept × common
   average, around each model's base point.
2. **The screen**: one factor at a time around the base point (the signal axes, the label delay,
   the training windows, the measures, spatial PCA and the model's settings), then a seeded random
   sample of ``SCREEN_SAMPLE`` points of the model's joint space.

The base point is the first sweep's overall choice (a 4 s window, mean and slope over the whole
window, every feature, no common average) on the 0.02–0.2 Hz Butterworth band-pass. Every model is
class-balanced (``training.py``'s ``balanced_*`` factories).

The grid is built on each dataset's own setup (``grid``), so a configuration's id, a hash of its
values, is the same on every dataset.
"""

from __future__ import annotations

from tools.experiments.grid import (
    ALL_FEATURES,
    AXES,
    BUTTERWORTH,
    DATASET_THRESHOLDS,
    DETREND,
    EXPONENTIAL_MOVING_AVERAGE,
    MOVING_AVERAGE,
    NO_HIGH_PASS,
    OFF,
    ON,
    PER_SECOND,
    QUALITY,
    RESOLUTION,
    STANDARD,
    TRAINING,
    TS_IMPLEMENTATION,
    WHOLE_WINDOW,
    Grid,
    ModelSpec,
    Value,
)
from tools.experiments.sweep import (
    TRAINING_WINDOWS,
    Configuration,
    check_budget,
    check_window_grids,
)
from tools.training.training import (
    TrainingSetup,
    balanced_logistic_regression,
    balanced_rbf_svm,
    balanced_shrinkage_lda,
    balanced_svm,
    balanced_xgboost,
)

AXIS_NAMES = (*AXES, RESOLUTION, TRAINING)
WINDOWS = tuple(float(seconds) for seconds in range(1, 11))
FEATURE_SETS = (
    "mean+slope",
    "mean",
    "mean+slope+peak",
    "mean+slope+minimum",
    "mean+slope+variance",
    "mean+slope+skewness+kurtosis",
)

# EDIT THESE CONSTANTS: the sweep plan's axes (reports/sweep-plan.md#what-is-tuned), the base
# point first.
SPACE: dict[str, tuple[Value, ...]] = {
    "filter": (BUTTERWORTH, MOVING_AVERAGE, EXPONENTIAL_MOVING_AVERAGE, DETREND),
    "low_pass_hz": (0.2, 0.1, 0.15, 0.3, 0.5),
    "high_pass": (0.02, 0.005, 0.01, 0.03, NO_HIGH_PASS, DETREND),
    "order": (2, 1, 3, 4),
    "method": (STANDARD, TS_IMPLEMENTATION),
    "common_average": (OFF, ON),
    "cbsi": (OFF, ON),
    "quality": (DATASET_THRESHOLDS, *QUALITY),
    "window_seconds": (4.0, *(seconds for seconds in WINDOWS if seconds != 4.0)),
    "delay_seconds": (0.0, 3.0, 6.0),
    "measures": ("hbo+hbr", "hbo", "hbr", "hbt"),
    "features": FEATURE_SETS,
    "kept": (ALL_FEATURES, 20, 80),
    "spatial_pca": (0, 1, 2),
    RESOLUTION: (WHOLE_WINDOW, PER_SECOND),
    TRAINING: TRAINING_WINDOWS,
}
BASE: dict[str, Value] = {axis: values[0] for axis, values in SPACE.items()}
FACTORIAL: dict[str, tuple[Value, ...]] = {
    "window_seconds": WINDOWS,
    "features": FEATURE_SETS,
    RESOLUTION: (WHOLE_WINDOW, PER_SECOND),
    "kept": SPACE["kept"],
    "common_average": (OFF, ON),
}
SCREEN_SAMPLE = 100  # random points per model on top of the factorial and one factor at a time
GRID_SEED = 0
# Each model's settings, its base first: the first sweep's best where that was more than 1 pp above
# its first setting (only the RBF SVM), else its first setting.
MODELS = (
    ModelSpec(
        "lda",
        balanced_shrinkage_lda,
        {
            f"shrinkage-{value}": {"balancedclasses__estimator__shrinkage": value}
            for value in ("auto", 0.1, 0.4, 0.8)
        },
    ),
    ModelSpec(
        "logistic",
        balanced_logistic_regression,
        {f"C-{value:g}": {"logisticregression__C": value} for value in (1.0, 0.01, 0.1, 10.0)},
    ),
    ModelSpec(
        "svm",
        balanced_svm,
        {
            f"C-{value:g}": {"calibratedclassifiercv__estimator__C": value}
            for value in (1.0, 0.01, 0.1, 10.0)
        },
    ),
    ModelSpec(
        "xgboost",
        balanced_xgboost,
        {
            f"depth-{depth}-trees-{trees}": {
                "balancedclasses__estimator__max_depth": depth,
                "balancedclasses__estimator__n_estimators": trees,
            }
            for depth, trees in ((3, 200), (2, 100), (2, 300), (4, 100), (4, 300))
        },
    ),
    ModelSpec(
        "rbf_svm",
        balanced_rbf_svm,
        {
            f"C-{c:g}-gamma-{gamma}": {
                "calibratedclassifiercv__estimator__C": c,
                "calibratedclassifiercv__estimator__gamma": gamma,
            }
            for c, gamma in ((10.0, 0.001), (1.0, "scale"), (10.0, "scale"), (1.0, 0.001))
        },
    ),
)


def grid(scheme: str, setup: TrainingSetup, n_pairs: int, rest: str | None) -> Grid:
    """Return RQ4's grid for a label scheme on a dataset's ``setup``."""
    return Grid(scheme, setup, SPACE, BASE, MODELS, n_pairs, rest, AXIS_NAMES)


def configurations(found: Grid) -> list[Configuration]:
    """Return the grid's configurations, model by model: the input factorial, then the screen.
    Raise ``ValueError`` when the models' budgets differ or the windows lie on different grids."""
    made = [
        found.configuration(model, point)
        for model, point in found.blocks(FACTORIAL, SCREEN_SAMPLE, GRID_SEED)
    ]
    check_budget(made)
    check_window_grids(made)
    return made


def block_of(configuration: Configuration) -> str:
    """Return ``"factorial"`` when the configuration's point is its model's base point but for the
    factorial's axes, else ``"screen"``."""
    values = configuration.values
    model = next(spec for spec in MODELS if spec.name == configuration.model)
    base = {**BASE, "setting": model.default_setting}
    others = (axis for axis in (*AXIS_NAMES, "setting") if axis not in FACTORIAL)
    same = all(values[axis] == base[axis] for axis in others)
    return "factorial" if same else "screen"
