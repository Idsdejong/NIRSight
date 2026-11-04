"""Results: an experiment's numbers as text.

To add an output: a pure function of the results here, and its launcher calls it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from tools.experiments.subject_statistics import summarize


def group_lines(groups: Mapping[str, Mapping[str, Sequence[float] | np.ndarray]]) -> list[str]:
    """Return a line per group and score: its ``n``, mean, SD and 95 % CI over subjects.

    ``groups`` holds each group's scores by name, ``(n_subjects,)``; a group with fewer than two
    subjects says so in one line.
    """
    lines = [f"{'Group':<24}{'n':>3}  {'Score':<22}{'Mean':>7}{'SD':>7}  95 % CI"]
    for group, scores in groups.items():
        n = len(next(iter(scores.values()), ()))
        if n < 2:
            lines.append(f"{group:<24}{n:>3}  too few subjects for a summary")
            continue
        for score, values in scores.items():
            found = summarize(values)
            lines.append(
                f"{group:<24}{found.n:>3}  {score:<22}{found.mean:>7.3f}{found.sd:>7.3f}  "
                f"{found.ci_low:.3f} to {found.ci_high:.3f}"
            )
    return lines
