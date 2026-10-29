"""Tests for session/view_pipeline.py: equal to the pipeline, chunk invariant, its tap histories."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.history import History
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import REFERENCE, Preset
from fnirs_analyses.session.view_pipeline import ViewPipeline
from tests.fnirs_analyses import helpers

WINDOW = BaselineWindow(0.0, 20.0)


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


def context_for(recording: Recording) -> PipelineContext:
    return PipelineContext(recording.channels, recording.sfreq, recording.montage, WINDOW)


def raw_history(recording: Recording, n: int | None = None) -> History:
    raw = History(len(recording.channels))
    raw.append(recording.times[:n], recording.intensities[:n])
    return raw


def test_built_on_the_whole_history_it_equals_the_pipeline(recording: Recording) -> None:
    expected = Pipeline.build(REFERENCE, context_for(recording)).push(
        recording.times, recording.intensities
    )

    view = ViewPipeline(REFERENCE, context_for(recording), raw_history(recording))

    assert set(view.histories) == {"od", "hb", "filtered"}
    for tap, history in view.histories.items():
        np.testing.assert_array_equal(history.times, recording.times)
        np.testing.assert_array_equal(history.values, expected[tap], err_msg=tap)


def test_a_prefix_then_pushed_chunks_give_the_same_histories(recording: Recording) -> None:
    whole = ViewPipeline(REFERENCE, context_for(recording), raw_history(recording))
    prefix = 100

    for name, sizes in helpers.chunkings(len(recording.times) - prefix, seed=0).items():
        view = ViewPipeline(REFERENCE, context_for(recording), raw_history(recording, prefix))
        edges = prefix + np.cumsum([0, *sizes])
        for start, end in zip(edges[:-1], edges[1:], strict=True):
            view.push(recording.times[start:end], recording.intensities[start:end])

        for tap, history in view.histories.items():
            np.testing.assert_array_equal(
                history.values, whole.histories[tap].values, err_msg=f"{tap}, {name}"
            )


def test_the_histories_match_their_taps(recording: Recording) -> None:
    view = ViewPipeline(REFERENCE, context_for(recording), raw_history(recording))

    assert "raw" not in view.histories
    for tap, history in view.histories.items():
        assert history.n_channels == len(view.pipeline.tap(tap).channels)


def test_without_a_montage_only_od_has_a_history(recording: Recording) -> None:
    context = dataclasses.replace(context_for(recording), montage=None)

    view = ViewPipeline(REFERENCE, context, raw_history(recording))

    assert list(view.histories) == ["od"]
    assert set(view.pipeline.unavailable) == {"hb", "filtered"}


def test_an_empty_raw_history_works(recording: Recording) -> None:
    view = ViewPipeline(REFERENCE, context_for(recording), raw_history(recording, 0))

    assert all(len(history) == 0 for history in view.histories.values())


def test_a_placeholder_preset_raises(recording: Recording, placeholder_preset: Preset) -> None:
    with pytest.raises(NotImplementedError, match="placeholder"):
        ViewPipeline(placeholder_preset, context_for(recording), raw_history(recording))
