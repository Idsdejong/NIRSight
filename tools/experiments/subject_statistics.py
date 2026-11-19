"""Statistics over subjects: every comparison in an experiment is paired within subject, with
subjects as ``n``, since subjects differ more than models do.

Scores come as ``{subject: score}``, so a paired comparison can check that it compares the same
subjects. Pure functions; randomness only from a seed passed in.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats

CONFIDENCE = 0.95
BOOTSTRAP_RESAMPLES = 10_000


@dataclass(frozen=True, slots=True)
class Summary:
    """``n`` values' mean, sample SD and t-based 95 % confidence interval of the mean."""

    n: int
    mean: float
    sd: float
    ci_low: float
    ci_high: float


@dataclass(frozen=True, slots=True)
class Interval:
    """A confidence interval's bounds."""

    low: float
    high: float


@dataclass(frozen=True, slots=True)
class WilcoxonResult:
    """A two-sided Wilcoxon signed-rank test of ``n`` values against 0: its statistic and p."""

    n: int
    statistic: float
    p_value: float


@dataclass(frozen=True, slots=True)
class MannWhitneyResult:
    """A two-sided Mann–Whitney U test of two groups of subjects: their sizes, U of the first and
    p."""

    n_first: int
    n_second: int
    statistic: float
    p_value: float


@dataclass(frozen=True, slots=True)
class PairedComparison:
    """``first − second`` per subject.

    - ``subjects``: in the order of ``differences``.
    - ``differences``: ``(n_subjects,)``.
    - ``summary``: of the differences, with the t-based CI.
    - ``bootstrap``: the bootstrap CI of their mean.
    - ``wilcoxon``: the signed-rank test of the differences against 0.
    """

    subjects: tuple[str, ...]
    differences: np.ndarray
    summary: Summary
    bootstrap: Interval
    wilcoxon: WilcoxonResult


@dataclass(frozen=True, slots=True)
class ChanceComparison:
    """Subjects' scores against the chance level, both tests two-sided: a score may fall below
    chance, as the predecessor confound makes it do before onset.

    - ``summary``: of the scores.
    - ``bootstrap``: the bootstrap CI of their mean.
    - ``t_p_value``: the one-sample t test.
    - ``wilcoxon``: the signed-rank test of score − chance.
    """

    chance: float
    summary: Summary
    bootstrap: Interval
    t_p_value: float
    wilcoxon: WilcoxonResult


def summarize(values: Sequence[float] | np.ndarray) -> Summary:
    """Return the summary of ``values``; raise ``ValueError`` with fewer than two."""
    array = _values(values)
    n = len(array)
    mean = float(array.mean())
    sd = float(array.std(ddof=1))
    margin = float(stats.t.ppf(0.5 + CONFIDENCE / 2, n - 1)) * sd / math.sqrt(n)
    return Summary(n, mean, sd, mean - margin, mean + margin)


def bootstrap_interval(
    values: Sequence[float] | np.ndarray,
    seed: int,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> Interval:
    """Return the percentile bootstrap 95 % CI of the mean of ``values``, resampling subjects.

    With few subjects it is too narrow: it can't see beyond the values it has, so report it next
    to the t-based CI. Raise ``ValueError`` with fewer than two values.
    """
    array = _values(values)
    rng = np.random.default_rng(seed)
    means = rng.choice(array, size=(resamples, len(array)), replace=True).mean(axis=1)
    tail = (1 - CONFIDENCE) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    return Interval(float(low), float(high))


def wilcoxon_test(values: Sequence[float] | np.ndarray) -> WilcoxonResult:
    """Return the two-sided Wilcoxon signed-rank test of ``values`` against 0.

    Zeros are dropped from the ranks (Wilcoxon's own treatment); with nothing else left there is no
    evidence of a difference, so p is 1. Raise ``ValueError`` with fewer than two values.
    """
    array = _values(values)
    if not np.any(array):
        return WilcoxonResult(len(array), 0.0, 1.0)
    result = stats.wilcoxon(array, zero_method="wilcox", alternative="two-sided")
    return WilcoxonResult(len(array), float(result.statistic), float(result.pvalue))


def mann_whitney_test(
    first: Sequence[float] | np.ndarray, second: Sequence[float] | np.ndarray
) -> MannWhitneyResult:
    """Return the two-sided Mann–Whitney U test of two independent groups, such as two subgroups
    of subjects.

    scipy's ``method="auto"``: the exact distribution when a group has fewer than 8 values and no
    value is tied, else the normal approximation with its tie and continuity corrections. Raise
    ``ValueError`` when a group has fewer than two values.
    """
    a, b = _values(first), _values(second)
    result = stats.mannwhitneyu(a, b, alternative="two-sided", method="auto")
    return MannWhitneyResult(len(a), len(b), float(result.statistic), float(result.pvalue))


def paired_comparison(
    first: Mapping[str, float], second: Mapping[str, float], seed: int
) -> PairedComparison:
    """Return ``first − second`` per subject, with its CIs and test.

    Raise ``ValueError`` unless both hold the same subjects: a difference needs both scores.
    """
    if set(first) != set(second):
        only = sorted(set(first) ^ set(second))
        raise ValueError(f"A paired comparison needs the same subjects; only one has {only}")
    subjects = tuple(first)
    differences = np.array([first[subject] - second[subject] for subject in subjects])
    differences.flags.writeable = False
    return PairedComparison(
        subjects,
        differences,
        summarize(differences),
        bootstrap_interval(differences, seed),
        wilcoxon_test(differences),
    )


def against_chance(scores: Mapping[str, float], chance: float, seed: int) -> ChanceComparison:
    """Return each subject's score against ``chance``: the one-sample tests, with subjects as n."""
    array = _values(list(scores.values()))
    result = stats.ttest_1samp(array, chance)
    return ChanceComparison(
        chance,
        summarize(array),
        bootstrap_interval(array, seed),
        float(result.pvalue),
        wilcoxon_test(array - chance),
    )


def with_differences(scores: Mapping[str, Sequence[float]]) -> dict[str, np.ndarray]:
    """Return each named score over the subjects, then the paired differences of the others from
    the first, ``"<name> minus <first>"``; each ``(n_subjects,)`` in one subject order."""
    arrays = {name: np.asarray(values, dtype=np.float64) for name, values in scores.items()}
    if not arrays:
        return {}
    names = list(arrays)
    reference = names[0]
    differences = {
        f"{name} minus {reference}": arrays[name] - arrays[reference] for name in names[1:]
    }
    return {**arrays, **differences}


def holm(family: Mapping[str, float]) -> dict[str, float]:
    """Return the Holm-adjusted p of each test of ``family``, by the names given, in their order.

    A family is the set of p-values one claim rests on, such as schemes × models against chance, or
    the model pairs of one scheme; never every test in a run. Correct each family with its own call.

    The smallest p is multiplied by the family's size, the next by one less and so on, each kept at
    least as large as the one before and at most 1. Raise ``ValueError`` for an empty family or a p
    outside 0 to 1 (NaN too): a test that has no result must not pass silently.
    """
    if not family:
        raise ValueError("A Holm correction needs one or more tests")
    for name, p_value in family.items():
        if not 0 <= p_value <= 1:
            raise ValueError(f"Test {name} has p {p_value}; give a p between 0 and 1")
    names = sorted(family, key=lambda name: family[name])
    adjusted: dict[str, float] = {}
    largest = 0.0
    for position, name in enumerate(names):
        largest = max(largest, min(1.0, (len(names) - position) * family[name]))
        adjusted[name] = largest
    return {name: adjusted[name] for name in family}


def _values(values: Sequence[float] | np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    if len(array) < 2:
        raise ValueError(f"A standard deviation needs two or more values; got {len(array)}")
    return array
