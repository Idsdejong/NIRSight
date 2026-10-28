"""The Classify view of the reference run at 215 s: S01R2 with the S01R1 LDA bundle (spec
"Reference numbers"), as the Classify artboard shows it, with our frozen numbers."""

from __future__ import annotations

import pytest

from fnirs_analyses.app.views.classify import ClassifyView, classify_view
from fnirs_analyses.app.views.common import Definition, Status, StatusLineView
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def view(tmp_path_factory: pytest.TempPathFactory) -> ClassifyView:
    if not all(path.is_file() for path in helpers.REFERENCE_FILES):
        pytest.skip("needs S01R1 and S01R2")
    reference = helpers.reference_run(tmp_path_factory.mktemp("bundles") / "s01r1_lda")
    return classify_view(reference.at_split)


def test_the_context_names_both_runs(view: ClassifyView) -> None:
    assert view.context == "S01R2_TRIM.nirs at 215.0 s · model trained on S01R1_TRIM.nirs"


def test_the_prediction_now(view: ClassifyView) -> None:
    now = view.now

    assert (now.headline, now.probability, now.since) == ("tapping", "P 1.00", "since 213.0 s")
    assert now.expected.class_name == "tapping"
    assert now.expected.detail == "trigger 7 · little at 209.9 s + 5 s delay"
    assert now.expected.status is Status.GOOD


def test_the_tiles(view: ClassifyView) -> None:
    accuracy, blocks, switch = view.scores.tiles

    assert (accuracy.number, accuracy.suffix) == ("0.70", "chance 0.50")
    assert accuracy.sub_caption == "over 186 scored seconds"
    assert blocks.number == "12 of 19"
    assert switch.number == "7.0 s"
    assert switch.sub_caption == "from trigger, over the 18 blocks that switched"


def test_the_confusion_table(view: ClassifyView) -> None:
    rows = [[cell.text for cell in row.cells] for row in view.scores.confusion.rows]

    assert rows == [["rest", "65", "29", "0.69"], ["tapping", "27", "65", "0.71"]]


def test_the_completed_blocks(view: ClassifyView) -> None:
    blocks = view.scores.blocks

    assert len(blocks.rows) == 6
    assert blocks.footer == "13 earlier blocks · wrong blocks are highlighted"
    newest = blocks.rows[0].cells
    assert (newest[0].text, newest[1].muted_prefix, newest[1].text) == ("199.9 s", "2 ·", "rest")


def test_the_checks(view: ClassifyView) -> None:
    lines = view.checks.lines

    assert lines[0] == StatusLineView(Status.GOOD, "Channels", "48 of 48 matched")
    assert StatusLineView(Status.WARNING, "To check", "· SCI 0.80, kept", "S3_D3") in lines


def test_the_classes_use_the_protocol_names(view: ClassifyView) -> None:
    assert view.sidebar.definitions[0] == Definition(
        "Classes",
        "rest ← 2 · rest\ntapping ← 3 · thumb, 4 · index, 5 · middle, 6 · ring, 7 · little",
    )


def test_the_strip(view: ClassifyView) -> None:
    strip = view.strip

    assert strip.summary == "Prediction changed 14 times · differs from expected in 40 of 120 s"
    assert [tick.label for tick in strip.ticks[-2:]] == ["2 · rest", "7 · little"]


def test_the_behaviour(view: ClassifyView) -> None:
    behaviour = view.scores.behaviour

    assert [(tile.number, tile.sub_caption) for tile in behaviour.tiles] == [
        ("6.8", "over 186 predictions"),
        ("8.0 s", "over 21 completed holds"),
        ("3 %", "P(predicted) < 0.60"),
    ]
    rows = [[cell.text for cell in row.cells] for row in behaviour.per_class.rows]
    assert rows == [["rest", "49 %", "0.93", "8.0 s"], ["tapping", "51 %", "0.94", "7.5 s"]]
