"""The paper's figures F2 and F3, table T2 and F4's delays, from the experiment records.

Reads only committed record data under ``reports/experiments/data/`` (``curves.csv``, which git
ignores, isn't needed), checks that what it plots reproduces the records' own numbers, and stops
without writing anything when one doesn't. Writes:

- ``reports/figures/f2-time.pdf`` (and ``.png``): balanced accuracy against time since onset, one
  panel per label scheme, finger-tapping-2025 against the own recording.
- ``reports/figures/f3-sweep.pdf`` (and ``.png``): (a) every configuration's test score against
  its total delay; (b) each model's choice against the overall choice.
- ``reports/figures/numbers.tex``: each pipeline stage's delay for F4, chosen and default.
- ``reports/tables/t2-regimes.tex``: rest vs tap under each shortcut, every number a record macro.

T1 (``reports/tables/t1-datasets.tex``) is typed, not made here.

Run: ``PYTHONUTF8=1 uv run python -m tools.figures.make_figures``.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from fnirs_analyses.processing.base import PipelineContext  # noqa: E402
from fnirs_analyses.processing.frequency_response import preset_delays  # noqa: E402
from fnirs_analyses.processing.presets import REFERENCE, SWEEP, Preset  # noqa: E402
from tools.experiments.subject_statistics import summarize  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
RECORDS = REPO_ROOT / "reports" / "experiments" / "data"
SWEEP_RECORD = RECORDS / "rq4-sweep-finger-tapping"
FINGER_RECORD = RECORDS / "finger-schemes-fixed-order"
OWN_RECORD = RECORDS / "own-recording-schemes"
REGIMES_RECORD = RECORDS / "offline-regimes-rest-vs-tap"
FIGURES = REPO_ROOT / "reports" / "figures"
TABLES = REPO_ROOT / "reports" / "tables"

CHOSEN = "047b7c4010"  # the sweep's overall choice: logistic regression
DEFAULT = "d97983d73e"  # the program's default: LDA's first configuration
CHOSEN_MODEL, DEFAULT_MODEL = "logistic", "lda"
OVERALL = "overall"  # the pool of the overall choice in the sweep's files
FT_RATE_HZ = 3.90625  # finger-tapping-2025's sample rate, the sweep's delays' input
TIMES = np.arange(-5.0, 11.0)  # F2's x: seconds from onset
OBJECTIVE_SECONDS = (1.0, 10.0)  # the mean over t = 1–10 s

SCHEMES = ("L1", "L2b", "L3b", "L3")
TITLES = {
    "L1": "Rest vs tap",
    "L2b": "Thumb vs other",
    "L3b": "Thumb vs index–middle\nvs ring–little",
    "L3": "The same, plus rest",
}
CHANCE = {"L1": 0.5, "L2b": 0.5, "L3b": 1 / 3, "L3": 0.25}
MATCHED = ("L1", "L3")  # the own recording's schemes with a matched control
MODEL_NAMES = {
    "lda": "Shrinkage LDA",
    "logistic": "Logistic regression",
    "svm": "Linear SVM",
    "xgboost": "XGBoost",
    "rbf_svm": "RBF SVM",
    "knn": "kNN",
    "riemann": "Riemannian TS + LR",
    "minirocket": "MiniRocket + ridge",
}
HOLM_ALPHA = 0.05
# The sweep record's specification curve, as its text gives it (min, median, max).
SPECIFICATION_RANGE = ("0.489", "0.572", "0.696")
# The F4 delays the records give: the chosen configuration's total and the default's.
RECORD_TOTALS = {"Chosen": "3.9", "Default": "6.6"}

# Two colours with one meaning each in every figure (Okabe–Ito; both pass the CVD and contrast
# checks on white). The own recording also has markers on its line, for greyscale print.
FT_COLOUR = "#0072B2"  # finger-tapping-2025
OWN_COLOUR = "#D55E00"  # the own recording
INK = "#1a1a1a"
MUTED = "#555555"
GUIDE = "#8c8c8c"
SHADE = "#efefef"
POINT_GREY = "#b4b4b4"

FULL_WIDTH_IN = 7.16
COLUMN_WIDTH_IN = 3.5
STYLE = {
    "font.family": "STIXGeneral",  # Times-like and shipped with matplotlib: the same everywhere
    "mathtext.fontset": "stix",
    "font.size": 8,
    "axes.titlesize": 8,
    "axes.labelsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.linewidth": 0.6,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": INK,
    "axes.titlepad": 3,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelcolor": INK,
    "ytick.labelcolor": INK,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "xtick.major.size": 2.5,
    "ytick.major.size": 2.5,
    "text.color": INK,
    "savefig.dpi": 300,
}


# --------------------------------------------------------------------------------------------
# Reading the records


def read_rows(path: Path) -> list[dict[str, str]]:
    """Return a CSV's rows as dicts."""
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


_MACRO = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}\{([^}]*)\}")


def read_macros(path: Path) -> dict[str, str]:
    """Return the ``\\newcommand`` lines of a record's ``numbers.tex``, by name."""
    return dict(_MACRO.findall(path.read_text(encoding="utf-8")))


@dataclass(frozen=True, slots=True)
class Curve:
    """A curve against time since onset: its points, and a 95 % band when it has one."""

    t: np.ndarray
    value: np.ndarray
    low: np.ndarray | None = None
    high: np.ndarray | None = None

    def at(self, t: float) -> float:
        return float(self.value[np.flatnonzero(self.t == t)[0]])


PerSubject = dict[str, dict[float, float]]  # subject → t → balanced accuracy


def ft_subject_curves() -> tuple[dict[str, PerSubject], set[str]]:
    """Return finger-tapping-2025's per-subject curves per scheme, and the six of good signal.

    L1 is the sweep's chosen configuration (``test/selected.csv``); L2b, L3b and L3 are the
    finger-schemes record, with balanced class weights, as it reports them."""
    curves: dict[str, PerSubject] = {scheme: defaultdict(dict) for scheme in SCHEMES}
    for row in read_rows(SWEEP_RECORD / "test" / "selected.csv"):
        if row["pool"] == OVERALL and row["scheme"] == "L1":
            if row["configuration"] != CHOSEN:
                raise ValueError(f"The overall choice is {row['configuration']}, not {CHOSEN}")
            curves["L1"][row["subject"]][float(row["t_seconds"])] = float(row["balanced_accuracy"])
    included = set()
    for row in read_rows(FINGER_RECORD / "curves-schemes.csv"):
        if row["included"] == "yes":
            included.add(row["subject"])
        if row["scheme"] != "L1" and row["weights"] == "balanced":
            curves[row["scheme"]][row["subject"]][float(row["t_seconds"])] = float(
                row["balanced_accuracy"]
            )
    return {scheme: dict(found) for scheme, found in curves.items()}, included


def group_curve(per_subject: PerSubject, subjects: Iterable[str]) -> Curve:
    """Return the subjects' mean curve over ``TIMES`` with its t-based 95 % CI."""
    chosen = sorted(subjects)
    summaries = [summarize([per_subject[s][t] for s in chosen]) for t in TIMES]
    return Curve(
        TIMES.copy(),
        np.array([s.mean for s in summaries]),
        np.array([s.ci_low for s in summaries]),
        np.array([s.ci_high for s in summaries]),
    )


def subject_objectives(per_subject: PerSubject) -> dict[str, float]:
    """Return each subject's mean balanced accuracy over t = 1–10 s."""
    low, high = OBJECTIVE_SECONDS
    return {
        subject: float(np.mean([v for t, v in curve.items() if low <= t <= high]))
        for subject, curve in per_subject.items()
    }


def own_curves() -> dict[str, Curve]:
    """Return the own recording's curves under the chosen configuration, by curve name
    (``"L1"``, ``"L1 matched"``, …), with the record's bootstrap band over trials."""
    rows = defaultdict(list)
    for row in read_rows(OWN_RECORD / "curves-schemes.csv"):
        if row["configuration"] == "chosen":
            rows[row["curve"]].append(row)
    curves = {}
    for name, found in rows.items():
        found.sort(key=lambda row: float(row["t_seconds"]))
        curves[name] = Curve(
            np.array([float(row["t_seconds"]) for row in found]),
            np.array([float(row["balanced_accuracy"]) for row in found]),
            np.array([float(row["ci_low"]) for row in found]),
            np.array([float(row["ci_high"]) for row in found]),
        )
    return curves


@dataclass(frozen=True, slots=True)
class Configuration:
    """One configuration of the sweep, as F3a plots it."""

    model: str
    configuration: str
    test_objective: float
    window_seconds: float
    group_delay_seconds: float | None
    total_delay_seconds: float | None

    @property
    def plotted_delay(self) -> float:
        """Total delay; W/2 for a linear detrend, whose group delay isn't known."""
        if self.total_delay_seconds is None:
            return self.window_seconds / 2
        return self.total_delay_seconds


def specification() -> list[Configuration]:
    """Return every configuration of the sweep's test (``specification.csv``)."""
    result = []
    for row in read_rows(SWEEP_RECORD / "specification.csv"):
        known = row["group_delay_known"] == "True"
        result.append(
            Configuration(
                row["model"],
                row["configuration"],
                float(row["test_objective_all"]),
                float(row["window_seconds"]),
                float(row["group_delay_seconds"]) if known else None,
                float(row["total_delay_seconds"]) if known else None,
            )
        )
    return result


@dataclass(frozen=True, slots=True)
class ModelComparison:
    """A model's chosen configuration minus the overall choice, the 22, mean over 1–10 s."""

    model: str
    mean: float
    ci_low: float
    ci_high: float
    p_holm: float

    @property
    def survives_holm(self) -> bool:
        return self.p_holm < HOLM_ALPHA


def model_comparisons() -> list[ModelComparison]:
    """Return the sweep's model comparisons for the 22 (``comparisons.csv``)."""
    result = []
    for row in read_rows(SWEEP_RECORD / "comparisons.csv"):
        if row["group"] != "all" or not row["comparison"].endswith(" minus overall"):
            continue
        result.append(
            ModelComparison(
                row["comparison"].removesuffix(" minus overall"),
                float(row["mean"]),
                float(row["ci_low"]),
                float(row["ci_high"]),
                float(row["p_holm"]),
            )
        )
    return result


# --------------------------------------------------------------------------------------------
# Checks: every plotted value against the records' own numbers


class Checks:
    """Collects comparisons with the records; ``finish`` fails when any differs."""

    def __init__(self) -> None:
        self.passed: list[str] = []
        self.failed: list[str] = []

    def close(self, what: str, got: float, expected: float, tolerance: float = 1e-9) -> None:
        line = f"{what}: {got:.6f} against {expected:.6f}"
        (self.passed if abs(got - expected) <= tolerance else self.failed).append(line)

    def same(self, what: str, got: object, expected: object) -> None:
        line = f"{what}: {got} against {expected}"
        (self.passed if got == expected else self.failed).append(line)

    def finish(self) -> None:
        if self.failed:
            raise SystemExit(
                "These values don't match their records; nothing was written:\n  "
                + "\n  ".join(self.failed)
            )


def check_f2(checks: Checks, ft: Mapping[str, PerSubject], included: set[str]) -> None:
    """F2's values against the sweep, finger-schemes and own-recording records."""
    sweep_curve = {float(row["t_seconds"]): row for row in read_rows(SWEEP_RECORD / "curve.csv")}
    for group, subjects in (("all", set(ft["L1"])), ("included", included)):
        curve = group_curve(ft["L1"], subjects)
        for t, value in zip(curve.t, curve.value, strict=True):
            expected = float(sweep_curve[t][f"overall_{group}"])
            checks.close(f"F2 L1 {group} at t = {t:g} s (sweep curve.csv)", value, expected)
    summary = {
        (row["group"], row["metric"]): row
        for row in read_rows(SWEEP_RECORD / "summary.csv")
        if row["pool"] == OVERALL
    }
    finger = {
        (row["group"], row["scheme"], row["quantity"]): row
        for row in read_rows(FINGER_RECORD / "comparisons.csv")
        if row["weights"] == "balanced" and row["quantity"] == "objective"
    }
    sweep_macros = read_macros(SWEEP_RECORD / "numbers.tex")
    for scheme in SCHEMES:
        objectives = subject_objectives(ft[scheme])
        for group, subjects in (("all", set(objectives)), ("included", included)):
            stats = summarize([objectives[s] for s in sorted(subjects)])
            if scheme == "L1":
                row, source = summary[(group, "objective")], "sweep summary.csv"
            else:
                finger_group = "good" if group == "included" else group
                row, source = finger[(finger_group, scheme, "objective")], "finger comparisons.csv"
            what = f"F2 {scheme} {group}, mean over 1–10 s ({source})"
            checks.close(what, stats.mean, float(row["mean"]))
            checks.close(f"{what}, CI low", stats.ci_low, float(row["ci_low"]))
            checks.close(f"{what}, CI high", stats.ci_high, float(row["ci_high"]))
    l1 = summarize(list(subject_objectives(ft["L1"]).values())).mean
    checks.same(
        "F2 L1, the 22 (\\sweepChosenAllObjectiveMean)",
        f"{l1:.3f}",
        sweep_macros["sweepChosenAllObjectiveMean"],
    )
    checks.same("F2 subjects", len(ft["L1"]), 22)
    checks.same("F2 good-signal subjects", sorted(included), ["01", "05", "06", "09", "11", "20"])

    own = own_curves()
    comparisons = {
        (row["curve"], row["quantity"]): float(row["value"])
        for row in read_rows(OWN_RECORD / "comparisons.csv")
        if row["configuration"] == "chosen" and row["quantity"] == "objective"
    }
    low, high = OBJECTIVE_SECONDS
    for name, curve in own.items():
        inside = (curve.t >= low) & (curve.t <= high)
        checks.close(
            f"F2 own {name}, mean over 1–10 s (own comparisons.csv)",
            float(curve.value[inside].mean()),
            comparisons[(name, "objective")],
        )
        checks.same(f"F2 own {name} times", list(curve.t), list(TIMES))
        assert curve.low is not None and curve.high is not None
        checks.same(
            f"F2 own {name}: the band holds the curve",
            bool(np.all((curve.low <= curve.value) & (curve.value <= curve.high))),
            True,
        )


def check_f3(
    checks: Checks, configurations: Sequence[Configuration], comparisons: Sequence[ModelComparison]
) -> None:
    """F3's values against the sweep record's per-subject objectives and its text."""
    per_configuration: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    for row in read_rows(SWEEP_RECORD / "test" / "objectives.csv"):
        per_configuration[(row["model"], row["configuration"])][row["subject"]] = float(
            row["objective"]
        )
    mismatched = 0
    for item in configurations:
        subjects = per_configuration[(item.model, item.configuration)]
        if (
            len(subjects) != 22
            or abs(np.mean(list(subjects.values())) - item.test_objective) > 1e-9
        ):
            mismatched += 1
        if item.total_delay_seconds is not None:
            assert item.group_delay_seconds is not None
            expected = item.group_delay_seconds + item.window_seconds / 2
            if abs(item.total_delay_seconds - expected) > 1e-9:
                mismatched += 1
    checks.same("F3a configurations", len(configurations), 1256)
    checks.same("F3a objectives and delays that differ from objectives.csv", mismatched, 0)
    values = np.array([item.test_objective for item in configurations])
    checks.same(
        "F3a min, median, max (the record's text)",
        tuple(f"{v:.3f}" for v in (values.min(), np.median(values), values.max())),
        SPECIFICATION_RANGE,
    )
    macros = read_macros(SWEEP_RECORD / "numbers.tex")
    for label, model, configuration in (
        ("Chosen", CHOSEN_MODEL, CHOSEN),
        ("Default", DEFAULT_MODEL, DEFAULT),
    ):
        item = find_configuration(configurations, model, configuration)
        checks.same(
            f"F3a {label.lower()} (\\sweep{label}AllObjectiveMean)",
            f"{item.test_objective:.3f}",
            macros[f"sweep{label}AllObjectiveMean"],
        )

    chosen = {
        row["pool"]: row["configuration"] for row in read_rows(SWEEP_RECORD / "test" / "chosen.csv")
    }
    overall = per_configuration[(CHOSEN_MODEL, chosen[OVERALL])]
    checks.same("F3b overall choice", chosen[OVERALL], CHOSEN)
    for comparison in comparisons:
        own = per_configuration[(comparison.model, chosen[comparison.model])]
        stats = summarize([own[s] - overall[s] for s in sorted(overall)])
        what = f"F3b {comparison.model} minus overall"
        checks.close(f"{what}, mean (comparisons.csv)", stats.mean, comparison.mean)
        checks.close(f"{what}, CI low", stats.ci_low, comparison.ci_low)
        checks.close(f"{what}, CI high", stats.ci_high, comparison.ci_high)
    survivors = sorted(c.model for c in comparisons if c.survives_holm)
    checks.same(
        "F3b comparisons that survive Holm (the record's text)",
        survivors,
        ["minirocket", "riemann"],
    )


def find_configuration(
    configurations: Sequence[Configuration], model: str, configuration: str
) -> Configuration:
    found = [c for c in configurations if c.model == model and c.configuration == configuration]
    if len(found) != 1:
        raise ValueError(f"{len(found)} configurations {model} {configuration}; expected 1")
    return found[0]


# --------------------------------------------------------------------------------------------
# F4's delays


@dataclass(frozen=True, slots=True)
class Delays:
    """One configuration's pipeline delays in s."""

    filter_seconds: float
    half_window_seconds: float

    @property
    def total_seconds(self) -> float:
        return self.filter_seconds + self.half_window_seconds


def delays(preset: Preset, window_seconds: float) -> Delays:
    """Return the preset's filter delay at 0.1 Hz (``frequency_response``) and half the window,
    at finger-tapping-2025's rate."""
    delay = preset_delays(preset, PipelineContext((), FT_RATE_HZ)).chain.at_reference_seconds
    return Delays(float(delay), window_seconds / 2)


def f4_delays(checks: Checks, configurations: Sequence[Configuration]) -> dict[str, Delays]:
    """Return the chosen and the default configuration's delays, checked against the sweep's
    ``specification.csv`` and the records' totals."""
    result = {}
    for label, preset, model, configuration in (
        ("Chosen", SWEEP, CHOSEN_MODEL, CHOSEN),
        ("Default", REFERENCE, DEFAULT_MODEL, DEFAULT),
    ):
        item = find_configuration(configurations, model, configuration)
        found = delays(preset, item.window_seconds)
        assert item.group_delay_seconds is not None and item.total_delay_seconds is not None
        checks.close(
            f"F4 {label.lower()} filter delay (specification.csv)",
            found.filter_seconds,
            item.group_delay_seconds,
        )
        checks.close(
            f"F4 {label.lower()} total delay (specification.csv)",
            found.total_seconds,
            item.total_delay_seconds,
        )
        checks.same(
            f"F4 {label.lower()} total, rounded (the records' text)",
            f"{found.total_seconds:.1f}",
            RECORD_TOTALS[label],
        )
        result[label] = found
    return result


def delay_macros(found: Mapping[str, Delays]) -> str:
    """Return ``numbers.tex``: each delay in s to one decimal, as the paper gives them."""
    lines = ["% Generated by tools.figures.make_figures from frequency_response; don't edit."]
    for label, item in found.items():
        for part, value in (
            ("Filter", item.filter_seconds),
            ("HalfWindow", item.half_window_seconds),
            ("Total", item.total_seconds),
        ):
            lines.append(f"\\newcommand{{\\delay{label}{part}}}{{{value:.1f}}}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------
# T2: rest vs tap under each shortcut, every number a record macro

T2_COLUMNS = (("Objective", "1--10\\,s"), ("AtThree", "3\\,s"), ("AtSix", "6\\,s"))
T2_REGIMES = (
    ("Causal replay", "regimesCausal", None),
    ("Zero-phase filter", "regimesZeroPhase", "regimesZeroPhaseGain"),
    ("Random $k$-fold", "regimesKFold", "regimesKFoldGain"),
    ("Both", "regimesBoth", "regimesBothGain"),
)
T2_SELECTION = (
    ("Test gain", "sweepSelectionTestGain"),
    ("Development gain", "sweepSelectionDevGain"),
)
T2_OPTIMISM = "sweepSelectionOptimism"
T2_FOOTNOTE = "regimesKFoldRunTwoGainAllObjectiveMean"


def t2_table(macros: Mapping[str, str], checks: Checks) -> str:
    """Return T2's ``tabular``; fail (through ``checks``) when a macro it names is missing."""

    def name(prefix: str, column: str, stat: str, group: str = "All") -> str:
        full = f"{prefix}{group}{column}{stat}"
        checks.same(f"T2 macro \\{full} exists", full in macros, True)
        return full

    def value(full: str) -> float:
        return float(macros.get(full, "nan"))

    def mean_cell(mean: str, *, signed: bool = False, bold: bool = False) -> str:
        sign = "+" if signed and value(mean) >= 0 else ""
        number = f"{sign}\\{mean}"
        return f"$\\mathbf{{{number}}}$" if bold else f"${number}$"

    def ci_cell(low: str, high: str) -> str:
        return f"{{\\scriptsize$[\\{low}, \\{high}]$}}"

    regime_names = {
        column: [
            (difference, name(difference, column, "Mean"))
            for _, _, difference in T2_REGIMES
            if difference
        ]
        + [(T2_OPTIMISM, name(T2_OPTIMISM, column, "Mean", ""))]
        for column, _ in T2_COLUMNS
    }
    largest = {
        column: max(found, key=lambda item: value(item[1]))[0]
        for column, found in regime_names.items()
    }

    def row(label: str, prefix: str, group: str = "All", signed: bool = False) -> str:
        """The means on one line, their CIs in small type on the line below."""
        means = [
            mean_cell(
                name(prefix, column, "Mean", group),
                signed=signed,
                bold=signed and largest[column] == prefix,
            )
            for column, _ in T2_COLUMNS
        ]
        intervals = [
            ci_cell(name(prefix, column, "CiLow", group), name(prefix, column, "CiHigh", group))
            for column, _ in T2_COLUMNS
        ]
        return (
            f"{label} & " + " & ".join(means) + " \\\\\n & " + " & ".join(intervals) + " \\\\[1pt]"
        )

    checks.same(f"T2 macro \\{T2_FOOTNOTE} exists", T2_FOOTNOTE in macros, True)
    lines = [
        "% T2, generated by tools.figures.make_figures from the records' numbers.tex; don't edit.",
        "% Needs booktabs and the records' numbers.tex files loaded.",
        "\\footnotesize",
        "\\setlength{\\tabcolsep}{3pt}",
        "\\begin{tabular}{@{}lccc@{}}",
        "\\toprule",
        " & \\multicolumn{3}{c}{Balanced accuracy, mean [95\\,\\% CI]} \\\\",
        "\\cmidrule(l){2-4}",
        " & " + " & ".join(f"{header}" for _, header in T2_COLUMNS) + " \\\\",
        "\\midrule",
        "\\multicolumn{4}{@{}l}{\\emph{Open-access dataset, 22 subjects}} \\\\",
    ]
    for label, prefix, difference in T2_REGIMES:
        lines.append(row(label, prefix))
        if difference:
            lines.append(row("\\quad $-$ causal", difference, signed=True))
    lines += [
        "\\midrule",
        "\\multicolumn{4}{@{}l}{\\emph{Selection on its own data, 16 subjects; gain over default}}"
        " \\\\",
    ]
    for label, prefix in T2_SELECTION:
        lines.append(row(label, prefix, group="", signed=True))
    lines += [
        row("\\quad development $-$ test", T2_OPTIMISM, group="", signed=True),
        "\\bottomrule",
        "\\multicolumn{4}{@{}p{\\columnwidth}@{}}{\\scriptsize Differences are paired, per "
        "subject: each shortcut minus causal replay, and the development gain minus the test gain."
        " The largest difference in each column is in bold. Random $k$-fold scores both runs'"
        f" trials; on run~2's trials alone it adds ${{+}}\\{T2_FOOTNOTE}$ over 1--10\\,s.}} \\\\",
        "\\end{tabular}",
    ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------
# Drawing


def label(
    ax: plt.Axes, x: float, y: float, text: str, colour: str, dy: float = 0.0, **kwargs: object
) -> None:
    """Write a line's label at its right end, ``dy`` points above (below when negative)."""
    ax.annotate(
        text,
        (x, y),
        xytext=(-1, dy),
        textcoords="offset points",
        ha="right",
        va="bottom" if dy >= 0 else "top",
        color=colour,
        fontsize=7,
        **kwargs,
    )


# Each panel's label offsets in points, (FT mean, own), chosen so labels don't overlap the lines.
F2_LABEL_DY = {"L1": (-9, 14), "L2b": (3, -3), "L3b": (3, -3), "L3": (-6, 4)}


def draw_f2(ft: Mapping[str, PerSubject], included: set[str]) -> plt.Figure:
    own = own_curves()
    fig, axes = plt.subplots(1, 4, figsize=(FULL_WIDTH_IN, 2.0), sharey=True, layout="constrained")
    fig.get_layout_engine().set(w_pad=0.02, h_pad=0.02, wspace=0.04)
    for ax, scheme in zip(axes, SCHEMES, strict=True):
        ax.axvspan(-5, 0, color=SHADE, lw=0, zorder=0)
        ax.axvline(0, color=GUIDE, lw=0.6, zorder=1)
        ax.axhline(CHANCE[scheme], color=GUIDE, lw=0.6, ls=(0, (3, 2)), zorder=1)

        everyone = group_curve(ft[scheme], set(ft[scheme]))
        six = group_curve(ft[scheme], included)
        mine = own[scheme]
        ax.fill_between(mine.t, mine.low, mine.high, color=OWN_COLOUR, alpha=0.14, lw=0, zorder=2)
        ax.fill_between(
            everyone.t, everyone.low, everyone.high, color=FT_COLOUR, alpha=0.18, lw=0, zorder=2
        )
        ax.plot(six.t, six.value, color=FT_COLOUR, lw=0.6, zorder=3)
        if scheme in MATCHED:
            matched = own[f"{scheme} matched"]
            ax.plot(matched.t, matched.value, color=OWN_COLOUR, lw=0.9, ls=(0, (3, 1.5)), zorder=4)
        ax.plot(mine.t, mine.value, color=OWN_COLOUR, lw=1.1, marker="o", ms=2.2, mew=0, zorder=5)
        ax.plot(everyone.t, everyone.value, color=FT_COLOUR, lw=1.5, zorder=6)

        ft_dy, own_dy = F2_LABEL_DY[scheme]
        end = TIMES[-1]
        if scheme == "L1":
            label(ax, end, everyone.value[-1], "Open-access dataset", FT_COLOUR, ft_dy)
            label(ax, end, mine.value[-1], "Varied-order recording", OWN_COLOUR, own_dy)
        else:
            label(ax, end, everyone.value[-1], "open-access", FT_COLOUR, ft_dy)
        if scheme in ("L2b", "L3b"):
            label(ax, end, mine.value[-1], "varied-order", OWN_COLOUR, own_dy)
        elif scheme == "L3":
            # At the right end the six's thin line runs through the own recording's lines, so
            # they are labelled before onset, where nothing else is above them.
            ax.annotate(
                "varied-order",
                (-5.0, mine.value[0]),
                xytext=(2, 9),
                textcoords="offset points",
                ha="left",
                va="bottom",
                color=OWN_COLOUR,
                fontsize=7,
            )
        ax.set_title(TITLES[scheme], loc="left", linespacing=1.0)
        ax.set_xlim(-5, 10)
        ax.set_xticks([-5, 0, 5, 10])
        ax.set_ylim(0, 1)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_yticklabels(["0", "0.25", "0.5", "0.75", "1"])
    # The labels only the first panel and the matched panels need.
    first = axes[0]
    six = group_curve(ft["L1"], included)
    first.annotate(
        "good-signal",
        (5.0, six.at(5.0)),
        xytext=(0, 3),
        textcoords="offset points",
        ha="center",
        va="bottom",
        color=FT_COLOUR,
        fontsize=7,
    )
    # (panel, scheme, t, offset in points): over the matched line, clear of the other lines.
    for ax, scheme, x, dy in ((axes[0], "L1", -2.0, 4), (axes[3], "L3", -1.5, 10)):
        matched = own[f"{scheme} matched"]
        ax.annotate(
            "matched",
            (x, matched.at(x) if x in matched.t else float(np.interp(x, matched.t, matched.value))),
            xytext=(0, dy),
            textcoords="offset points",
            ha="center",
            va="bottom",
            color=OWN_COLOUR,
            fontsize=7,
        )
    axes[0].set_ylabel("Balanced accuracy")
    fig.supxlabel("Time from onset (s)", fontsize=8)
    return fig


def draw_f3(
    configurations: Sequence[Configuration], comparisons: Sequence[ModelComparison]
) -> plt.Figure:
    fig, (top, bottom) = plt.subplots(
        2,
        1,
        figsize=(COLUMN_WIDTH_IN, 4.2),
        layout="constrained",
        gridspec_kw={"height_ratios": (1.25, 1)},
    )
    known = [c for c in configurations if c.total_delay_seconds is not None]
    detrend = [c for c in configurations if c.total_delay_seconds is None]
    top.axhline(0.5, color=GUIDE, lw=0.6, ls=(0, (3, 2)), zorder=1)
    top.scatter(
        [c.plotted_delay for c in known],
        [c.test_objective for c in known],
        s=5,
        color=POINT_GREY,
        lw=0,
        alpha=0.7,
        zorder=2,
    )
    top.scatter(
        [c.plotted_delay for c in detrend],
        [c.test_objective for c in detrend],
        s=7,
        marker="^",
        facecolor="none",
        edgecolor=GUIDE,
        lw=0.5,
        zorder=2,
    )
    for text, model, configuration, marker, offset in (
        ("chosen", CHOSEN_MODEL, CHOSEN, "o", (-6, 6)),
        ("default", DEFAULT_MODEL, DEFAULT, "s", (6, 6)),
    ):
        item = find_configuration(configurations, model, configuration)
        top.scatter(
            [item.plotted_delay],
            [item.test_objective],
            s=22,
            marker=marker,
            color=FT_COLOUR,
            edgecolor="white",
            lw=0.6,
            zorder=4,
        )
        top.annotate(
            text,
            (item.plotted_delay, item.test_objective),
            xytext=offset,
            textcoords="offset points",
            ha="right" if offset[0] < 0 else "left",
            va="bottom",
            color=FT_COLOUR,
            fontsize=7,
        )
    if detrend:
        # In the empty lower-right corner: the triangles' meaning, written out.
        top.text(
            0.99,
            0.02,
            "△ linear detrend: delay unknown, placed at $W/2$",
            transform=top.transAxes,
            ha="right",
            va="bottom",
            color=MUTED,
            fontsize=7,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.5},
        )
    top.set_ylim(0.455, 0.71)
    top.set_xlabel("Total delay: filter at 0.1 Hz + $W/2$ (s)")
    top.set_ylabel("Balanced accuracy, mean over 1–10 s")
    top.set_xlim(left=0)
    top.text(-0.02, 1.0, "(a)", transform=top.transAxes, ha="right", va="bottom", fontsize=8)

    ordered = sorted(comparisons, key=lambda c: c.mean)
    rows = [*ordered]
    positions = np.arange(len(rows) + 1)
    bottom.axvline(0, color=GUIDE, lw=0.6, zorder=1)
    for y, comparison in zip(positions[:-1], rows, strict=True):
        bottom.plot(
            [comparison.ci_low, comparison.ci_high],
            [y, y],
            color=FT_COLOUR,
            lw=1.0,
            solid_capstyle="butt",
            zorder=2,
        )
        filled = comparison.survives_holm
        bottom.scatter(
            [comparison.mean],
            [y],
            s=18,
            color=FT_COLOUR if filled else "white",
            edgecolor=FT_COLOUR,
            lw=0.9,
            zorder=3,
        )
    bottom.scatter([0], [positions[-1]], s=18, marker="D", color=INK, lw=0, zorder=3)
    names = [MODEL_NAMES[c.model] + (" *" if c.survives_holm else "") for c in rows] + [
        f"{MODEL_NAMES[CHOSEN_MODEL]} (the choice)"
    ]
    bottom.set_yticks(positions)
    bottom.set_yticklabels(names)
    bottom.tick_params(axis="y", length=0)
    bottom.spines["left"].set_visible(False)
    bottom.set_ylim(-0.6, positions[-1] + 0.6)
    bottom.set_xlabel("Difference from the choice")
    # Top right, level with "(b)" and above the rows, so it touches no CI.
    bottom.text(
        1.0,
        1.0,
        "filled, *: Holm $p$ < 0.05",
        transform=bottom.transAxes,
        ha="right",
        va="bottom",
        fontsize=7,
        color=MUTED,
    )
    bottom.text(-0.02, 1.0, "(b)", transform=bottom.transAxes, ha="right", va="bottom", fontsize=8)
    return fig


def save(fig: plt.Figure, folder: Path, stem: str) -> list[Path]:
    """Write the figure as a PDF with embedded TrueType fonts and as a PNG preview."""
    folder.mkdir(parents=True, exist_ok=True)
    pdf, png = folder / f"{stem}.pdf", folder / f"{stem}.png"
    fig.savefig(pdf, metadata={"CreationDate": None, "Creator": None, "Producer": None})
    fig.savefig(png, dpi=300, metadata={"Software": None})
    plt.close(fig)
    return [pdf, png]


# --------------------------------------------------------------------------------------------


def make(
    figures: Path = FIGURES,
    tables: Path = TABLES,
    report: Callable[[str], None] = print,
    *,
    verbose: bool = False,
) -> list[Path]:
    """Check everything against the records, then write the figures, T2 and the delays.
    Return the written paths. Raise ``SystemExit`` before writing when a check fails."""
    plt.rcParams.update(STYLE)
    checks = Checks()
    ft, included = ft_subject_curves()
    configurations = specification()
    comparisons = model_comparisons()
    check_f2(checks, ft, included)
    check_f3(checks, configurations, comparisons)
    found_delays = f4_delays(checks, configurations)
    macros = read_macros(REGIMES_RECORD / "numbers.tex") | read_macros(SWEEP_RECORD / "numbers.tex")
    table = t2_table(macros, checks)
    checks.finish()
    if verbose:
        for line in checks.passed:
            report(f"  {line}")
    report(f"{len(checks.passed)} checks against the records passed.")

    written = save(draw_f2(ft, included), figures, "f2-time")
    written += save(draw_f3(configurations, comparisons), figures, "f3-sweep")
    figures.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    numbers = figures / "numbers.tex"
    numbers.write_text(delay_macros(found_delays), encoding="utf-8", newline="\n")
    t2 = tables / "t2-regimes.tex"
    t2.write_text(table, encoding="utf-8", newline="\n")
    return [*written, numbers, t2]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--figures", type=Path, default=FIGURES)
    parser.add_argument("--tables", type=Path, default=TABLES)
    parser.add_argument("--verbose", action="store_true", help="print every check")
    parsed = parser.parse_args(argv)
    written = make(parsed.figures, parsed.tables, verbose=parsed.verbose)
    for path in written:
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
