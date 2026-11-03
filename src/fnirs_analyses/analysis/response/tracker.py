"""The response tracker: refits the GLM on all data so far as data arrive, on a worker thread.

The session calls ``update`` after each step with views of the Hb history it fits (append-only,
so the worker may read them while the session appends). A refit is requested after
``refit_seconds`` of new data, at once when the markers, the marker map, the signal (a recompute)
or the model settings change. The worker runs one fit at a time and always takes the newest
request; requests that were overtaken are dropped. After a fit it rests twice as long as the fit
took (``MAX_DUTY``), so when fits are slower than the data ask for (a long run, a fast replay) it
leaves the GIL to the GUI and the session most of the time. ``status()`` publishes the latest
finished fit, with the contrast pages evaluated for the current settings, so a contrast change
shows without a refit. With ``background=False`` (tests) a fit runs inside ``update``.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from fnirs_analyses.analysis.response.design import design
from fnirs_analyses.analysis.response.glm import ContrastResult, GlmFit, contrast, fit
from fnirs_analyses.analysis.response.hrf import two_gamma
from fnirs_analyses.analysis.response.settings import ContrastPage, ResponseSettings
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.events import Marker, MarkerMap, blocks, conditions

logger = logging.getLogger(__name__)

WAITING = "Waiting for the first fit"
MAX_DUTY = 1 / 3  # the worker fits at most this share of the time


@dataclass(frozen=True, slots=True, eq=False)
class PageResult:
    """A contrast page and its result per channel."""

    page: ContrastPage
    result: ContrastResult


@dataclass(frozen=True, slots=True, eq=False)
class ResponseStatus:
    """The latest GLM fit; arrays are read-only.

    - ``conditions``: the marker values with a predictor, in column order.
    - ``channels``: the fitted signal's channels (``measure`` ``hbo``, ``hbr``, ``hbt``).
    - ``betas``: ``(len(conditions), n_channels)``, NaN where not estimable.
    - ``pages``: one result per contrast page; the default page has every condition at +1.
    - ``dof``, ``ar_orders``: ``(n_channels,)``.
    - ``fitted_until``: the newest sample the fit used, in session s; None before a fit.
    - ``unavailable``: why there is no fit (``""`` when there is one).
    - ``revision``: counts the finished fits (0 before one), so views can tell two fits apart.
    """

    conditions: tuple[str, ...]
    channels: tuple[ChannelInfo, ...]
    betas: np.ndarray
    pages: tuple[PageResult, ...]
    dof: np.ndarray
    ar_orders: np.ndarray
    fitted_until: float | None
    unavailable: str
    revision: int = 0


def no_response(reason: str) -> ResponseStatus:
    """Return a status without a fit, saying why."""
    empty = np.empty((0, 0))
    empty.flags.writeable = False
    vector = np.empty(0)
    vector.flags.writeable = False
    return ResponseStatus((), (), empty, (), vector, vector, None, reason)


@dataclass(frozen=True, slots=True, eq=False)
class _Job:
    times: np.ndarray
    values: np.ndarray
    channels: tuple[ChannelInfo, ...]
    sfreq: float
    markers: tuple[Marker, ...]
    marker_map: MarkerMap
    settings: ResponseSettings


@dataclass(frozen=True, slots=True, eq=False)
class _Fitted:
    conditions: tuple[str, ...]
    channels: tuple[ChannelInfo, ...]
    fit: GlmFit
    fitted_until: float
    revision: int = 0


class ResponseTracker:
    """Refits the Response GLM as data arrive and publishes ``ResponseStatus``; ``close()`` stops
    its worker thread."""

    def __init__(self, settings: ResponseSettings, *, background: bool = True) -> None:
        self._settings = settings
        self._background = background
        self._lock = threading.Condition()
        self._job: _Job | None = None
        self._closed = False
        self._thread: threading.Thread | None = None
        self._fitted: _Fitted | None = None
        self._failure = ""
        self._revision = 0
        self._requested: tuple[object, ...] | None = None
        self._requested_until: float | None = None
        self._pages: tuple[tuple[ContrastPage, ...], _Fitted, tuple[PageResult, ...]] | None = None
        self._unavailable = WAITING

    @property
    def settings(self) -> ResponseSettings:
        """Return the settings in use."""
        return self._settings

    def set_settings(self, settings: ResponseSettings) -> None:
        """Use ``settings``; a model change refits at the next ``update``, a contrast change
        only re-evaluates the latest fit."""
        if not settings.same_model(self._settings):
            self._requested = None
        self._settings = settings

    def refit(self) -> None:
        """Refit at the next ``update`` (the signal was recomputed)."""
        self._requested = None

    def update(
        self,
        times: np.ndarray,
        values: np.ndarray,
        channels: Sequence[ChannelInfo],
        sfreq: float,
        markers: tuple[Marker, ...],
        marker_map: MarkerMap,
    ) -> None:
        """Request a fit of ``values (n, n_channels)`` at ``times (n,)`` when one is due.

        The arrays must be views the session never overwrites; they are read on the worker.
        """
        if len(times) == 0:
            return
        newest = float(times[-1])
        # Contrast pages don't change the fit, so they aren't part of what triggers one.
        model = replace(self._settings, pages=())
        inputs = (id(_owner(values)), markers, marker_map, model)
        due = (
            inputs != self._requested
            or self._requested_until is None
            or newest - self._requested_until >= self._settings.refit_seconds
        )
        if not due:
            return
        self._requested, self._requested_until = inputs, newest
        job = _Job(times, values, tuple(channels), sfreq, markers, marker_map, self._settings)
        if self._background:
            self._submit(job)
        else:
            self._run(job)

    def unavailable(self, reason: str) -> None:
        """Say why there is nothing to fit (no Hb); clears the latest fit."""
        with self._lock:
            self._job = None
            self._fitted = None
            self._failure = ""
            self._unavailable = reason
            self._requested = None

    def status(self) -> ResponseStatus:
        """Return the latest finished fit with the current contrast pages evaluated."""
        with self._lock:
            fitted, failure, unavailable = self._fitted, self._failure, self._unavailable
        if fitted is None:
            return no_response(failure or unavailable)
        pages = self._settings.page_weights(fitted.conditions)
        if self._pages is None or self._pages[0] != pages or self._pages[1] is not fitted:
            self._pages = (pages, fitted, _evaluate(fitted, pages))
        k = len(fitted.conditions)
        betas = fitted.fit.betas[:k]
        return ResponseStatus(
            fitted.conditions,
            fitted.channels,
            betas,
            self._pages[2],
            fitted.fit.dof,
            fitted.fit.ar_orders,
            fitted.fitted_until,
            "",
            fitted.revision,
        )

    def close(self) -> None:
        """Stop the worker after its current fit; safe to call again."""
        with self._lock:
            self._closed = True
            self._job = None
            self._lock.notify_all()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)

    def _submit(self, job: _Job) -> None:
        with self._lock:
            if self._closed:
                return
            self._job = job
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._work, name="ResponseTracker", daemon=True
                )
                self._thread.start()
            self._lock.notify_all()

    def _work(self) -> None:
        while True:
            with self._lock:
                while self._job is None and not self._closed:
                    self._lock.wait()
                if self._closed:
                    return
                job, self._job = self._job, None
            started = time.monotonic()
            self._run(job)
            rest = (time.monotonic() - started) * (1 / MAX_DUTY - 1)
            with self._lock:
                self._lock.wait_for(lambda: self._closed, timeout=rest)

    def _run(self, job: _Job) -> None:
        try:
            fitted, reason = _fit(job)
        except Exception as error:  # a thread boundary: the error goes to the status
            logger.exception("The Response GLM fit failed")
            fitted, reason = None, f"The GLM fit failed: {type(error).__name__}: {error}"
        with self._lock:
            if fitted is not None:
                self._revision += 1
                fitted = replace(fitted, revision=self._revision)
                self._fitted, self._failure = fitted, ""
            else:
                self._fitted, self._failure = None, reason


def _fit(job: _Job) -> tuple[_Fitted | None, str]:
    found = conditions(job.marker_map, job.markers)
    all_blocks = blocks(job.markers, None)
    by_value = {value: [b for b in all_blocks if b.value == value] for value in found}
    kernel = two_gamma(job.sfreq)
    matrix = design(job.times, by_value, kernel, job.settings)
    if not matrix.conditions:
        return None, "No condition has a marker yet"
    result = fit(
        matrix.matrix, job.values, job.sfreq, serial_correlation=job.settings.serial_correlation
    )
    return _Fitted(matrix.conditions, job.channels, result, float(job.times[-1])), ""


def _evaluate(fitted: _Fitted, pages: tuple[ContrastPage, ...]) -> tuple[PageResult, ...]:
    k = fitted.fit.betas.shape[0]
    results = []
    for page in pages:
        weights = np.zeros(k)
        weights[: len(fitted.conditions)] = [page.weight(value) for value in fitted.conditions]
        results.append(PageResult(page, contrast(fitted.fit, weights)))
    return tuple(results)


def _owner(array: np.ndarray) -> np.ndarray:
    while isinstance(array.base, np.ndarray):
        array = array.base
    return array
