"""Run designs for the stimulus screen, and the seeded draw of a run's steps from one.

A run design is data in the dataset's ``stimulus.json``: an optional start phase, the conditions
(a marker value with its repetitions) of ``trial_seconds`` each, a gap between trials of a whole
number of steps between two lengths, and an optional end phase. Marker values are integers 1–255,
the range a trigger can carry. ``draw_run`` turns a design, a seed and a run number into the
steps the screen shows; the same three always give the same steps.

The file::

    {"format": "fnirs-analyses/stimulus", "version": 2, "trigger_stream": "Trigger",
     "designs": [{"name": "random", "start": {"value": 1, "seconds": 30},
                  "conditions": [{"value": 3, "repetitions": 4}, …], "trial_seconds": 10,
                  "gap": {"value": 2, "min_seconds": 12, "max_seconds": 20, "step_seconds": 1},
                  "order": "rounds", "max_in_a_row": 1, "gap_around": false,
                  "end": {"value": 8, "seconds": 30}}]}
"""

from __future__ import annotations

import bisect
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import accumulate, pairwise

import numpy as np

from fnirs_analyses.core.json_files import (
    check_header,
    check_keys,
    header,
    require_list,
    require_number,
    require_object,
    require_text,
)

FORMAT = "fnirs-analyses/stimulus"
VERSION = 2
MAX_VALUE = 255
SHUFFLE_TRIES = 10_000
_STEP_TOLERANCE = 1e-9


@dataclass(frozen=True, slots=True)
class Phase:
    """A fixed stretch with one marker ``value``, ``seconds`` long (the start or the end), and
    the ``text`` the screen shows during it (None: the fixation cross)."""

    value: int
    seconds: float
    text: str | None = None

    def __post_init__(self) -> None:
        _check_value(self.value, "A phase")
        _check_seconds(self.seconds, "A phase")
        if self.text is not None and not self.text.strip():
            raise ValueError("A phase's text is empty; leave it out to show the cross")

    def to_dict(self) -> dict[str, object]:
        """Return ``{"value": …, "seconds": …}``, with ``"text"`` when the phase has one."""
        data: dict[str, object] = {"value": self.value, "seconds": self.seconds}
        return data if self.text is None else data | {"text": self.text}

    @classmethod
    def from_dict(cls, data: Mapping[str, object], what: str) -> Phase:
        """Return the phase in ``data``; ``what`` names it in errors."""
        check_keys(data, ("value", "seconds"), what, ("text",))
        text = data.get("text")
        return cls(
            _integer(data["value"], f"{what} value"),
            _number(data["seconds"], what),
            None if text is None else require_text(text, f"{what} text"),
        )


@dataclass(frozen=True, slots=True)
class Gap:
    """The stretch between trials, with marker ``value``: ``min_seconds`` plus a whole number of
    ``step_seconds``, up to ``max_seconds``, each length equally likely."""

    value: int
    min_seconds: float
    max_seconds: float
    step_seconds: float = 1.0

    def __post_init__(self) -> None:
        _check_value(self.value, "The gap")
        _check_seconds(self.min_seconds, "The gap's minimum")
        _check_seconds(self.step_seconds, "The gap's step")
        if not (math.isfinite(self.max_seconds) and self.max_seconds >= self.min_seconds):
            raise ValueError(
                f"The gap's maximum must be at least its minimum {self.min_seconds} s; "
                f"got {self.max_seconds}"
            )
        steps = (self.max_seconds - self.min_seconds) / self.step_seconds
        if abs(steps - round(steps)) > _STEP_TOLERANCE:
            raise ValueError(
                f"The gap's {self.min_seconds}–{self.max_seconds} s is not a whole number of "
                f"{self.step_seconds} s steps; change the step or the bounds"
            )

    @property
    def lengths(self) -> int:
        """Return how many lengths the gap can take."""
        return round((self.max_seconds - self.min_seconds) / self.step_seconds) + 1

    def to_dict(self) -> dict[str, object]:
        """Return the gap's JSON object."""
        return {
            "value": self.value,
            "min_seconds": self.min_seconds,
            "max_seconds": self.max_seconds,
            "step_seconds": self.step_seconds,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Gap:
        """Return the gap in ``data``."""
        check_keys(data, ("value", "min_seconds", "max_seconds"), "The gap", ("step_seconds",))
        return cls(
            _integer(data["value"], "The gap's value"),
            _number(data["min_seconds"], "The gap's min_seconds"),
            _number(data["max_seconds"], "The gap's max_seconds"),
            _number(data.get("step_seconds", 1.0), "The gap's step_seconds"),
        )


class TrialOrder(StrEnum):
    """How a run orders its trials: the listed order cycled, rounds of every condition once
    each shuffled on its own, or all trials shuffled together."""

    LISTED = "listed"
    ROUNDS = "rounds"
    SHUFFLED = "shuffled"


@dataclass(frozen=True, slots=True)
class RunDesign:
    """One kind of run.

    - ``conditions``: ``(marker value, repetitions)``, in the order the rounds list them. A run
      has as many rounds as the repetitions' greatest common divisor, and every round holds the
      same share of each condition: 4 of each gives 4 rounds of one each; 9, 6 and 3 give 3
      rounds of 3, 2 and 1.
    - ``order``: ``LISTED`` cycles the rounds as listed; ``ROUNDS`` shuffles each round on its
      own, so the conditions keep their proportions all through the run; ``SHUFFLED`` shuffles
      all trials together. The two random orders are redrawn until no value comes more than
      ``max_in_a_row`` times in a row; ``LISTED`` ignores it.
    - ``gap``: between consecutive trials; with ``gap_around`` also before the first and after
      the last, with ``gap_after_last`` after the last only. None puts trials back to back.
    - ``cue_texts``: ``(marker value, text)`` for conditions whose cue shows that text instead of
      the marker's name, such as ``(9, "+")`` for a cued rest that looks like the pause.
    """

    name: str
    start: Phase | None
    conditions: tuple[tuple[int, int], ...]
    trial_seconds: float
    gap: Gap | None
    order: TrialOrder
    max_in_a_row: int = 2
    gap_around: bool = False
    end: Phase | None = None
    gap_after_last: bool = False
    cue_texts: tuple[tuple[int, str], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "conditions", tuple(tuple(pair) for pair in self.conditions))
        object.__setattr__(self, "cue_texts", tuple(tuple(pair) for pair in self.cue_texts))
        if not self.name.strip():
            raise ValueError("A run design needs a name")
        what = f"Design {self.name}"
        object.__setattr__(self, "order", _trial_order(self.order, what))
        values = [value for value, _ in self.conditions]
        for value, repetitions in self.conditions:
            _check_value(value, f"{what}: a condition")
            if not (isinstance(repetitions, int) and repetitions >= 1):
                raise ValueError(f"{what}: condition {value} needs 1 or more repetitions")
        repeated = sorted(value for value, count in Counter(values).items() if count > 1)
        if repeated:
            raise ValueError(f"{what}: condition {repeated[0]} is listed twice; list it once")
        _check_seconds(self.trial_seconds, f"{what}: a trial")
        if not (isinstance(self.max_in_a_row, int) and self.max_in_a_row >= 1):
            raise ValueError(f"{what}: max_in_a_row must be 1 or more; got {self.max_in_a_row}")
        if self.start is None and self.end is None and not self.conditions:
            raise ValueError(f"{what} has no start, no conditions and no end; give it one")
        for value, text in self.cue_texts:
            if value not in values:
                raise ValueError(f"{what}: cue text for {value}, which is not a condition")
            if not (isinstance(text, str) and text.strip()):
                raise ValueError(f"{what}: condition {value}'s text is empty; leave it out")
        texted = [value for value, _ in self.cue_texts]
        if len(set(texted)) != len(texted):
            raise ValueError(f"{what}: a condition has two cue texts; give it one")

    def cue_text(self, value: int) -> str | None:
        """Return the text condition ``value``'s cue shows instead of its name (None: the
        name)."""
        return dict(self.cue_texts).get(value)

    @property
    def values(self) -> tuple[int, ...]:
        """Return the condition values in the listed order."""
        return tuple(value for value, _ in self.conditions)

    @property
    def trials(self) -> int:
        """Return the number of trials in a run."""
        return sum(repetitions for _, repetitions in self.conditions)

    def to_dict(self) -> dict[str, object]:
        """Return the design's JSON object."""
        return {
            "name": self.name,
            "start": None if self.start is None else self.start.to_dict(),
            "conditions": [
                {"value": value, "repetitions": repetitions}
                | ({} if self.cue_text(value) is None else {"text": self.cue_text(value)})
                for value, repetitions in self.conditions
            ],
            "trial_seconds": self.trial_seconds,
            "gap": None if self.gap is None else self.gap.to_dict(),
            "order": str(self.order),
            "max_in_a_row": self.max_in_a_row,
            "gap_around": self.gap_around,
            "gap_after_last": self.gap_after_last,
            "end": None if self.end is None else self.end.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> RunDesign:
        """Return the design in ``data``; raise ``ValueError`` saying what is wrong."""
        name = require_text(data.get("name"), "A design's name")
        what = f"Design {name}"
        check_keys(
            data,
            ("name", "conditions", "trial_seconds", "order"),
            what,
            ("start", "gap", "max_in_a_row", "gap_around", "gap_after_last", "end"),
        )
        conditions = []
        cue_texts = []
        for item in require_list(data["conditions"], f"{what}'s conditions"):
            item = require_object(item, f"{what}: a condition")
            check_keys(item, ("value", "repetitions"), f"{what}: a condition", ("text",))
            value = _integer(item["value"], f"{what}: a condition's value")
            conditions.append(
                (value, _integer(item["repetitions"], f"{what}: a condition's repetitions"))
            )
            if item.get("text") is not None:
                cue_texts.append((value, require_text(item["text"], f"{what}: a condition's text")))
        return cls(
            name=name,
            start=_optional_phase(data.get("start"), f"{what}'s start"),
            conditions=tuple(conditions),
            trial_seconds=_number(data["trial_seconds"], f"{what}'s trial_seconds"),
            gap=(
                None
                if data.get("gap") is None
                else Gap.from_dict(require_object(data["gap"], f"{what}'s gap"))
            ),
            order=_trial_order(data["order"], what),
            max_in_a_row=_integer(data.get("max_in_a_row", 2), f"{what}'s max_in_a_row"),
            gap_around=_flag(data.get("gap_around", False), f"{what}'s gap_around"),
            end=_optional_phase(data.get("end"), f"{what}'s end"),
            gap_after_last=_flag(data.get("gap_after_last", False), f"{what}'s gap_after_last"),
            cue_texts=tuple(cue_texts),
        )


@dataclass(frozen=True, slots=True)
class StimulusConfig:
    """A dataset's ``stimulus.json``: the LSL name of the trigger stream and the run designs."""

    trigger_stream: str = "Trigger"
    designs: tuple[RunDesign, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "designs", tuple(self.designs))
        if not self.trigger_stream.strip():
            raise ValueError("The trigger stream needs a name")
        names = [design.name for design in self.designs]
        repeated = sorted(name for name, count in Counter(names).items() if count > 1)
        if repeated:
            raise ValueError(f"Two designs are named {repeated[0]}; rename one")

    def design(self, name: str) -> RunDesign | None:
        """Return the design called ``name``, or None."""
        return next((design for design in self.designs if design.name == name), None)

    def to_dict(self) -> dict[str, object]:
        """Return the file's content, with its format header."""
        return {
            **header(FORMAT, VERSION),
            "trigger_stream": self.trigger_stream,
            "designs": [design.to_dict() for design in self.designs],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> StimulusConfig:
        """Return the config in ``data``; raise ``ValueError`` for another format or version."""
        check_header(data, FORMAT, VERSION)
        check_keys(data, ("format", "version", "designs"), "stimulus.json", ("trigger_stream",))
        designs = tuple(
            RunDesign.from_dict(require_object(item, "A design"))
            for item in require_list(data["designs"], "designs")
        )
        return cls(
            require_text(data.get("trigger_stream", "Trigger"), "trigger_stream"),
            designs,
        )


@dataclass(frozen=True, slots=True)
class Step:
    """One screen of a run: the marker ``value`` sent when it shows, how many ``seconds`` it
    lasts, whether it is a trial's ``cue`` (else a phase or a gap) and the ``text`` of a phase or
    of a cue its design gives one (None: the cue's word, or the cross)."""

    value: int
    seconds: float
    cue: bool
    text: str | None = None


def draw_run(design: RunDesign, seed: int, run: int) -> tuple[Step, ...]:
    """Return the steps of run ``run`` of ``design`` drawn with ``seed``.

    One generator, ``numpy.random.default_rng([seed, run])``, draws the trial order and then the
    gaps, so the same seed, run and design always give the same steps. Raise ``ValueError`` when
    no random order within ``max_in_a_row`` turns up in ``SHUFFLE_TRIES`` draws.
    """
    rng = np.random.default_rng([seed, run])
    order = _cycled(design) if design.order is TrialOrder.LISTED else _random(design, rng)
    gaps = _gap_lengths(design, len(order), rng)
    steps = [] if design.start is None else [_phase_step(design.start)]
    gap_value = 0 if design.gap is None else design.gap.value
    lengths = iter(gaps)
    if design.gap_around and gaps:
        steps.append(Step(gap_value, next(lengths), False))
    for index, value in enumerate(order):
        if index > 0 and design.gap is not None:
            steps.append(Step(gap_value, next(lengths), False))
        steps.append(Step(value, design.trial_seconds, True, design.cue_text(value)))
    if (design.gap_around or design.gap_after_last) and gaps:
        steps.append(Step(gap_value, next(lengths), False))
    if design.end is not None:
        steps.append(_phase_step(design.end))
    return tuple(steps)


def _phase_step(phase: Phase) -> Step:
    return Step(phase.value, phase.seconds, False, phase.text)


def onsets(steps: Sequence[Step]) -> tuple[float, ...]:
    """Return each step's onset in s from the run's start (the first is 0; none for no steps)."""
    if not steps:
        return ()
    return tuple(accumulate((step.seconds for step in steps[:-1]), initial=0.0))


def run_seconds(steps: Sequence[Step]) -> float:
    """Return a run's length in s: the sum of its steps."""
    return float(sum(step.seconds for step in steps))


def due_steps(onsets: Sequence[float], sent: int, elapsed: float) -> range:
    """Return the indices of the steps due by ``elapsed`` s that weren't sent: from ``sent`` (the
    count sent so far) to the last onset at or before ``elapsed``. A late or skipped tick gets
    every step it missed, in order."""
    due = bisect.bisect_right(onsets, elapsed)
    return range(sent, max(due, sent))


def pair_counts(runs: Sequence[Sequence[Step]]) -> dict[tuple[int, int], int]:
    """Return how often each ordered pair of conditions follows each other, trial after trial
    within a run (gaps between them don't count), over ``runs``."""
    counts: Counter[tuple[int, int]] = Counter()
    for steps in runs:
        cues = [step.value for step in steps if step.cue]
        counts.update(pairwise(cues))
    return dict(counts)


def required_pairs(design: RunDesign) -> tuple[tuple[int, int], ...]:
    """Return the ordered pairs of conditions a balanced session has: every pair of different
    conditions, and a condition after itself only when the order is ``SHUFFLED`` and allows it
    (``max_in_a_row`` 2 or more). Rounds almost never repeat a condition, so they need 30 pairs
    of six conditions where a shuffle needs 36."""
    repeats = design.order is TrialOrder.SHUFFLED and design.max_in_a_row >= 2
    return tuple((a, b) for a in design.values for b in design.values if a != b or repeats)


def balanced(design: RunDesign, runs: Sequence[Sequence[Step]]) -> bool:
    """Return whether every pair of ``required_pairs(design)`` occurs in ``runs``."""
    counts = pair_counts(runs)
    return all(counts.get(pair, 0) > 0 for pair in required_pairs(design))


def balanced_seed(
    design: RunDesign, n_runs: int, first_seed: int, *, tries: int = 10_000
) -> int | None:
    """Return the first seed from ``first_seed`` on whose runs 1 to ``n_runs`` have every pair
    of ``required_pairs``; None when none of ``tries`` seeds has. A listed order is the same for
    every seed, so only ``first_seed`` is tried."""
    if n_runs < 1:
        raise ValueError(f"A session has 1 or more runs; got {n_runs}")
    listed = design.order is TrialOrder.LISTED
    for seed in range(first_seed, first_seed + (1 if listed else tries)):
        if balanced(design, [draw_run(design, seed, run) for run in range(1, n_runs + 1)]):
            return seed
    return None


def _rounds(design: RunDesign) -> list[list[int]]:
    count = math.gcd(*(repetitions for _, repetitions in design.conditions))
    share = [value for value, repetitions in design.conditions for _ in range(repetitions // count)]
    return [list(share) for _ in range(count)]


def _cycled(design: RunDesign) -> list[int]:
    return [value for values in _rounds(design) for value in values]


def _draw_order(design: RunDesign, rng: np.random.Generator) -> list[int]:
    if design.order is TrialOrder.ROUNDS:
        return [value for values in _rounds(design) for value in rng.permutation(values).tolist()]
    trials = np.array([value for value, count in design.conditions for _ in range(count)])
    return rng.permutation(trials).tolist()


def _random(design: RunDesign, rng: np.random.Generator) -> list[int]:
    for _ in range(SHUFFLE_TRIES):
        order = _draw_order(design, rng)
        if _longest_streak(order) <= design.max_in_a_row:
            return order
    raise ValueError(
        f"Design {design.name}: no order with at most {design.max_in_a_row} of a condition in a "
        f"row turned up in {SHUFFLE_TRIES} draws; allow more in a row or balance the "
        "repetitions"
    )


def _longest_streak(order: Sequence[int]) -> int:
    longest = streak = 0
    for index, value in enumerate(order):
        streak = streak + 1 if index > 0 and value == order[index - 1] else 1
        longest = max(longest, streak)
    return longest


def _gap_lengths(design: RunDesign, n_trials: int, rng: np.random.Generator) -> list[float]:
    gap = design.gap
    if gap is None or n_trials == 0:
        return []
    before = 1 if design.gap_around else 0
    after = 1 if design.gap_around or design.gap_after_last else 0
    count = n_trials - 1 + before + after
    steps = rng.integers(0, gap.lengths, size=count)
    return [float(gap.min_seconds + gap.step_seconds * step) for step in steps]


def _check_value(value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_VALUE:
        raise ValueError(f"{what}'s marker value must be a whole number 1–{MAX_VALUE}; got {value}")


def _check_seconds(seconds: float, what: str) -> None:
    if not (math.isfinite(seconds) and seconds > 0):
        raise ValueError(f"{what} must last more than 0 s; got {seconds}")


def _number(value: object, what: str) -> float:
    return require_number(value, what)


def _integer(value: object, what: str) -> int:
    number = require_number(value, what)
    if not number.is_integer():
        raise ValueError(f"{what} must be a whole number; got {value!r}")
    return int(number)


def _flag(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be true or false; got {value!r}")
    return value


def _trial_order(value: object, what: str) -> TrialOrder:
    try:
        return TrialOrder(value)
    except ValueError:
        orders = ", ".join(f'"{order}"' for order in TrialOrder)
        raise ValueError(f"{what}: order must be one of {orders}; got {value!r}") from None


def _optional_phase(value: object, what: str) -> Phase | None:
    return None if value is None else Phase.from_dict(require_object(value, what), what)
