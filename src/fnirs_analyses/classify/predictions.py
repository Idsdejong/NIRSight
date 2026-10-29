"""Predictions: what a model issued, oldest first.

``Predictions`` is a frozen set of read-only arrays, for scoring and snapshots. ``PredictionLog``
is where a live model appends them: append-only and never revised (causality rule 6), so its
views stay valid while it grows. ``prediction_columns`` and ``prediction_rows`` give the leading
columns of every predictions table (recordings and batch), so they share an order.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.core.history import History


@dataclass(frozen=True, slots=True, eq=False)
class Predictions:
    """Issued predictions, oldest first, as read-only arrays.

    - ``ends``: ``(n,)`` window ends in s on the session axis, strictly increasing.
    - ``probabilities``: ``(n, n_classes)``, columns in class-index order.
    - ``issued_times``: ``(n,)`` s on the session clock; NaN outside a live session.
    - ``lag_seconds``: ``(n,)`` from the arrival of the completing sample to the prediction; NaN
      when unknown.
    """

    ends: np.ndarray
    probabilities: np.ndarray
    issued_times: np.ndarray
    lag_seconds: np.ndarray

    def __post_init__(self) -> None:
        # Views, not copies: a History's views stay views, and the caller's arrays keep their flags.
        for name in ("ends", "probabilities", "issued_times", "lag_seconds"):
            view = np.asarray(getattr(self, name), dtype=np.float64).view()
            view.flags.writeable = False
            object.__setattr__(self, name, view)
        n = len(self.ends)
        if self.ends.ndim != 1 or self.probabilities.ndim != 2 or len(self.probabilities) != n:
            raise ValueError(
                f"Predictions: expected ends (n,) and probabilities (n, n_classes); got "
                f"{self.ends.shape} and {self.probabilities.shape}"
            )
        if self.issued_times.shape != (n,) or self.lag_seconds.shape != (n,):
            raise ValueError(
                f"Predictions: issued times and lags must be ({n},); got "
                f"{self.issued_times.shape} and {self.lag_seconds.shape}"
            )

    @classmethod
    def empty(cls, n_classes: int) -> Predictions:
        """Return no predictions for ``n_classes`` classes."""
        return cls(np.empty(0), np.empty((0, n_classes)), np.empty(0), np.empty(0))

    def __len__(self) -> int:
        return len(self.ends)

    @property
    def n_classes(self) -> int:
        """Return the number of classes (probability columns)."""
        return self.probabilities.shape[1]

    @property
    def predicted(self) -> np.ndarray:
        """Return the predicted class per row, ``(n,)`` int: the first highest probability."""
        if len(self) == 0:
            return np.empty(0, dtype=np.intp)
        return np.argmax(self.probabilities, axis=1)

    def up_to(self, time: float) -> Predictions:
        """Return the predictions with end ≤ ``time``."""
        stop = int(np.searchsorted(self.ends, time, side="right"))
        return Predictions(
            self.ends[:stop],
            self.probabilities[:stop],
            self.issued_times[:stop],
            self.lag_seconds[:stop],
        )


class PredictionLog:
    """Issued predictions, append-only and never revised (causality rule 6).

    Backed by a ``History`` (times: the ends; values: the probabilities, the issued time and the
    lag), so ``view()`` hands out read-only views that keep their values while the log grows.
    """

    def __init__(self, n_classes: int) -> None:
        if n_classes < 2:
            raise ValueError(f"A prediction log needs 2 or more classes; got {n_classes}")
        self._n_classes = n_classes
        self._history = History(n_classes + 2)

    def __len__(self) -> int:
        return len(self._history)

    @property
    def n_classes(self) -> int:
        """Return the number of classes (probability columns)."""
        return self._n_classes

    @property
    def last_end(self) -> float | None:
        """Return the newest end in s, or None before any prediction."""
        return self._history.last_time

    def append(self, predictions: Predictions) -> None:
        """Append predictions whose ends continue past ``last_end``; raise ``ValueError`` if not."""
        if predictions.n_classes != self._n_classes:
            raise ValueError(
                f"PredictionLog: predictions have {predictions.n_classes} classes; the log has "
                f"{self._n_classes}"
            )
        values = np.column_stack(
            [predictions.probabilities, predictions.issued_times, predictions.lag_seconds]
        )
        self._history.append(predictions.ends, values)

    def view(self) -> Predictions:
        """Return every prediction so far as read-only views."""
        values = self._history.values
        k = self._n_classes
        return Predictions(self._history.times, values[:, :k], values[:, k], values[:, k + 1])


def prediction_columns(class_names: Sequence[str]) -> tuple[str, ...]:
    """Return ``end_seconds``, ``predicted`` and ``P(<class>)`` per class, in class order."""
    return ("end_seconds", "predicted", *(f"P({name})" for name in class_names))


def prediction_rows(
    predictions: Predictions, class_names: Sequence[str]
) -> list[tuple[float | str, ...]]:
    """Return one row per prediction in ``prediction_columns`` order: the end in s, the predicted
    class's name and the probabilities."""
    return [
        (float(end), class_names[int(predicted)], *map(float, probabilities))
        for end, predicted, probabilities in zip(
            predictions.ends, predictions.predicted, predictions.probabilities, strict=True
        )
    ]
