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

    assert (now.headline, now.probability, now.since) == ("tapping", "P 0.92", "since 213.5 s")
    # The newest end is 214.468 s; its label time, 209.468 s, is just before the 209.9 s trigger.
    assert now.expected.class_name == "rest"
    assert now.expected.detail == "trigger 2 · rest at 199.9 s + 5 s delay"
    assert now.expected.status is Status.BAD


def test_the_tiles(view: ClassifyView) -> None:
    accuracy, blocks, switch = view.scores.tiles

    assert (accuracy.number, accuracy.suffix) == ("0.78", "chance 0.50")
    assert accuracy.sub_caption == "over 185 scored seconds"
    assert blocks.number == "16 of 18"
    assert switch.number == "6.4 s"
    assert switch.sub_caption == "from trigger, over the 17 blocks that switched"


def test_the_confusion_table(view: ClassifyView) -> None:
    rows = [[cell.text for cell in row.cells] for row in view.scores.confusion.rows]

    assert rows == [["rest", "74", "21", "0.78"], ["tapping", "19", "71", "0.79"]]


def test_the_completed_blocks(view: ClassifyView) -> None:
    blocks = view.scores.blocks

    assert len(blocks.rows) == 6
    assert blocks.footer == "12 earlier blocks · wrong blocks are highlighted"
    newest = blocks.rows[0].cells
    assert (newest[0].text, newest[1].muted_prefix, newest[1].text) == ("190.0 s", "6 ·", "ring")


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

    assert strip.summary == "Prediction changed 12 times · differs from expected in 26 of 120 s"
    assert [tick.label for tick in strip.ticks[-2:]] == ["2 · rest", "7 · little"]


def test_the_behaviour(view: ClassifyView) -> None:
    behaviour = view.scores.behaviour

    assert [(tile.number, tile.sub_caption) for tile in behaviour.tiles] == [
        ("6.2", "over 185 predictions"),
        ("9.0 s", "over 19 completed holds"),
        ("4 %", "P(predicted) < 0.60"),
    ]
    rows = [[cell.text for cell in row.cells] for row in behaviour.per_class.rows]
    assert rows == [["rest", "50 %", "0.94", "9.0 s"], ["tapping", "50 %", "0.92", "12.0 s"]]
