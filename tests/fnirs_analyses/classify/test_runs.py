"""Tests for classify/runs.py: a run on the session axis, its baseline window and flags."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.classify.runs import on_session_axis, prepare_run
from fnirs_analyses.core.baseline import BaselineWindow, FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL


@pytest.fixture(scope="module")
def recording() -> Recording:
    """A run on a clock starting at 1000 s, with pair 2 uncoupled (flagged bad)."""
    run = helpers.classify_recording(np.random.default_rng(3), uncoupled_pairs=(2,))
    return replace(
        run,
        times=run.times + 1000.0,
        triggers=tuple(Trigger(t.time + 1000.0, t.value) for t in run.triggers),
    )


def test_the_run_is_put_on_the_session_axis(recording: Recording) -> None:
    shifted = on_session_axis(recording)

    assert shifted.times[0] == 0.0
    np.testing.assert_array_equal(shifted.times, recording.times - 1000.0)
    assert shifted.triggers[1] == Trigger(20.0, 3)
    assert shifted.name == recording.name


def test_the_baseline_resolves_from_the_runs_own_triggers(recording: Recording) -> None:
    run = prepare_run(recording, PROTOCOL, ProtocolBaseline())

    assert run.window == BaselineWindow(0.0, 20.0)
    assert run.rule == ProtocolBaseline()
    assert run.context().baseline == run.window
    assert run.context().channels == recording.channels
    assert run.name == recording.name


def test_the_flags_are_the_sessions(recording: Recording) -> None:
    run = prepare_run(recording, None, FirstSeconds(20.0))

    assert run.flags is not None
    assert run.flags.window == BaselineWindow(0.0, 20.0)
    assert run.flags.pairs_with(Flag.BAD) == ("S2_D2",)


def test_flags_are_none_when_quality_is_unavailable(recording: Recording) -> None:
    one_wavelength = replace(
        recording,
        intensities=recording.intensities[:, :4],
        channels=recording.channels[:4],
        montage=None,
    )

    run = prepare_run(one_wavelength, None, FirstSeconds(20.0))

    assert run.flags is None


def test_an_unresolvable_baseline_names_the_run(recording: Recording) -> None:
    silent = replace(recording, name="silent", triggers=())

    with pytest.raises(ValueError, match="silent: the baseline \\(protocol baseline\\)"):
        prepare_run(silent, PROTOCOL, ProtocolBaseline())
    with pytest.raises(ValueError, match="can't be resolved; check the run's triggers or"):
        prepare_run(silent, None, ProtocolBaseline())


def test_the_age_and_ts_rate_reach_the_context(recording: Recording) -> None:
    run = prepare_run(
        recording,
        PROTOCOL,
        FirstSeconds(20.0),
        participant_age_years=30,
        processing_sample_rate_hz=4.5,
    )

    context = run.context()

    assert (context.participant_age_years, context.processing_sample_rate_hz) == (30, 4.5)
    assert context.baseline == run.window
    assert (
        prepare_run(recording, PROTOCOL, FirstSeconds(20.0)).context().processing_sample_rate_hz
        is None
    )
