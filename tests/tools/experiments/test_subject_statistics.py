"""Statistics over subjects: summaries, intervals, paired comparisons and corrections."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from tools.experiments.subject_statistics import (
    against_chance,
    bootstrap_interval,
    holm,
    mann_whitney_test,
    paired_comparison,
    summarize,
    wilcoxon_test,
)


def test_the_summary_is_the_mean_sample_sd_and_t_interval() -> None:
    found = summarize([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])

    # SD √3.5; t(5) at 97.5 % is 2.570582 (a t table).
    margin = 2.570582 * np.sqrt(3.5) / np.sqrt(6)
    assert found.n == 6
    assert found.mean == 3.5
    assert found.sd == pytest.approx(np.sqrt(3.5))
    assert found.ci_low == pytest.approx(3.5 - margin, abs=1e-5)
    assert found.ci_high == pytest.approx(3.5 + margin, abs=1e-5)


def test_a_summary_needs_two_values() -> None:
    with pytest.raises(ValueError, match="two or more values; got 1"):
        summarize([0.5])


def test_the_bootstrap_interval_is_seeded_and_holds_the_mean() -> None:
    values = np.random.default_rng(3).random(12)

    found = bootstrap_interval(values, seed=1)

    assert found == bootstrap_interval(values, seed=1)
    assert found != bootstrap_interval(values, seed=2)
    assert values.min() <= found.low < values.mean() < found.high <= values.max()


def test_the_bootstrap_interval_of_equal_values_is_that_value() -> None:
    found = bootstrap_interval([0.5, 0.5, 0.5], seed=0, resamples=100)

    assert (found.low, found.high) == pytest.approx((0.5, 0.5))


def test_the_wilcoxon_test_is_exact_for_a_small_sample() -> None:
    # All six differences positive: of the 2⁶ sign patterns one is as extreme each way, p = 2 / 64.
    found = wilcoxon_test([0.01, 0.02, 0.03, 0.04, 0.05, 0.06])

    assert found.n == 6
    assert found.statistic == 0.0
    assert found.p_value == pytest.approx(2 / 64)


def test_wilcoxon_with_nothing_but_zeros_finds_no_difference() -> None:
    found = wilcoxon_test([0.0, 0.0, 0.0])

    assert (found.statistic, found.p_value) == (0.0, 1.0)


def test_the_mann_whitney_test_is_exact_for_small_groups_without_ties() -> None:
    # Every value of the first above every value of the second: of the 35 ways to pick which 3 of
    # 7 ranks are the first's, one is as extreme each way, p = 2 / 35; U counts all 3 × 4 pairs.
    found = mann_whitney_test([0.9, 0.8, 0.7], [0.1, 0.2, 0.3, 0.4])

    assert (found.n_first, found.n_second) == (3, 4)
    assert found.statistic == 12.0
    assert found.p_value == pytest.approx(2 / 35)


def test_the_mann_whitney_test_with_ties_is_the_corrected_normal_approximation() -> None:
    first, second = [0.7, 0.7, 0.6], [0.6, 0.5, 0.4, 0.5]

    found = mann_whitney_test(first, second)

    expected = stats.mannwhitneyu(first, second, method="asymptotic", use_continuity=True)
    assert found.p_value == pytest.approx(expected.pvalue)
    with pytest.raises(ValueError, match="two or more values; got 1"):
        mann_whitney_test([0.5], second)


def test_a_paired_comparison_is_per_subject_whatever_the_order() -> None:
    first = {"01": 0.9, "02": 0.7, "03": 0.8, "04": 0.75}
    second = {"04": 0.70, "03": 0.72, "02": 0.68, "01": 0.8}

    found = paired_comparison(first, second, seed=0)

    assert found.subjects == ("01", "02", "03", "04")
    np.testing.assert_allclose(found.differences, [0.1, 0.02, 0.08, 0.05])
    assert found.summary == summarize(found.differences)
    assert found.bootstrap == bootstrap_interval(found.differences, 0)
    assert found.wilcoxon == wilcoxon_test(found.differences)


def test_a_paired_comparison_refuses_different_subjects() -> None:
    with pytest.raises(ValueError, match=r"same subjects; only one has \['02'\]"):
        paired_comparison({"01": 0.9, "02": 0.7}, {"01": 0.8}, seed=0)


def test_the_comparison_against_chance_is_two_sided() -> None:
    scores = {"01": 0.40, "02": 0.42, "03": 0.45, "04": 0.41, "05": 0.43, "06": 0.44}

    found = against_chance(scores, 0.5, seed=0)

    values = np.array(list(scores.values()))
    assert found.chance == 0.5
    assert found.summary == summarize(values)
    assert found.t_p_value == pytest.approx(stats.ttest_1samp(values, 0.5).pvalue)
    assert found.wilcoxon.p_value == pytest.approx(2 / 64)  # every score is below chance
    assert found.bootstrap.high < 0.5


def test_holm_multiplies_by_the_rank_and_keeps_the_order() -> None:
    found = holm({"a": 0.04, "b": 0.01, "c": 0.03})

    # b: 3 · 0.01; c: 2 · 0.03; a: 1 · 0.04 would fall below c, so it stays at c's 0.06.
    assert list(found) == ["a", "b", "c"]
    assert found == pytest.approx({"a": 0.06, "b": 0.03, "c": 0.06})


def test_holm_corrects_within_the_family_it_is_given_and_not_across_families() -> None:
    against_chance_family = {"L1 lda": 0.01, "L2 lda": 0.04}
    model_pairs_family = {"lda vs svm": 0.02}

    apart = {**holm(against_chance_family), **holm(model_pairs_family)}
    together = holm({**against_chance_family, **model_pairs_family})

    # Each family's size sets its multipliers: the single test of the second isn't adjusted at all.
    assert apart == pytest.approx({"L1 lda": 0.02, "L2 lda": 0.04, "lda vs svm": 0.02})
    assert together == pytest.approx({"L1 lda": 0.03, "L2 lda": 0.04, "lda vs svm": 0.04})


def test_holm_stops_at_one() -> None:
    assert holm({"a": 0.5, "b": 0.6}) == {"a": 1.0, "b": 1.0}


@pytest.mark.parametrize("family", [{}, {"a": float("nan")}, {"a": 1.5}])
def test_holm_refuses_a_family_without_results(family: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        holm(family)
