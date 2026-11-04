"""The Scores card: balanced accuracy, blocks right and the switch delay as tiles, the confusion
table, the newest completed blocks and the balanced accuracy against the time since a trial's
onset. Without scores it holds one line saying why.

The accuracy is the objective experiments select by (``selection_objective``), and the confusion
table pools the same trial-locked predictions, so the app and a paper show the same number.

Then, with or without scores, the Behaviour section: what the predictions alone say (switches per
minute, the median hold, the uncertain share, and per class). Numbers only: no warnings.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Align, TableCell, TableRow, TableView, TileView
from fnirs_analyses.app.views.formatting import count, number, percent, seconds
from fnirs_analyses.app.views.plot import Curve, PlotView
from fnirs_analyses.session.snapshot import (
    OBJECTIVE_SECONDS,
    UNCERTAIN_PROBABILITY,
    Behaviour,
    BlockScore,
    BlockScores,
    ModelStatus,
    Snapshot,
    SwitchKind,
    TrialConfusion,
    TrialScores,
    objective_trials,
    selection_objective,
    trial_confusion,
)

BLOCK_ROWS = 6
_OBJECTIVE_SPAN = f"t = {OBJECTIVE_SECONDS[0]:g}–{OBJECTIVE_SECONDS[1]:g} s since onset"


@dataclass(frozen=True, slots=True)
class BehaviourView:
    """The Behaviour section: three tiles, a row per class, and a muted note."""

    tiles: tuple[TileView, ...]
    per_class: TableView
    note: str


@dataclass(frozen=True, slots=True)
class ScoresView:
    """The Scores card.

    - ``up_to``: ``"up to 215.0 s"``.
    - ``off``: why scoring is off; then the tiles and tables are empty.
    - ``behaviour``: None without predictions.
    """

    up_to: str
    off: str | None
    tiles: tuple[TileView, ...] = ()
    confusion: TableView | None = None
    confusion_note: str = ""
    blocks: TableView | None = None
    blocks_note: str = ""
    trials: PlotView | None = None
    trials_note: str = ""
    behaviour: BehaviourView | None = None


def scores_view(snapshot: Snapshot, model: ModelStatus, colors: tuple[str, ...]) -> ScoresView:
    """Return the Scores card for the loaded ``model``; ``colors`` are the class colors."""
    up_to = f"up to {seconds(snapshot.stream.newest_time)}"
    names = model.info.classes.names
    behaviour = (
        None
        if model.behaviour is None
        else _behaviour(model.behaviour, len(model.predictions), names, colors)
    )
    if model.scores is None:
        return ScoresView(up_to, model.scoring_off or "Scoring is off", behaviour=behaviour)
    trials, blocks = model.scores.trials, model.scores.blocks
    return ScoresView(
        up_to=up_to,
        off=None,
        tiles=(
            _accuracy_tile(trials),
            _blocks_tile(blocks, len(names)),
            _switch_tile(blocks),
        ),
        confusion=_confusion(trial_confusion(trials), names),
        confusion_note=f"rows = expected class · pooled over {_OBJECTIVE_SPAN}",
        blocks=_blocks(blocks, names),
        blocks_note="newest first · marker names from the marker map",
        trials=_trials(trials),
        trials_note=_trials_note(trials),
        behaviour=behaviour,
    )


# One entry is enough: the session keeps its scores until the log changes, so the card sees the
# same object, and an unchanged view isn't drawn again.
@lru_cache(maxsize=1)
def _trials(trials: TrialScores) -> PlotView:
    """Return the balanced accuracy against the time since onset, with chance dashed."""
    times = trials.times_seconds
    chance = np.full(len(times), trials.chance)
    chance.flags.writeable = False
    curves = (
        Curve("Balanced accuracy", TOKENS.text, times, trials.balanced_accuracy),
        Curve("Chance", TOKENS.text_muted, times, chance, dashed=True),
    )
    return PlotView(
        title="Balanced accuracy",
        unit="against the time since onset (s)",
        curves=curves,
        bands=(),
        marks=(),
        x_range=(float(times[0]), float(times[-1])),
        zero_line=False,
        show_x_axis=True,
        y_range=(0.0, 1.0),
    )


def _trials_note(trials: TrialScores) -> str:
    most = int(trials.n_trials.max(initial=0))
    return f"the latest prediction at each time · up to {most} trial{'' if most == 1 else 's'}"


def _accuracy_tile(trials: TrialScores) -> TileView:
    most = objective_trials(trials)
    return TileView(
        number(selection_objective(trials)),
        f"chance {trials.chance:.2f}",
        "balanced accuracy",
        f"mean over {_OBJECTIVE_SPAN}, up to {most} trial{'' if most == 1 else 's'}",
    )


def _blocks_tile(blocks: BlockScores, n_classes: int) -> TileView:
    rule = (
        "mean P(expected) over the block > 0.5"
        if n_classes == 2
        else "highest mean probability over the block"
    )
    return TileView(count(blocks.n_right, len(blocks.completed)), "", "blocks right", rule)


def _switch_tile(blocks: BlockScores) -> TileView:
    n = len(blocks.switch_seconds)
    which = "block that switched" if n == 1 else "blocks that switched"
    return TileView(
        seconds(blocks.median_switch_seconds),
        "",
        "median switch delay",
        f"from marker, over the {n} {which}",
    )


def _confusion(confusion: TrialConfusion, names: tuple[str, ...]) -> TableView:
    columns = (
        TableCell("Expected"),
        *(TableCell(f"Predicted {name}", Align.RIGHT) for name in names),
        TableCell("Recall", Align.RIGHT),
    )
    rows = tuple(
        TableRow(
            (
                TableCell(name),
                *(
                    TableCell(str(int(n)), Align.RIGHT, bold=column == row)
                    for column, n in enumerate(confusion.counts[row])
                ),
                TableCell(number(float(confusion.recall[row])), Align.RIGHT),
            )
        )
        for row, name in enumerate(names)
    )
    return TableView(columns, rows)


_BLOCK_COLUMNS = (
    TableCell("Onset"),
    TableCell("Marker"),
    TableCell("Expected"),
    TableCell("Predicted"),
    TableCell("Mean P(expected)", Align.RIGHT),
    TableCell("Switched after"),
)


def _blocks(blocks: BlockScores, names: tuple[str, ...]) -> TableView:
    completed = blocks.completed
    shown = completed[::-1][:BLOCK_ROWS]
    earlier = len(completed) - len(shown)
    footer = "wrong blocks are highlighted"
    if earlier:
        footer = f"{earlier} earlier block{'' if earlier == 1 else 's'} · {footer}"
    rows = tuple(_block_row(block, names) for block in shown)
    return TableView(_BLOCK_COLUMNS, rows, footer if completed else "no completed block yet")


def _block_row(block: BlockScore, names: tuple[str, ...]) -> TableRow:
    predicted = "–" if block.predicted is None else names[block.predicted]
    return TableRow(
        (
            TableCell(seconds(block.marker.time), mono=True),
            TableCell(block.marker.value),
            TableCell(names[block.expected]),
            TableCell(predicted, bold=not block.right),
            TableCell(number(block.mean_probability), Align.RIGHT),
            TableCell(_switched(block, names)),
        ),
        highlighted=not block.right,
    )


_BEHAVIOUR_COLUMNS = (
    TableCell("Class"),
    TableCell("Share", Align.RIGHT),
    TableCell("Mean P when predicted", Align.RIGHT),
    TableCell("Median hold", Align.RIGHT),
)


def _behaviour(
    behaviour: Behaviour, n_predictions: int, names: tuple[str, ...], colors: tuple[str, ...]
) -> BehaviourView:
    holds = behaviour.switches
    hold_caption = (
        f"over {holds} completed hold{'' if holds == 1 else 's'}"
        if holds
        else "no completed hold yet"
    )
    tiles = (
        TileView(
            number(behaviour.switches_per_minute, ".1f"),
            "",
            "switches per minute",
            f"over {n_predictions} prediction{'' if n_predictions == 1 else 's'}",
        ),
        TileView(seconds(behaviour.median_hold_seconds), "", "median hold", hold_caption),
        TileView(
            percent(behaviour.uncertain_share),
            "",
            "uncertain",
            f"P(predicted) < {UNCERTAIN_PROBABILITY:.2f}",
        ),
    )
    rows = tuple(
        TableRow(
            (
                TableCell(name, swatch=colors[index]),
                TableCell(percent(float(behaviour.share[index])), Align.RIGHT),
                TableCell(number(float(behaviour.mean_probability[index])), Align.RIGHT),
                TableCell(seconds(float(behaviour.median_hold_by_class[index])), Align.RIGHT),
            )
        )
        for index, name in enumerate(names)
    )
    note = "from the predictions alone · a hold ends at a switch"
    return BehaviourView(tiles, TableView(_BEHAVIOUR_COLUMNS, rows), note)


def _switched(block: BlockScore, names: tuple[str, ...]) -> str:
    match block.switch.kind:
        case SwitchKind.SECONDS:
            return seconds(block.switch.seconds)
        case SwitchKind.ALREADY:
            return f"already {names[block.expected]}"
        case SwitchKind.NEVER:
            return "never"
        case _:
            return "–"
