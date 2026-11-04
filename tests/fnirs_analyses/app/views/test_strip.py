"""Tests for app/views/classify/strip.py: the cells of the last 2 minutes, with and without
scores, and their geometry."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from fnirs_analyses.app.theme import DATA_COLORS, NEUTRAL_CLASS, TOKENS, mix
from fnirs_analyses.app.views.classify.strip import (
    Rect,
    StripCell,
    StripRow,
    StripTick,
    StripView,
    TextRole,
    strip_geometry,
    strip_height,
    strip_view,
)
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import (
    BlockScore,
    BlockScores,
    Scores,
    Switch,
    SwitchKind,
    score_trials,
)
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.events import Marker, MarkerMap
from fnirs_analyses.session.commands import LoadModel
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

COLORS = (NEUTRAL_CLASS, DATA_COLORS[0])  # rest, task
REST, TASK = 0, 1
# Every block start of the synthetic recording: 0, 20, 30, 45, 55, 70, 80, 95, 105 s.
MARKERS = helpers.as_recording(helpers.synthetic_recording()).markers


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory) -> Snapshot:
    recording = helpers.classify_recording(np.random.default_rng(0))
    folder = tmp_path_factory.mktemp("models") / "model.json"
    helpers.fixture_model(folder, recording)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))
    return helpers.session_at(recording, 60.0, settings, [LoadModel(folder)])


def blocks_of(*spans: tuple[float, float | None, int]) -> BlockScores:
    """Return blocks from ``(onset, next onset, expected class)``."""
    return BlockScores(
        tuple(
            BlockScore(
                Marker(onset, "m"),
                next_onset,
                expected,
                None,
                np.nan,
                False,
                Switch(SwitchKind.PENDING),
            )
            for onset, next_onset, expected in spans
        )
    )


def with_predictions(
    snapshot: Snapshot,
    ends: np.ndarray,
    predicted: np.ndarray,
    blocks: BlockScores,
    newest: float,
) -> Snapshot:
    """Return ``snapshot`` with hand-made predictions, scored against ``blocks``, its newest sample
    at ``newest`` and all the recording's markers."""
    n = len(ends)
    predictions = Predictions(ends, np.eye(2)[predicted], np.full(n, np.nan), np.full(n, np.nan))
    trials = score_trials(predictions, helpers.REST_VS_TASK, ())
    model = dataclasses.replace(
        snapshot.model,
        predictions=predictions,
        scores=Scores(trials, blocks),
        scoring_off=None,
    )
    stream = dataclasses.replace(snapshot.stream, newest_time=newest)
    return dataclasses.replace(snapshot, model=model, stream=stream, markers=MARKERS)


@pytest.fixture
def scored(snapshot: Snapshot) -> Snapshot:
    """Ends 50–200: task until 99, rest after; a task block from 60 s, a rest block from 105 s."""
    ends = np.arange(50.0, 201.0)
    predicted = np.where(ends < 100, TASK, REST)
    blocks = blocks_of((60.0, 105.0, TASK), (105.0, None, REST))
    return with_predictions(snapshot, ends, predicted, blocks, 200.0)


def row(view: StripView, label: str) -> StripRow:
    return next(row for row in view.rows if row.label == label)


def test_only_cells_inside_the_window_are_shown(scored: Snapshot) -> None:
    view = strip_view(scored, scored.model, COLORS)

    ends = [cell.end_seconds for cell in row(view, "Predicted").cells]
    assert (view.start_seconds, view.end_seconds) == (80.0, 200.0)
    assert ends == list(np.arange(81.0, 201.0))


def test_the_rows_with_scores(scored: Snapshot) -> None:
    view = strip_view(scored, scored.model, COLORS)

    assert [(row.label, row.height_px) for row in view.rows] == [
        ("Predicted", 26),
        ("Differs", 6),
        ("Expected", 26),
    ]
    differs = [cell.end_seconds for cell in row(view, "Differs").cells]
    assert differs == [100.0, 101.0, 102.0, 103.0, 104.0]
    assert {cell.color for cell in row(view, "Differs").cells} == {DATA_COLORS[1]}
    assert row(view, "Expected").cells[0] == StripCell(81.0, DATA_COLORS[0])
    assert row(view, "Expected").cells[-1] == StripCell(200.0, NEUTRAL_CLASS)


def test_a_cell_is_colored_by_the_class_at_its_own_end(scored: Snapshot) -> None:
    expected = row(strip_view(scored, scored.model, COLORS), "Expected").cells

    colors = {cell.end_seconds: cell.color for cell in expected}
    assert (colors[104.0], colors[105.0]) == (DATA_COLORS[0], NEUTRAL_CLASS)


def test_a_model_that_lags_looks_late(snapshot: Snapshot) -> None:
    ends = np.arange(50.0, 201.0)
    predicted = np.where(ends < 110, TASK, REST)  # goes on saying task 5 s past the 105 s marker
    blocks = blocks_of((60.0, 105.0, TASK), (105.0, None, REST))
    lagging = with_predictions(snapshot, ends, predicted, blocks, 200.0)

    differs = row(strip_view(lagging, lagging.model, COLORS), "Differs").cells

    assert [cell.end_seconds for cell in differs] == [105.0, 106.0, 107.0, 108.0, 109.0]


def test_unscored_ends_have_no_expected_cell(snapshot: Snapshot) -> None:
    ends = np.arange(50.0, 101.0)
    predicted = np.full(len(ends), TASK)
    blocks = blocks_of((70.0, None, TASK))

    sparse = with_predictions(snapshot, ends, predicted, blocks, 100.0)

    view = strip_view(sparse, sparse.model, COLORS)

    expected_ends = [cell.end_seconds for cell in row(view, "Expected").cells]
    assert expected_ends == list(np.arange(70.0, 101.0))
    assert row(view, "Differs").cells == ()


def test_the_summary_counts_changes_and_differing_seconds(scored: Snapshot) -> None:
    view = strip_view(scored, scored.model, COLORS)

    assert view.summary == "Prediction changed 1 time · differs from expected in 5 of 120 s"


def test_the_legend_has_the_classes_and_differs(scored: Snapshot) -> None:
    legend = strip_view(scored, scored.model, COLORS).legend

    assert [(item.kind, item.colors, item.text) for item in legend] == [
        ("swatch", (NEUTRAL_CLASS,), "rest"),
        ("swatch", (DATA_COLORS[0],), "task"),
        ("bar", (DATA_COLORS[1],), "differs from expected"),
    ]


def test_the_axis_and_ticks_lie_inside_the_window(scored: Snapshot) -> None:
    view = strip_view(scored, scored.model, COLORS)

    assert view.axis == (100.0, 120.0, 140.0, 160.0, 180.0)
    assert view.ticks == (
        StripTick(80.0, "2 · rest"),
        StripTick(95.0, "3 · task"),
        StripTick(105.0, "2 · rest"),
    )
    assert view.now_label == "now 200 s"
    assert view.subtitle == "· one cell per second"


# without scores


def unscored(snapshot: Snapshot, probabilities: np.ndarray, newest: float) -> Snapshot:
    """Return ``snapshot`` with scoring off and predictions ending at ``newest`` − n + 1 … newest,
    one per second, with the given ``(n, 2)`` probabilities."""
    n = len(probabilities)
    ends = newest - n + 1 + np.arange(n, dtype=float)
    predictions = Predictions(ends, probabilities, np.full(n, np.nan), np.full(n, np.nan))
    model = dataclasses.replace(
        snapshot.model,
        predictions=predictions,
        scores=None,
        scoring_off="No marker stream",
    )
    stream = dataclasses.replace(snapshot.stream, newest_time=newest)
    return dataclasses.replace(snapshot, model=model, stream=stream)


@pytest.fixture
def plain(snapshot: Snapshot) -> Snapshot:
    """Rest with P 1.00 for ends 50–100."""
    return unscored(snapshot, np.tile([1.0, 0.0], (51, 1)), 100.0)


def test_without_scores_the_rows_show_the_predictions_and_how_sure_they_are(
    plain: Snapshot,
) -> None:
    view = strip_view(plain, plain.model, COLORS)

    assert [(row.label, row.height_px) for row in view.rows] == [
        ("Predicted", 26),
        ("Confidence", 6),
    ]
    assert view.summary == "Prediction changed 0 times · mean P 1.00 · uncertain 0 of 51 s"


def test_confidence_is_shaded_from_chance_to_one(snapshot: Snapshot) -> None:
    probabilities = np.array([[0.5, 0.5], [0.25, 0.75], [1.0, 0.0], [0.45, 0.55]])
    shaded = unscored(snapshot, probabilities, 100.0)

    view = strip_view(shaded, shaded.model, COLORS)

    assert [cell.color for cell in row(view, "Confidence").cells] == [
        TOKENS.bg_track,
        mix(TOKENS.bg_track, TOKENS.text_secondary, 0.5),
        TOKENS.text_secondary,
        mix(TOKENS.bg_track, TOKENS.text_secondary, 0.1),
    ]
    # P 0.50 and P 0.55 are below 0.60; the mean is (0.5 + 0.75 + 1 + 0.55) / 4
    assert view.summary == "Prediction changed 3 times · mean P 0.70 · uncertain 2 of 4 s"


def test_the_legend_has_the_classes_and_confidence(plain: Snapshot) -> None:
    legend = strip_view(plain, plain.model, COLORS).legend

    assert [(item.kind, item.text) for item in legend] == [
        ("swatch", "rest"),
        ("swatch", "task"),
        ("gradient", "confidence, chance → P 1.00"),
    ]
    assert legend[2].colors == (TOKENS.bg_track, TOKENS.text_secondary)


def test_without_a_marker_map_the_ticks_are_raw_values(scored: Snapshot) -> None:
    settings = dataclasses.replace(scored.settings, markers=MarkerMap())
    raw = dataclasses.replace(scored, settings=settings)

    view = strip_view(raw, raw.model, COLORS)

    assert [tick.label for tick in view.ticks] == ["2", "3", "2"]
    assert view.subtitle == "· one cell per second"


def test_the_running_session_fills_the_strip_from_the_first_prediction(
    snapshot: Snapshot,
) -> None:
    view = strip_view(snapshot, snapshot.model, COLORS)

    assert view.start_seconds == -60.0
    assert row(view, "Predicted").cells[0].end_seconds == 30.5
    assert view.axis == (0.0, 20.0, 40.0)


# geometry

WIDTH = 96 + 1000 + 24  # 10 px per second over 100 s


def text_width(text: str) -> float:
    return 6.0 * len(text)


def hand_made(
    *cells: StripCell, ticks: tuple[StripTick, ...] = (), axis: tuple[float, ...] = ()
) -> StripView:
    return StripView(
        title="Last 2 minutes",
        subtitle="",
        legend=(),
        start_seconds=0.0,
        end_seconds=100.0,
        step_seconds=1.0,
        ticks=ticks,
        ticks_note="",
        rows=(StripRow("Predicted", 26, cells), StripRow("Differs", 6, ())),
        axis=axis,
        now_label="now 100 s",
        summary="",
    )


def test_cells_are_placed_on_the_time_axis_with_a_gap() -> None:
    view = hand_made(StripCell(1.0, "#111111"), StripCell(50.0, "#222222"))

    geometry = strip_geometry(view, WIDTH, text_width)

    assert geometry.cells == (
        (Rect(96, 22, 9, 26), "#111111"),
        (Rect(586, 22, 9, 26), "#222222"),
    )
    assert geometry.tracks == (Rect(96, 22, 1000, 26), Rect(96, 54, 1000, 6))
    assert geometry.now_line == Rect(1096, 18, 0, 46)
    assert geometry.height == strip_height(view) == 88


def test_a_cell_overlapping_the_window_start_is_clipped() -> None:
    geometry = strip_geometry(hand_made(StripCell(0.5, "#111111")), WIDTH, text_width)

    assert geometry.cells == ((Rect(96, 22, 4, 26), "#111111"),)


def test_narrow_cells_have_no_gap() -> None:
    geometry = strip_geometry(hand_made(StripCell(50.0, "#111111")), 96 + 200 + 24, text_width)

    assert geometry.cells[0][0].width == pytest.approx(2.0)


def test_row_labels_are_centred_on_their_rows() -> None:
    geometry = strip_geometry(hand_made(), WIDTH, text_width)

    labels = {box.text: box.rect for box in geometry.texts if box.role is TextRole.LABEL}
    assert labels == {
        "Markers": Rect(0, 0, 86, 18),
        "Predicted": Rect(0, 27, 86, 16),
        "Differs": Rect(0, 49, 86, 16),
    }


def test_a_tick_label_that_does_not_fit_before_the_next_tick_is_dropped() -> None:
    ticks = (StripTick(10.0, "long label"), StripTick(12.0, "b"))

    geometry = strip_geometry(hand_made(ticks=ticks), WIDTH, text_width)

    assert len(geometry.tick_lines) == 2
    assert [box.text for box in geometry.texts if box.role is TextRole.TICK] == ["b"]


def test_an_axis_label_close_to_now_is_dropped() -> None:
    geometry = strip_geometry(hand_made(axis=(20.0, 95.0)), WIDTH, text_width)

    axis = [box for box in geometry.texts if box.role is TextRole.AXIS]
    assert [(box.text, box.rect.x) for box in axis] == [("20", 290.0)]
    now = next(box for box in geometry.texts if box.role is TextRole.NOW)
    assert now.rect == Rect(1046, 68, 54, 16)


def test_the_ticks_note_replaces_missing_ticks() -> None:
    view = dataclasses.replace(hand_made(), ticks_note="no marker stream")

    geometry = strip_geometry(view, WIDTH, text_width)

    assert TextRole.NOTE in [box.role for box in geometry.texts]
