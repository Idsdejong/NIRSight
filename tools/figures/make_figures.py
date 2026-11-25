"""The paper's figures F2 and F4, table T2 and the generated macros, from the experiment records.

Reads only committed record data under ``reports/experiments/data/`` (``curves.csv``, which git
ignores, isn't needed), checks that what it plots and writes reproduces the records' own numbers,
and stops without writing anything when one doesn't. Writes:

- ``reports/figures/f2-time.pdf`` (and ``.png``): balanced accuracy against time from onset.
  Panel (a): the open-access dataset under causal replay and the offline-only methods
  (zero-phase filtering, random k-fold, both). Panel (b): causal replay over the trial orders:
  the open-access dataset (all 22 and the good-signal six), and the own subject's fixed-order
  recording, predictable-order recording with its matched control, and balanced-order
  recording.
- ``reports/figures/f4-sweep.pdf`` (and ``.png``): the RQ4 sweep, drawn by ``rq4_figure`` from
  the sweep record; its fair results, the open-access choice's filter delay and the resolution
  differences are checked against the record's macros.
- ``reports/figures/numbers.tex``: the group mean curves' values (``\\curve…``); the
  balanced-order record's state
  (``\\balIsStandIn``, and ``\\balOutcome`` or the stand-in aliases ``\\bal…`` → ``\\pred…``);
  and the fixed-order record's (``\\fixIsStandIn``, and ``\\fixOutcome`` or the aliases
  ``\\fix…`` → ``\\pred…``, the matched control's left out).
- ``reports/tables/t2-regimes.tex``: rest vs tap under each method and trial order, every number
  a macro.

While the balanced-order or the fixed-order record doesn't exist, its line in F2b and its row in
T2 show the predictable-order record's rest vs tap, marked as a stand-in.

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
from matplotlib.transforms import Affine2D, ScaledTranslation  # noqa: E402

from tools.experiments.subject_statistics import summarize  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
RECORDS = REPO_ROOT / "reports" / "experiments" / "data"
SWEEP_RECORD = RECORDS / "rq4-sweep"
FINGER_RECORD = RECORDS / "finger-schemes-fixed-order"
REGIMES_RECORD = RECORDS / "offline-regimes-rest-vs-tap"
PREDICTABLE_RECORD = RECORDS / "own-recording-predictable"
BALANCED_RECORD = RECORDS / "own-recording-balanced"
FIXED_RECORD = RECORDS / "own-recording-fixed-order"
FIGURES = REPO_ROOT / "reports" / "figures"
TABLES = REPO_ROOT / "reports" / "tables"

CHOSEN = ("logistic", "d3db289f1a")  # the sweep's open-access choice: (model, configuration)
OVERALL = "overall"  # the pool of the open-access choice in the sweep's chosen.csv
TIMES = np.arange(-5.0, 11.0)  # F2's x: seconds from onset
OBJECTIVE_SECONDS = (1.0, 10.0)  # the mean over t = 1–10 s
BEFORE_ONSET_SECONDS = (-5.0, -1.0)  # the mean before onset
PEAK_SECONDS = (0.0, 10.0)  # where the peak is looked for
CHANCE = 0.5  # rest vs tap
GOOD_SIGNAL = ["01", "05", "06", "09", "11", "20"]
HOLM_ALPHA = 0.05
# F4's datasets: the sweep record's unit, its macro word and its fair result's macro.
SWEEP_UNITS = (
    ("open-test", "Open", "sweepChosenAllObjectiveMean"),
    ("own-balanced", "Balanced", "sweepBalancedNestedObjectiveMean"),
    ("own-fixed", "Fixed", "sweepFixedNestedObjectiveMean"),
)

# The offline-regimes record's regimes: macro word and the name in its CSVs.
REGIMES = (("Causal", "causal"), ("ZeroPhase", "zero_phase"), ("KFold", "kfold"), ("Both", "both"))
# The groups: macro word and the name in over-time.csv.
GROUPS = (("All", "all"), ("Good", "good"))
# The own records' curves that F2 and T2 use: name in the CSVs and macro word.
OWN_CURVES = {"L1": "LOne", "L1 matched": "LOneMatched"}
# The fixed-order record has no matched control: rest vs tap only.
FIXED_CURVES = ("L1",)

# Okabe–Ito colours, each with one meaning in every figure (all pass the CVD and contrast checks
# on white): the dataset. The method or the trial order is the line style or the marker.
FT_COLOUR = "#0072B2"  # the open-access dataset, finger-tapping-2025
OWN_COLOUR = "#D55E00"  # the own subject's predictable-order recording
BALANCED_COLOUR = "#009E73"  # the own subject's balanced-order recording
FIXED_COLOUR = "#CC79A7"  # the own subject's fixed-order recording
KFOLD_COLOUR = "#333333"  # random k-fold on the open-access dataset
INK = "#1a1a1a"
MUTED = "#555555"
GUIDE = "#8c8c8c"
SHADE = "#efefef"
DASHED = (0, (4, 1.5))

FULL_WIDTH_IN = 7.16
COLUMN_WIDTH_IN = 3.5
F2_HEIGHT_IN = 2.3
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
    """A curve against time from onset: its points, and a 95 % band when it has one."""

    t: np.ndarray
    value: np.ndarray
    low: np.ndarray | None = None
    high: np.ndarray | None = None

    def at(self, t: float) -> float:
        return float(self.value[np.flatnonzero(self.t == t)[0]])

    def mean_over(self, span: tuple[float, float]) -> float:
        inside = (self.t >= span[0]) & (self.t <= span[1])
        return float(self.value[inside].mean())

    def peak(self) -> tuple[float, float]:
        """The highest value over t = 0–10 s and its time, the first on a tie."""
        inside = np.flatnonzero((self.t >= PEAK_SECONDS[0]) & (self.t <= PEAK_SECONDS[1]))
        best = inside[int(np.argmax(self.value[inside]))]
        return float(self.value[best]), float(self.t[best])


PerSubject = dict[str, dict[float, float]]  # subject → t → balanced accuracy


def regime_subject_curves(record: Path) -> tuple[dict[str, PerSubject], set[str]]:
    """Return the offline-regimes record's per-subject curves per regime (by CSV name), and the
    subjects of good signal."""
    curves: dict[str, PerSubject] = defaultdict(lambda: defaultdict(dict))
    included = set()
    for row in read_rows(record / "curves-regimes.csv"):
        if row["included"] == "yes":
            included.add(row["subject"])
        curves[row["regime"]][row["subject"]][float(row["t_seconds"])] = float(
            row["balanced_accuracy"]
        )
    return {regime: dict(found) for regime, found in curves.items()}, included


def thumb_subject_curves(record: Path) -> tuple[PerSubject, set[str]]:
    """Return the finger-schemes record's per-subject thumb-vs-other curves (L2b, balanced class
    weights), and the subjects of good signal."""
    curves: PerSubject = defaultdict(dict)
    included = set()
    for row in read_rows(record / "curves-schemes.csv"):
        if row["included"] == "yes":
            included.add(row["subject"])
        if row["scheme"] == "L2b" and row["weights"] == "balanced":
            curves[row["subject"]][float(row["t_seconds"])] = float(row["balanced_accuracy"])
    return dict(curves), included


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


def own_curves(record: Path) -> dict[str, Curve]:
    """Return an own recording's curves under the chosen configuration, by curve name
    (``"L1"``, ``"L1 matched"``, …), with the record's bootstrap band over trials."""
    rows = defaultdict(list)
    for row in read_rows(record / "curves-schemes.csv"):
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


def balanced_exists(record: Path) -> bool:
    """Whether the balanced-order record has been committed."""
    return (record / "numbers.tex").exists()


def balanced_outcome(record: Path) -> str:
    """Return the balanced-order recording's outcome from its ``comparisons.csv``: ``"A"`` when
    rest vs tap's rise (chosen configuration: the mean over t = 1–10 s minus the level before
    onset, t = −5 to −1 s) survives Holm and its 95 % CI lies above zero, otherwise ``"B"``.
    Raise when that row or its Holm p is missing."""
    rows = [
        row
        for row in read_rows(record / "comparisons.csv")
        if row["configuration"] == "chosen" and row["curve"] == "L1" and row["quantity"] == "rise"
    ]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} chosen L1 rise rows in {record}; expected 1")
    if not rows[0]["p_holm"]:
        raise ValueError(f"The chosen L1 rise row in {record} has no Holm p")
    detected = float(rows[0]["p_holm"]) < HOLM_ALPHA and float(rows[0]["ci_low"]) > 0
    return "A" if detected else "B"


_PRED_NAME = re.compile(r"\\newcommand\{\\pred([A-Za-z]+)\}")


def balanced_macros(predictable: Path, balanced: Path) -> str:
    """Return the ``numbers.tex`` lines that mark the balanced-order record's state.

    Without the record: ``\\balIsStandIn`` is 1 and every ``\\pred…`` macro of the
    predictable-order record gets an alias ``\\bal…``. With it: ``\\balIsStandIn`` is 0 and
    ``\\balOutcome`` gives the outcome; the paper then inputs the record's own ``\\bal…``."""
    if not balanced_exists(balanced):
        rests = _PRED_NAME.findall((predictable / "numbers.tex").read_text(encoding="utf-8"))
        lines = ["\\newcommand{\\balIsStandIn}{1}"]
        lines += [f"\\newcommand{{\\bal{rest}}}{{\\pred{rest}}}" for rest in rests]
    else:
        lines = [
            "\\newcommand{\\balIsStandIn}{0}",
            f"\\newcommand{{\\balOutcome}}{{{balanced_outcome(balanced)}}}",
        ]
    return "\n".join(lines) + "\n"


def fixed_exists(record: Path) -> bool:
    """Whether the fixed-order record has been committed."""
    return (record / "numbers.tex").exists()


def fixed_outcome(record: Path) -> str:
    """Return the fixed-order recording's outcome from its ``comparisons.csv``: ``"R"`` (the
    open-access dataset's pattern reproduces) when rest vs tap's level before onset (chosen
    configuration, the mean over t = −5 to −1 s) is below 0.50 with Holm p < 0.05, otherwise
    ``"N"``. Raise when that row or its Holm p is missing."""
    rows = [
        row
        for row in read_rows(record / "comparisons.csv")
        if row["configuration"] == "chosen"
        and row["curve"] == "L1"
        and row["quantity"] == "before_onset"
    ]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} chosen L1 before-onset rows in {record}; expected 1")
    if not rows[0]["p_holm"]:
        raise ValueError(f"The chosen L1 before-onset row in {record} has no Holm p")
    below = float(rows[0]["p_holm"]) < HOLM_ALPHA and float(rows[0]["value"]) < CHANCE
    return "R" if below else "N"


def fixed_macros(predictable: Path, fixed: Path) -> str:
    """Return the ``numbers.tex`` lines that mark the fixed-order record's state.

    Without the record: ``\\fixIsStandIn`` is 1 and every ``\\pred…`` macro of the
    predictable-order record but the matched control's (``…Matched…``; the fixed order has
    none) gets an alias ``\\fix…``. With it: ``\\fixIsStandIn`` is 0 and ``\\fixOutcome`` gives
    the outcome; the paper then inputs the record's own ``\\fix…``."""
    if not fixed_exists(fixed):
        rests = _PRED_NAME.findall((predictable / "numbers.tex").read_text(encoding="utf-8"))
        lines = ["\\newcommand{\\fixIsStandIn}{1}"]
        lines += [
            f"\\newcommand{{\\fix{rest}}}{{\\pred{rest}}}"
            for rest in rests
            if "Matched" not in rest
        ]
    else:
        lines = [
            "\\newcommand{\\fixIsStandIn}{0}",
            f"\\newcommand{{\\fixOutcome}}{{{fixed_outcome(fixed)}}}",
        ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------
# The group mean curves' values, as macros


GroupCurves = dict[tuple[str, str], Curve]  # (regime word, group word) → mean curve


def curve_values(groups: GroupCurves, thumb: Mapping[str, Curve]) -> dict[str, str]:
    """Return the ``\\curve…`` macros' values, by name, as ``numbers.tex`` writes them: fractions
    to three decimals, peak times in whole seconds."""
    values = {}
    for (regime, group), curve in groups.items():
        name = f"curve{regime}{group}"
        peak, peak_time = curve.peak()
        values[f"{name}BeforeOnset"] = f"{curve.mean_over(BEFORE_ONSET_SECONDS):.3f}"
        values[f"{name}AtZero"] = f"{curve.at(0.0):.3f}"
        values[f"{name}AtTwo"] = f"{curve.at(2.0):.3f}"
        values[f"{name}Peak"] = f"{peak:.3f}"
        values[f"{name}PeakTime"] = f"{peak_time:.0f}"
    for group, curve in thumb.items():
        values[f"curveThumb{group}AtZero"] = f"{curve.at(0.0):.3f}"
    return values


def lines_of(values: Mapping[str, str]) -> str:
    """Return the macros as ``\\newcommand`` lines."""
    return "".join(f"\\newcommand{{\\{name}}}{{{value}}}\n" for name, value in values.items())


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


def check_curves(
    checks: Checks,
    groups: GroupCurves,
    thumb: Mapping[str, Curve],
    values: Mapping[str, str],
) -> None:
    """The group mean curves against the offline-regimes record's ``over-time.csv`` and
    ``numbers.tex``, the sweep's ``curve.csv`` and macros, and the finger-schemes record's
    macros."""
    over_time = {
        (row["group"], row["regime"], float(row["t_seconds"])): row
        for row in read_rows(REGIMES_RECORD / "over-time.csv")
    }
    regime_names, group_names = dict(REGIMES), dict(GROUPS)
    for (regime, group), curve in groups.items():
        assert curve.low is not None and curve.high is not None
        for i, t in enumerate(curve.t):
            row = over_time[(group_names[group], regime_names[regime], t)]
            what = f"Curve {regime} {group} at t = {t:g} s (over-time.csv)"
            checks.close(what, curve.value[i], float(row["mean"]))
            checks.close(f"{what}, CI low", curve.low[i], float(row["ci_low"]))
            checks.close(f"{what}, CI high", curve.high[i], float(row["ci_high"]))

    sweep_curve = {
        (row["group"], float(row["t_seconds"])): row
        for row in read_rows(SWEEP_RECORD / "curve.csv")
    }
    for group, name in GROUPS:
        curve = groups[("Causal", group)]
        for t, value in zip(curve.t, curve.value, strict=True):
            what = f"Curve Causal {group} at t = {t:g} s (sweep curve.csv)"
            checks.close(what, value, float(sweep_curve[(name, t)]["mean"]))

    regimes = read_macros(REGIMES_RECORD / "numbers.tex")
    for (regime, group), curve in groups.items():
        for quantity, value in (
            ("Objective", curve.mean_over(OBJECTIVE_SECONDS)),
            ("AtThree", curve.at(3.0)),
            ("AtSix", curve.at(6.0)),
        ):
            name = f"regimes{regime}{group}{quantity}Mean"
            checks.same(f"Curve {regime} {group} (\\{name})", f"{value:.3f}", regimes[name])

    fingers = read_macros(FINGER_RECORD / "numbers.tex")
    sweep = read_macros(SWEEP_RECORD / "numbers.tex")
    for group in ("All", "Good"):
        for quantity in ("BeforeOnset", "Peak"):
            name = f"fingersLOne{group}{quantity}Mean"
            got = values[f"curveCausal{group}{quantity}"]
            checks.same(f"\\curveCausal{group}{quantity} (\\{name})", got, fingers[name])
        name = f"fingersLOne{group}PeakTime"
        got = values[f"curveCausal{group}PeakTime"]
        checks.same(f"\\curveCausal{group}PeakTime (\\{name})", got, fingers[name])
        for quantity in ("BeforeOnset", "AtZero", "Peak"):
            name = f"sweepChosen{group}{quantity}Mean"
            got = values[f"curveCausal{group}{quantity}"]
            checks.same(f"\\curveCausal{group}{quantity} (\\{name})", got, sweep[name])
        name = f"sweepChosen{group}PeakTime"
        got = values[f"curveCausal{group}PeakTime"]
        checks.same(f"\\curveCausal{group}PeakTime (\\{name})", got, sweep[name])

    finger_rows = {
        row["group"]: row
        for row in read_rows(FINGER_RECORD / "comparisons.csv")
        if row["scheme"] == "L2b"
        and row["weights"] == "balanced"
        and row["quantity"] == "objective"
    }
    for group, curve in thumb.items():
        checks.close(
            f"Thumb vs other {group}, mean over 1–10 s (finger comparisons.csv)",
            curve.mean_over(OBJECTIVE_SECONDS),
            float(finger_rows[group.lower()]["mean"]),
        )
    for group in ("All", "Good"):
        checks.same(
            f"Curve Causal {group}, mean over 1–10 s (\\sweepChosen{group}ObjectiveMean)",
            f"{groups[('Causal', group)].mean_over(OBJECTIVE_SECONDS):.3f}",
            sweep[f"sweepChosen{group}ObjectiveMean"],
        )


def check_own(
    checks: Checks, record: Path, prefix: str, names: Iterable[str] = tuple(OWN_CURVES)
) -> dict[str, Curve]:
    """An own record's F2 curves (``names``, of ``OWN_CURVES``) against its ``comparisons.csv``
    and the macros T2 names; return the curves. A record without the matched control, the
    fixed-order one, checks ``FIXED_CURVES``."""
    curves = own_curves(record)
    objectives = {
        row["curve"]: float(row["value"])
        for row in read_rows(record / "comparisons.csv")
        if row["configuration"] == "chosen" and row["quantity"] == "objective"
    }
    macros = read_macros(record / "numbers.tex")
    for name in names:
        word, curve = OWN_CURVES[name], curves[name]
        what = f"F2 {record.name} {name}"
        checks.same(f"{what} times", list(curve.t), list(TIMES))
        assert curve.low is not None and curve.high is not None
        checks.same(
            f"{what}: the band holds the curve",
            bool(np.all((curve.low <= curve.value) & (curve.value <= curve.high))),
            True,
        )
        checks.close(
            f"{what}, mean over 1–10 s (comparisons.csv)",
            curve.mean_over(OBJECTIVE_SECONDS),
            objectives[name],
        )
        peak, peak_time = curve.peak()
        for quantity, value in (
            ("ObjectiveMean", f"{curve.mean_over(OBJECTIVE_SECONDS):.3f}"),
            ("BeforeOnsetMean", f"{curve.mean_over(BEFORE_ONSET_SECONDS):.3f}"),
            ("AtZeroMean", f"{curve.at(0.0):.3f}"),
            ("PeakMean", f"{peak:.3f}"),
            ("PeakTime", f"{peak_time:.0f}"),
        ):
            macro = f"{prefix}{word}{quantity}"
            checks.same(f"{what} (\\{macro})", value, macros.get(macro))
    return curves


def check_f4(checks: Checks) -> None:
    """F4's values (``rq4_figure``) against the sweep record: the open-access choice, each
    dataset's scored configurations, its filter delays (each plus W/2 is the record's total
    delay; none known only with a linear detrend), its fair result and where it sits, and its
    per-second gain at 2 and 10 s."""
    from tools.figures import rq4_figure  # it imports this module's style: not at the top

    macros = read_macros(SWEEP_RECORD / "numbers.tex")
    (chosen,) = [
        row
        for row in read_rows(SWEEP_RECORD / "open-develop" / "chosen.csv")
        if row["pool"] == OVERALL
    ]
    checks.same("F4 open-access choice", (chosen["model"], chosen["configuration"]), CHOSEN)
    for unit, word, fair_macro in SWEEP_UNITS:
        folder = SWEEP_RECORD / unit
        every = rq4_figure.read_points(folder)
        points = [p for p in every if not np.isnan(p.objective)]
        checks.same(
            f"F4 {unit} scored configurations (\\sweepConfigurationsScored)",
            str(len(points)),
            macros["sweepConfigurationsScored"],
        )
        checks.same(
            f"F4a {unit} configurations whose filter delay + W/2 isn't the record's total delay",
            sum(not rq4_figure.adds_up(p) for p in every),
            0,
        )
        checks.same(
            f"F4a {unit} configurations left out (no filter delay known: a linear detrend)",
            rq4_figure.left_out(points),
            sum("detrend" in (p.values["filter"], p.values["high_pass"]) for p in points),
        )
        delay, objective = rq4_figure.fair_result(unit, folder, points)
        checks.same(
            f"F4 {unit} fair result (\\{fair_macro})", f"{objective:.3f}", macros[fair_macro]
        )
        if unit == "open-test":
            checks.same(
                "F4a open-access choice at its filter delay (\\sweepChosenFilterDelay)",
                f"{delay:.1f}",
                macros["sweepChosenFilterDelay"],
            )
        else:
            _, unknown = rq4_figure.nested_filter_delay(folder)
            name = f"sweep{word}FoldsUnknownDelay"
            checks.same(
                f"F4a {unit} folds without a filter delay (\\{name})", str(unknown), macros[name]
            )
            by_key = {(p.model, p.configuration): p for p in every}
            half_window = np.mean(
                [
                    float(by_key[row["model"], row["configuration"]].values["window_seconds"]) / 2
                    for row in rq4_figure.nested_choices(folder)
                ]
            )
            checks.close(
                f"F4a {unit} folds' mean filter delay + mean W/2 (mean_total_delay_seconds)",
                delay + float(half_window),
                float(rq4_figure.unit_settings(folder)["nested"]["mean_total_delay_seconds"]),
            )
        gain = rq4_figure.resolution_gain(points)
        for window, at in ((2.0, "AtTwo"), (10.0, "AtTen")):
            name = f"sweepResolution{word}{at}"
            checks.same(
                f"F4b {unit} at W = {window:g} s (\\{name})", f"{gain[window]:.4f}", macros[name]
            )


# --------------------------------------------------------------------------------------------
# T2: rest vs tap under each method and trial order, every number a macro

T2_REGIMES = (
    ("Causal replay", "Causal"),
    ("Zero-phase filtering", "ZeroPhase"),
    ("Random $k$-fold", "KFold"),
    ("Both", "Both"),
)
T2_OWN = (
    ("Fixed order", "fixLOne", True),
    ("Balanced random order", "balLOne", True),
)


def t2_table(macros: Mapping[str, str], checks: Checks) -> str:
    """Return T2's ``tabular``; fail (through ``checks``) when a macro it names is missing.

    Three blocks of balanced accuracy in percent: the open-access dataset's 22 and its
    good-signal six under each method, and the own subject's recordings under causal replay. The
    fixed-order and balanced-order rows are wrapped in ``\\pending``. No intervals: the text
    gives them."""

    def name(full: str) -> str:
        checks.same(f"T2 macro \\{full} exists", full in macros, True)
        return f"\\{full}"

    def row(label: str, names: Sequence[str], *, pending: bool = False) -> str:
        before, zero, objective, peak, peak_time = (name(n) for n in names)
        cells = [
            f"\\pctn{{{before}}}",
            f"\\pctn{{{zero}}}",
            f"\\pctn{{{objective}}}",
            f"\\pctn{{{peak}}} ({peak_time}\\,s)",
        ]
        if pending:
            cells = [f"\\pending{{{cell}}}" for cell in cells]
        return f"{label} & " + " & ".join(cells) + " \\\\"

    def block(title: str) -> list[str]:
        return ["\\midrule", f"\\multicolumn{{5}}{{@{{}}l}}{{\\emph{{{title}}}}} \\\\"]

    lines = [
        "% T2, generated by tools.figures.make_figures from the records' numbers.tex; don't edit.",
        "% Needs booktabs, the records' numbers.tex files, figures/numbers.tex and report.tex's",
        "% \\pctn and \\pending.",
        "\\footnotesize",
        "\\setlength{\\tabcolsep}{4pt}",
        "\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}lcccc@{}}",
        "\\toprule",
        " & \\multicolumn{4}{c}{Balanced accuracy (\\%)} \\\\",
        "\\cmidrule(l){2-5}",
        " & Before onset & 0\\,s & 1--10\\,s & Peak (time) \\\\",
    ]
    for group, title in (
        ("All", "Open-access dataset, all 22 subjects"),
        ("Good", "Good-signal subgroup ($n = 6$)"),
    ):
        lines += block(title)
        for label, regime in T2_REGIMES:
            curve = f"curve{regime}{group}"
            lines.append(
                row(
                    label,
                    (
                        f"{curve}BeforeOnset",
                        f"{curve}AtZero",
                        f"regimes{regime}{group}ObjectiveMean",
                        f"{curve}Peak",
                        f"{curve}PeakTime",
                    ),
                )
            )
    lines += block("Own subject, causal replay")
    for label, prefix, pending in T2_OWN:
        lines.append(
            row(
                label,
                (
                    f"{prefix}BeforeOnsetMean",
                    f"{prefix}AtZeroMean",
                    f"{prefix}ObjectiveMean",
                    f"{prefix}PeakMean",
                    f"{prefix}PeakTime",
                ),
                pending=pending,
            )
        )
    lines += [
        "\\bottomrule",
        "\\end{tabular*}",
        # Below the tabular, not a row in it: a full-width row would push its slack into the last
        # column instead of letting \fill share it out.
        "\\par\\smallskip",
        "\\parbox{\\columnwidth}{\\scriptsize Before onset: mean over $-5$ to $-1$\\,s."
        " Peak: highest value over 0--10\\,s. Intervals and tests are in the text.}",
    ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------
# Drawing


@dataclass(frozen=True, slots=True)
class Line:
    """A line of F2 with its label: the curve, how it is drawn, and where its label may sit."""

    curve: Curve
    label: str
    colour: str
    width: float = 1.0
    style: object = "-"
    marker: str | None = None
    open_marker: bool = False
    band: bool = False
    at_end: bool = False  # the label sits right of the axes, level with the line's last point
    zorder: float = 3

    def plot_kwargs(self, marker_size: float) -> dict:
        kwargs = {"color": self.colour, "lw": self.width, "ls": self.style}
        if self.marker:
            kwargs |= {"marker": self.marker, "ms": marker_size}
            kwargs |= {"mfc": "white", "mew": 0.7} if self.open_marker else {"mew": 0}
        return kwargs


MARKER_SIZE = {"o": 2.2, "s": 2.6, "^": 2.8, "D": 2.2}
LABEL_GAP_PT = 1.5  # between a label and its line
LABEL_PAD_PT = 2.0  # around a label, clear of the other lines, guides and labels
LABEL_STEP = 0.025  # how far a label moves away from its line per step, in accuracy
LABEL_STEPS = 12  # the most steps; a label moved away is joined to its line by a leader
TOGETHER = 0.01  # lines this close under a label count as one, in accuracy
SWATCH_PT = 9.0  # the line sample before a label
SWATCH_GAP_PT = 2.0
END_GAP_PT = 6.0  # between a line's last point and its end label's sample
END_TOP_PT = 5.0  # an end label's top above the level, which puts its first row's middle on it
END_ROW_PT = 9.0  # an end label's row height (8 pt text, line spacing 1)
END_STACK_GAP_PT = 1.5  # between end labels stacked one below the other

Box = tuple[float, float, float, float]  # left, bottom, right, top in data coordinates


def draw_lines(ax: plt.Axes, lines: Sequence[Line]) -> None:
    for line in lines:
        curve = line.curve
        if line.band:
            assert curve.low is not None and curve.high is not None
            alpha = 0.18 if line.colour == FT_COLOUR else 0.14
            ax.fill_between(curve.t, curve.low, curve.high, color=line.colour, alpha=alpha, lw=0)
        size = MARKER_SIZE.get(line.marker or "", 0.0)
        ax.plot(curve.t, curve.value, zorder=line.zorder, **line.plot_kwargs(size))


def place_labels(ax: plt.Axes, lines: Sequence[Line]) -> None:
    """Put each line's label next to it, from the data.

    Candidates run along the line, just above or below it, and then step by step farther away.
    A label's box must stay inside the axes and clear of the other lines, the onset line and the
    labels already placed; a label moved away from its line is joined to it by a short leader,
    which must cross no other line. Of the clear places the nearest to the line wins, then one off
    the chance line, then the one farthest from the other lines. The labels with the fewest clear
    places right next to their line go first.
    A short sample of the line precedes the label, so lines that run together stay told apart.
    ``at_end`` lines are obstacles here but get their label from ``end_label``. Needs the
    figure's layout to be final."""
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    origin = ax.transData.transform((0.0, 0.0))
    unit = ax.transData.transform((1.0, 1.0)) - origin  # pixels per s and per unit of accuracy
    points = fig.dpi / 72
    x_low, x_high = ax.get_xlim()
    y_low, y_high = ax.get_ylim()
    fine = np.linspace(x_low, x_high, 601)
    traces = [np.interp(fine, line.curve.t, line.curve.value) for line in lines]
    gap = LABEL_GAP_PT * points / unit[1]
    pad = (LABEL_PAD_PT * points / unit[0], LABEL_PAD_PT * points / unit[1])
    swatch = SWATCH_PT * points / unit[0]
    swatch_gap = SWATCH_GAP_PT * points / unit[0]

    texts, sizes = [], []
    labelled = [index for index, line in enumerate(lines) if not line.at_end]
    for line in lines:
        if line.at_end:
            texts.append(None)
            sizes.append((0.0, 0.0))
            continue
        text = ax.text(
            0, 0, line.label, color=line.colour, fontsize=8, ha="left", va="bottom", linespacing=1.0
        )
        text.set_in_layout(False)
        extent = text.get_window_extent(renderer)
        texts.append(text)
        sizes.append((swatch + swatch_gap + extent.width / unit[0], extent.height / unit[1]))

    def best_place(index: int, placed: Sequence[Box]) -> tuple[Box, float | None, int]:
        """The best box for a label, its leader's x (``None`` when it has none) and how many
        clear places it has right next to its line."""
        width, height = sizes[index]
        lefts = np.arange(x_low, x_high - width, 0.1)
        best: tuple[tuple[int, int, int, float], Box, float | None] | None = None
        next_to = 0
        for left in lefts:
            inside = (fine >= left) & (fine <= left + width)
            own = traces[index][inside]
            centre = left + width / 2
            anchor = float(np.interp(centre, fine, traces[index]))
            for side in (1, -1):
                for step in range(LABEL_STEPS + 1):
                    shift = side * step * LABEL_STEP
                    if side == 1:
                        bottom = own.max() + gap + shift
                    else:
                        bottom = own.min() - gap - height + shift
                    box = (left, bottom, left + width, bottom + height)
                    if bottom < y_low or bottom + height > y_high:
                        continue
                    clashes, clearance = _clashes(box, fine, traces, index, placed, pad)
                    leader = None
                    if step:
                        leader = (anchor, bottom if side == 1 else bottom + height)
                        clashes += _crossings(centre, leader, fine, traces, index)
                    elif not clashes:
                        next_to += 1
                    on_chance = int(bottom - pad[1] <= CHANCE <= bottom + height + pad[1])
                    score = (clashes, step, on_chance, -clearance)
                    if best is None or score < best[0]:
                        best = (score, box, None if leader is None else centre)
                    if not clashes:
                        break  # farther steps on this side only score worse
        assert best is not None, f"no place for the label {lines[index].label!r}"
        return best[1], best[2], next_to

    order = sorted(labelled, key=lambda index: best_place(index, [])[2])
    placed: list[Box] = []
    for index in order:
        line, text = lines[index], texts[index]
        assert text is not None
        box, leader_x = best_place(index, placed)[:2]
        left, bottom, _, top = box
        placed.append(box)
        text.set_position((left + swatch + swatch_gap, bottom))
        if leader_x is not None:
            anchor = float(np.interp(leader_x, fine, traces[index]))
            edge = bottom if bottom > anchor else top
            ax.plot([leader_x, leader_x], [anchor, edge], color=line.colour, lw=0.5)
        # The sample, beside the label's first line: the line's style, with one marker in its
        # middle when the line has them.
        rows = line.label.count("\n") + 1
        middle = top - (top - bottom) / rows * 0.55
        sample = line.plot_kwargs(MARKER_SIZE.get(line.marker or "", 0.0))
        ax.plot(
            [left, left + swatch / 2, left + swatch],
            [middle] * 3,
            markevery=[1],
            zorder=line.zorder,
            **sample,
        )


def end_drops(ax: plt.Axes, lines: Sequence[Line]) -> list[float]:
    """How far, in points, each ``at_end`` line's label moves down from its level so the end
    labels don't overlap: from the highest last point down, each label's top stays below the one
    above it. Lines that aren't ``at_end`` get 0."""
    ax.figure.canvas.draw()
    points = ax.figure.dpi / 72
    levels = {
        index: float(ax.transData.transform((line.curve.t[-1], line.curve.value[-1]))[1]) / points
        for index, line in enumerate(lines)
        if line.at_end
    }
    drops = [0.0] * len(lines)
    floor = np.inf  # the lowest bottom so far, in points
    for index in sorted(levels, key=lambda index: -levels[index]):
        top = min(levels[index] + END_TOP_PT, floor - END_STACK_GAP_PT)
        drops[index] = levels[index] + END_TOP_PT - top
        floor = top - (lines[index].label.count("\n") + 1) * END_ROW_PT
    return drops


def end_label(ax: plt.Axes, line: Line, drop_pt: float = 0.0) -> None:
    """Label a line just right of the axes, level with its last point: a sample of the line,
    then the label, whose first row is centred on that level. The figure's layout makes room.
    ``drop_pt`` moves the sample and the label down (``end_drops``); a leader then joins the
    sample to the line's last point."""
    fig = ax.figure
    t, value = float(line.curve.t[-1]), float(line.curve.value[-1])
    anchor = ScaledTranslation(t, value, ax.transData)
    start = END_GAP_PT
    in_points = Affine2D().scale(1 / 72) + fig.dpi_scale_trans + anchor
    sample = line.plot_kwargs(MARKER_SIZE.get(line.marker or "", 0.0))
    if drop_pt:
        ax.plot(
            [0, start],
            [0, -drop_pt],
            transform=in_points,
            color=line.colour,
            lw=0.5,
            clip_on=False,
        )
    ax.plot(
        [start, start + SWATCH_PT / 2, start + SWATCH_PT],
        [-drop_pt] * 3,
        transform=in_points,
        markevery=[1],
        clip_on=False,
        **sample,
    )
    ax.annotate(
        line.label,
        (t, value),
        xytext=(start + SWATCH_PT + SWATCH_GAP_PT, END_TOP_PT - drop_pt),
        textcoords="offset points",
        ha="left",
        va="top",
        color=line.colour,
        fontsize=8,
        linespacing=1.0,
        annotation_clip=False,
    )


def _clashes(
    box: Box,
    fine: np.ndarray,
    traces: Sequence[np.ndarray],
    own: int,
    placed: Sequence[Box],
    pad: tuple[float, float],
) -> tuple[int, float]:
    """How many other lines, guides and labels a label's box hits, and its clearance from the
    other lines (capped, in units of accuracy). A line that runs together with the label's own
    under the box (within ``TOGETHER``) is no obstacle: the label is next to both."""
    left, bottom, right, top = box
    pad_x, pad_y = pad
    near = (fine >= left - pad_x) & (fine <= right + pad_x)
    clashes, clearance = 0, 0.2
    for index, trace in enumerate(traces):
        ys = trace[near]
        if index == own or np.abs(ys - traces[own][near]).max() <= TOGETHER:
            continue
        if np.any((ys >= bottom - pad_y) & (ys <= top + pad_y)):
            clashes += 1
        distance = np.minimum(np.abs(ys - bottom), np.abs(ys - top)).min()
        clearance = min(clearance, float(distance))
    if left - pad_x <= 0 <= right + pad_x:
        clashes += 1
    for other in placed:
        if not (
            right + pad_x < other[0]
            or other[2] + pad_x < left
            or top + pad_y < other[1]
            or other[3] + pad_y < bottom
        ):
            clashes += 1
    return clashes, clearance


def _crossings(
    x: float,
    leader: tuple[float, float],
    fine: np.ndarray,
    traces: Sequence[np.ndarray],
    own: int,
) -> int:
    """How many other lines a vertical leader at ``x`` from ``leader[0]`` to ``leader[1]``
    crosses."""
    low, high = sorted(leader)
    return sum(
        int(low <= float(np.interp(x, fine, trace)) <= high)
        for index, trace in enumerate(traces)
        if index != own
    )


def style_panel(ax: plt.Axes, title: str) -> None:
    ax.axvspan(-5, 0, color=SHADE, lw=0, zorder=0)
    ax.axvline(0, color=GUIDE, lw=0.6, zorder=1)
    ax.axhline(CHANCE, color=GUIDE, lw=0.6, ls=(0, (3, 2)), zorder=1)
    ax.set_title(title, loc="left")
    ax.set_xlim(-5, 10)
    ax.set_xticks([-5, 0, 5, 10])
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0", "0.25", "0.5", "0.75", "1"])


def draw_f2(
    groups: GroupCurves,
    predictable: Mapping[str, Curve],
    balanced: Curve,
    fixed: Curve,
    *,
    stand_in: bool,
    fixed_stand_in: bool,
) -> plt.Figure:
    """F2: (a) the offline-only methods on the open-access dataset, all 22; (b) causal replay
    over the trial orders."""
    fig, (left, right) = plt.subplots(
        1, 2, figsize=(FULL_WIDTH_IN, F2_HEIGHT_IN), sharey=True, layout="constrained"
    )
    fig.get_layout_engine().set(w_pad=0.02, h_pad=0.02, wspace=0.04)
    style_panel(left, "(a) Offline-only methods, open-access dataset")
    style_panel(right, "(b) Trial order, causal replay")
    left.set_ylabel("Balanced accuracy")
    fig.supxlabel("Time from onset (s)", fontsize=8)

    methods = [
        Line(groups[("Causal", "All")], "causal", FT_COLOUR, 1.5, band=True, zorder=6),
        Line(groups[("ZeroPhase", "All")], "zero-phase", FT_COLOUR, 1.0, DASHED, zorder=5),
        Line(groups[("KFold", "All")], "random k-fold", KFOLD_COLOUR, 1.0, zorder=4),
        Line(groups[("Both", "All")], "both", KFOLD_COLOUR, 1.0, DASHED, zorder=3),
    ]
    orders = [
        Line(
            balanced,
            "balanced random\n(stand-in)" if stand_in else "balanced\nrandom",
            BALANCED_COLOUR,
            1.1,
            marker="^",
            band=True,
            at_end=True,
            zorder=5,
        ),
        Line(
            fixed,
            "fixed (own)\n(stand-in)" if fixed_stand_in else "fixed (own)",
            FIXED_COLOUR,
            1.1,
            marker="D",
            band=True,
            at_end=True,
            zorder=5,
        ),
        Line(groups[("Causal", "All")], "open-access", FT_COLOUR, 1.5, band=True, zorder=7),
        Line(groups[("Causal", "Good")], "good-signal", FT_COLOUR, 0.6, zorder=3),
        # The predictable-order recording is reported in the appendix, in text only (24 Nov)
    ]
    draw_lines(left, methods)
    draw_lines(right, orders)
    for line, drop in zip(orders, end_drops(right, orders), strict=True):
        if line.at_end:
            end_label(right, line, drop)
    place_labels(left, methods)
    place_labels(right, orders)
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
    """Check everything against the records, then write the figures, T2 and the macros.
    Return the written paths. Raise ``SystemExit`` before writing when a check fails.

    The records are read from the module's ``…_RECORD`` constants."""
    from tools.figures import rq4_figure  # it imports this module's style: not at the top

    plt.rcParams.update(STYLE)
    checks = Checks()

    regimes, included = regime_subject_curves(REGIMES_RECORD)
    thumb, thumb_included = thumb_subject_curves(FINGER_RECORD)
    subjects = {"All": set(regimes["causal"]), "Good": included}
    groups = {
        (regime, group): group_curve(regimes[name], subjects[group])
        for regime, name in REGIMES
        for group, _ in GROUPS
    }
    thumb_groups = {group: group_curve(thumb, subjects[group]) for group, _ in GROUPS}
    values = curve_values(groups, thumb_groups)
    checks.same("Subjects", len(subjects["All"]), 22)
    checks.same("Good-signal subjects", sorted(included), GOOD_SIGNAL)
    checks.same("Thumb vs other subjects", sorted(thumb), sorted(subjects["All"]))
    checks.same("Thumb vs other good-signal subjects", sorted(thumb_included), GOOD_SIGNAL)
    check_curves(checks, groups, thumb_groups, values)

    stand_in = not balanced_exists(BALANCED_RECORD)
    predictable = check_own(checks, PREDICTABLE_RECORD, "pred")
    balanced = predictable if stand_in else check_own(checks, BALANCED_RECORD, "bal")
    balanced_lines = balanced_macros(PREDICTABLE_RECORD, BALANCED_RECORD)
    fixed_stand_in = not fixed_exists(FIXED_RECORD)
    fixed = predictable if fixed_stand_in else check_own(checks, FIXED_RECORD, "fix", FIXED_CURVES)
    fixed_lines = fixed_macros(PREDICTABLE_RECORD, FIXED_RECORD)

    check_f4(checks)

    macros = read_macros(REGIMES_RECORD / "numbers.tex") | values
    macros |= read_macros(PREDICTABLE_RECORD / "numbers.tex")
    macros |= (
        dict(_MACRO.findall(balanced_lines))
        if stand_in
        else read_macros(BALANCED_RECORD / "numbers.tex")
    )
    macros |= (
        dict(_MACRO.findall(fixed_lines))
        if fixed_stand_in
        else read_macros(FIXED_RECORD / "numbers.tex")
    )
    table = t2_table(macros, checks)
    checks.finish()
    if verbose:
        for line in checks.passed:
            report(f"  {line}")
    report(f"{len(checks.passed)} checks against the records passed.")

    f2 = draw_f2(
        groups,
        predictable,
        balanced["L1"],
        fixed["L1"],
        stand_in=stand_in,
        fixed_stand_in=fixed_stand_in,
    )
    written = save(f2, figures, "f2-time")
    written += save(rq4_figure.draw(SWEEP_RECORD), figures, "f4-sweep")
    figures.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    numbers = figures / "numbers.tex"
    numbers.write_text(
        "% Generated by tools.figures.make_figures from the records; don't edit.\n"
        + lines_of(values)
        + balanced_lines
        + fixed_lines,
        encoding="utf-8",
        newline="\n",
    )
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
