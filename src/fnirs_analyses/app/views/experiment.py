"""The Experiment tab's views: the setup screen from what the user chose and what the session
and the outlet report, the cue text of a step, and the operator's progress line.

Pure: the tab gathers ``SetupInputs`` (the dataset's designs, the draw, the outlet's state and
the snapshot's capture and marker stream) and renders ``SetupView``. Words on the cue screen are
marker names from the marker map, so the program names no condition itself.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import (
    Align,
    Status,
    StatusLineView,
    TableCell,
    TableRow,
    TableView,
)
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.stimulus import (
    RunDesign,
    Step,
    StimulusConfig,
    TrialOrder,
    draw_run,
    onsets,
    pair_counts,
    required_pairs,
    run_seconds,
)
from fnirs_analyses.session.stimulus import RunLog

FIXATION = "+"
ORDER_TEXT = {
    TrialOrder.LISTED: "listed order",
    TrialOrder.ROUNDS: "shuffled rounds",
    TrialOrder.SHUFFLED: "all trials shuffled",
}


@dataclass(frozen=True, slots=True)
class OutletState:
    """The trigger outlet: its name (the open one's, else the dataset's), whether it is open,
    whether a reader is connected and why it couldn't be opened (``""``: it could, or wasn't
    tried)."""

    name: str
    open: bool = False
    readers: bool = False
    error: str = ""


@dataclass(frozen=True, slots=True)
class SetupInputs:
    """What the setup screen shows.

    - ``dataset``: the chosen dataset's name, None for none; ``config`` its designs and
      ``config_error`` why they couldn't be read (``""`` when they could).
    - ``design``: the chosen design's name (None or a missing one: the first).
    - ``seed``, ``run``, ``runs_in_session``: the draw.
    - ``markers``: the marker map that names the cues.
    - ``capture``: the running capture's file name, None when none runs.
    - ``session_markers``: the marker stream the session reads, None for none or no session.
    """

    dataset: str | None
    config: StimulusConfig
    design: str | None
    seed: int
    run: int
    runs_in_session: int
    markers: MarkerMap
    outlet: OutletState
    capture: str | None = None
    session_markers: str | None = None
    config_error: str = ""


@dataclass(frozen=True, slots=True)
class SetupView:
    """The setup screen.

    - ``designs`` for the combo and ``design``, the one used (None without designs); its
      ``summary`` ("49 steps · 11:08") and drawn ``steps``.
    - ``order``: the steps as a table; ``balance``: whether the session's runs have every pair.
    - ``stream_name``, the trigger stream's name; ``stream`` and ``recording``: status lines;
      ``test_enabled``/``test_note`` for the test
      trigger, ``start_enabled``/``start_note`` for Start (each note says why it is off).
    - ``error``: why the designs or the draw failed, ``""`` when they didn't.
    """

    designs: tuple[str, ...]
    design: str | None
    summary: str
    steps: tuple[Step, ...]
    order: TableView
    balance: str
    balance_enabled: bool
    stream_name: str
    stream: StatusLineView
    recording: tuple[StatusLineView, ...]
    test_enabled: bool
    test_note: str
    start_enabled: bool
    start_note: str
    error: str


def cue_text(step: Step, markers: MarkerMap) -> str:
    """Return what the screen shows for ``step``: a cue's text from its design, else its marker
    name in capitals (its value when unmapped); a phase's own text, else the fixation cross."""
    if step.cue:
        return markers.name(str(step.value)).upper() if step.text is None else step.text
    return FIXATION if step.text is None else step.text


def countdown_text(seconds_left: int) -> str:
    """Return the cue screen's text before a run starts: the whole seconds left, ``"5"``."""
    return str(seconds_left)


def countdown_progress_text(seconds_left: int) -> str:
    """Return the operator's line before a run starts: ``"Starts in 5 s · no trigger sent
    yet"``."""
    return f"Starts in {seconds_left} s · no trigger sent yet"


def clock_text(seconds: float) -> str:
    """Return a duration as minutes and seconds: ``"11:08"``."""
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes}:{rest:02d}"


def last_run_text(log: RunLog, log_name: str, received: int | None) -> str:
    """Return the line about the last run: ``"Last run completed: 49 of 49 triggers sent · log
    x.json · the session received 49 of 49"``. ``received`` counts the markers the session got
    since the run's Start (None: no capture, or another one now)."""
    sent = len(log.sent)
    text = f"Last run {log.state}: {sent} of {len(log.steps)} triggers sent · log {log_name}"
    if received is None:
        return text
    return f"{text} · the session received {min(received, sent)} of {sent}"


def progress_text(
    index: int, steps: tuple[Step, ...], elapsed: float, last: int | None, markers: MarkerMap
) -> str:
    """Return the operator's line during a run: ``"Step 12 of 49 · 2:31 of 11:08 · last trigger
    3 · task A"``; ``index`` is the step shown (0-based), ``last`` the last value sent."""
    sent = "none yet" if last is None else markers.display(str(last))
    return (
        f"Step {index + 1} of {len(steps)} · {clock_text(elapsed)} of "
        f"{clock_text(run_seconds(steps))} · last trigger {sent}"
    )


def setup_view(inputs: SetupInputs) -> SetupView:
    """Return the setup screen for ``inputs``."""
    names = tuple(design.name for design in inputs.config.designs)
    design = inputs.config.design(inputs.design or "") or next(iter(inputs.config.designs), None)
    steps: tuple[Step, ...] = ()
    error = inputs.config_error
    if design is not None and not error:
        try:
            steps = draw_run(design, inputs.seed, inputs.run)
        except ValueError as problem:
            error = str(problem)
    unnamed = _unnamed(design, inputs.markers)
    return SetupView(
        designs=names,
        design=None if design is None else design.name,
        summary=_summary(design, steps),
        steps=steps,
        order=_order(steps, inputs.markers),
        balance=_balance(design, inputs) if steps else "",
        balance_enabled=(
            design is not None and design.order is not TrialOrder.LISTED and not error
        ),
        stream_name=inputs.outlet.name,
        stream=_stream(inputs.outlet),
        recording=_recording(inputs),
        test_enabled=inputs.outlet.open and inputs.capture is None,
        test_note=_test_note(inputs),
        start_enabled=(
            inputs.dataset is not None
            and bool(steps)
            and not unnamed
            and inputs.outlet.open
            and not _unread(inputs)
        ),
        start_note=_start_note(inputs, design, error, unnamed),
        error=error,
    )


def _summary(design: RunDesign | None, steps: tuple[Step, ...]) -> str:
    if design is None or not steps:
        return ""
    text = f"{len(steps)} steps · {clock_text(run_seconds(steps))}"
    return f"{text} · {ORDER_TEXT[design.order]}" if design.conditions else text


def _order(steps: tuple[Step, ...], markers: MarkerMap) -> TableView:
    columns = (
        TableCell("Onset (s)", Align.RIGHT),
        TableCell("Marker"),
        TableCell("Screen"),
        TableCell("Seconds", Align.RIGHT),
    )
    rows = tuple(
        TableRow(
            (
                TableCell(f"{onset:.0f}", Align.RIGHT, mono=True),
                TableCell(markers.display(str(step.value))),
                TableCell(cue_text(step, markers), bold=step.cue),
                TableCell(f"{step.seconds:g}", Align.RIGHT, mono=True),
            )
        )
        for step, onset in zip(steps, onsets(steps), strict=True)
    )
    return TableView(columns, rows)


def _balance(design: RunDesign | None, inputs: SetupInputs) -> str:
    if design is None or len(design.values) < 2:
        return ""
    runs = range(1, inputs.runs_in_session + 1)
    counts = pair_counts([draw_run(design, inputs.seed, run) for run in runs])
    required = required_pairs(design)
    pairs = len(required)
    missing = sum(counts.get(pair, 0) == 0 for pair in required)
    span = f"runs 1–{inputs.runs_in_session}" if inputs.runs_in_session > 1 else "run 1"
    if missing == 0:
        return f"Balanced: all {pairs} pairs of conditions occur in {span} of seed {inputs.seed}"
    return f"Not balanced: {missing} of {pairs} pairs never occur in {span} of seed {inputs.seed}"


def _stream(outlet: OutletState) -> StatusLineView:
    if not outlet.open:
        if outlet.error:
            return StatusLineView(Status.BAD, "State", f"closed: {outlet.error}")
        return StatusLineView(None, "State", "closed")
    if outlet.readers:
        return StatusLineView(Status.GOOD, "State", "open · a reader is connected")
    return StatusLineView(Status.WARNING, "State", "open · no reader yet")


def _unread(inputs: SetupInputs) -> bool:
    """Return whether a capture runs that doesn't read the trigger stream."""
    return inputs.capture is not None and inputs.session_markers != inputs.outlet.name


def _recording(inputs: SetupInputs) -> tuple[StatusLineView, ...]:
    if inputs.capture is None:
        return (
            StatusLineView(
                Status.WARNING,
                "Capture",
                "No capture is running: the triggers go out but are not recorded here",
            ),
        )
    capture = StatusLineView(Status.GOOD, "Capture", inputs.capture.removesuffix("_nirs.snirf"))
    markers = (
        StatusLineView(Status.BAD, "Markers", "The session is not reading the trigger stream")
        if _unread(inputs)
        else StatusLineView(Status.GOOD, "Markers", f"the session reads {inputs.outlet.name}")
    )
    return capture, markers


def _test_note(inputs: SetupInputs) -> str:
    if not inputs.outlet.open:
        return "The trigger stream is closed: choose a dataset with run designs."
    if inputs.capture is not None:
        return "No test while a capture runs: an unmapped marker would end the baseline."
    return "Sends the value once, e.g. for the recorder's trigger test."


def _start_note(
    inputs: SetupInputs,
    design: RunDesign | None,
    error: str,
    unnamed: tuple[int, ...],
) -> str:
    if inputs.dataset is None:
        return "Choose a dataset."
    if error:
        return f"Start is off: {error}"
    if design is None:
        return "The dataset has no run designs: add them to its stimulus.json, then Reload."
    if unnamed:
        values = ", ".join(str(value) for value in unnamed)
        return f"Start is off: name condition {values} in the marker map (Session)."
    if not inputs.outlet.open:
        return "Start is off: the trigger stream is closed."
    if _unread(inputs):
        return (
            f"Start is off: the capture is not reading the trigger stream {inputs.outlet.name}. "
            "Discard it on the Session tab, then Connect again with markers set to the "
            "Experiment tab's triggers."
        )
    return "Esc on the cue screen stops the run, or cancels its countdown."


def _unnamed(design: RunDesign | None, markers: MarkerMap) -> tuple[int, ...]:
    if design is None:
        return ()
    return tuple(value for value in design.values if markers.entry(str(value)) is None)
