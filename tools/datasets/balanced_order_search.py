"""The search for sub-02's balanced trial order once the late rest joins the rest class.

The rest class is the cued rest (``still``, marker 9) and the late rest: the last
``LATE_REST_SECONDS`` of each rest between trials that directly follows a still, as
``with_late_rests`` in ``tools/training/train_eps_finger_tapping_2026.py`` adds it (at the rest's
start when the rest is shorter). A trial's last seconds before onset lie in the rest after its
preceding cued trial, and after a still that rest ends in a late rest. So the balance that
matters is the share of scored rest-class events whose preceding event is a still against the
share of scored taps whose previous cued trial is a still. A still or a tap counts as preceded by
a still when its previous cued trial is a still; a late rest always does.

``candidate(base, n_stills)`` is the dataset's ``balanced`` design with ``n_stills`` still
repetitions and everything else unchanged. ``draw_runs`` draws runs 1–5 with the app's own
``draw_run``; ``scored_events`` turns each run's steps into the events the analysis scores (a
scored event starts at least ``FIRST_GRADABLE_SECONDS`` after the baseline ends, as ``gradable``
in ``tools/experiments/own_recording_schemes.py``, so each run's first cued trial is left out
while the late rest of a first-trial still counts); ``metrics`` pools them over the runs.

``search`` tries seeds from 0 for each number of stills and keeps the seed with the smallest
absolute Δ_rest among those the app calls balanced, with an absolute Δ_thumb of at most
``MAX_THUMB_DELTA`` and both classes' (rest, tap) mean position in the run within
``POSITION_RANGE``. It also keeps the best seed with only the app's balance asked, to show what
the other filters cost.

Run with ``uv run python -m tools.datasets.balanced_order_search``:

- ``--stills N --seed S`` prints the design's JSON, the run table and the summary tables;
- ``--search`` runs the search (``--from``/``--to`` for the stills, ``--seeds`` per number,
  ``--jobs`` processes);
- ``--recorded`` prints the same summary for sub-01's recorded orders from its ``events.tsv``.

It reads ``stimulus.json`` and ``events.tsv`` and writes nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from fnirs_analyses.core.stimulus import RunDesign, Step, balanced, draw_run, onsets, run_seconds
from fnirs_analyses.session.stimulus import load_designs

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "eps-finger-tapping-2026"
DESIGN = "balanced"
RECORDED_DESIGN = "random"
RECORDED_SUBJECT = "01"
RUNS = (1, 2, 3, 4, 5)
STILLS = range(10, 19)
SEEDS = 200_000
JOBS = 16
CHUNK = 5_000

LATE_REST_SECONDS = 10.0
FIRST_GRADABLE_SECONDS = 9.5
MAX_THUMB_DELTA = 0.03
POSITION_RANGE = (0.45, 0.55)

BASELINE, REST, THUMB, END, STILL = 1, 2, 3, 8, 9
CUE_NAMES = {3: "THUMB", 4: "INDEX", 5: "MIDDLE", 6: "RING", 7: "LITTLE", 9: "STILL"}
GROUPS = {3: "thumb", 4: "index–middle", 5: "index–middle", 6: "ring–little", 7: "ring–little"}
_TOLERANCE = 1e-12


@dataclass(frozen=True, slots=True)
class Event:
    """One scored event: a cued trial (``value`` its marker) or a late rest (``value`` None),
    its ``onset`` in s, its ``previous`` cued trial's marker (for a late rest, the still it
    follows) and its ``position`` in the run (0 the end of the baseline, 1 the final rest)."""

    value: int | None
    onset: float
    previous: int
    position: float

    @property
    def rest(self) -> bool:
        """Return whether the event is in the rest class (a still or a late rest)."""
        return self.value is None or self.value == STILL

    @property
    def after_still(self) -> bool:
        """Return whether the event is preceded by a still: always for a late rest."""
        return self.value is None or self.previous == STILL

    @property
    def after_thumb(self) -> bool:
        """Return whether a cued trial's previous cued trial is a thumb (never for a late
        rest)."""
        return self.value is not None and self.previous == THUMB


@dataclass(frozen=True, slots=True)
class Metrics:
    """The pooled balance of a session: shares as fractions, positions 0–1, lengths in min."""

    rest_after_still: float
    taps_after_still: float
    thumb_after_thumb: float
    other_after_thumb: float
    rest_position: float
    tap_position: float
    stills: int
    late_rests: int
    taps: dict[str, int]
    minutes: tuple[float, ...]

    @property
    def delta_rest(self) -> float:
        """Return the rest-class share preceded by a still minus the taps' share."""
        return self.rest_after_still - self.taps_after_still

    @property
    def delta_thumb(self) -> float:
        """Return the thumbs' share preceded by a thumb minus the other taps' share."""
        return self.thumb_after_thumb - self.other_after_thumb

    def acceptable(self) -> bool:
        """Return whether the absolute Δ_thumb and both mean positions are within the search's
        bounds (the app's balance is checked apart)."""
        low, high = POSITION_RANGE
        return abs(self.delta_thumb) <= MAX_THUMB_DELTA + _TOLERANCE and all(
            low <= position <= high for position in (self.rest_position, self.tap_position)
        )


@dataclass(frozen=True, slots=True)
class Best:
    """A search's outcome for one number of stills: the best seed passing every filter (None if
    none did), how many seeds passed, and the best seed with only the app's balance asked."""

    seed: int | None
    passed: int
    unfiltered_seed: int | None


def candidate(base: RunDesign, n_stills: int) -> RunDesign:
    """Return ``base`` with ``n_stills`` still repetitions, everything else unchanged."""
    conditions = tuple(
        (value, n_stills if value == STILL else count) for value, count in base.conditions
    )
    return replace(base, conditions=conditions)


def draw_runs(design: RunDesign, seed: int, runs: Iterable[int] = RUNS) -> list[tuple[Step, ...]]:
    """Return the steps of each run in ``runs`` drawn with the app's ``draw_run``."""
    return [draw_run(design, seed, run) for run in runs]


def scored_events(
    values: Sequence[int],
    starts: Sequence[float],
    cues: Sequence[bool],
    baseline_end: float,
    end: float,
) -> list[Event]:
    """Return the scored events of one run from each step's marker, onset and whether it is a
    cue: the cued trials and a late rest in each rest that directly follows a still and has a
    step after it, at max(rest onset, next onset − ``LATE_REST_SECONDS``). Events before
    ``baseline_end + FIRST_GRADABLE_SECONDS`` are left out, as are cued trials with no cued
    trial before them; ``end`` (the final rest's onset) sets the position's scale."""
    first = baseline_end + FIRST_GRADABLE_SECONDS
    span = end - baseline_end
    events: list[Event] = []
    previous: int | None = None
    for i, (value, onset, cue) in enumerate(zip(values, starts, cues, strict=True)):
        if not cue:
            follows_still = i > 0 and cues[i - 1] and values[i - 1] == STILL
            if value == REST and follows_still and i + 1 < len(values):
                late = max(onset, starts[i + 1] - LATE_REST_SECONDS)
                if late >= first:
                    events.append(Event(None, late, STILL, (late - baseline_end) / span))
            continue
        if previous is not None and onset >= first:
            events.append(Event(value, onset, previous, (onset - baseline_end) / span))
        previous = value
    return events


def run_events(steps: Sequence[Step]) -> list[Event]:
    """Return the scored events of a drawn run: the baseline is its first step (when not a cue),
    and the position's scale ends at the final rest's onset (the run's end when it has none)."""
    starts = onsets(steps)
    baseline_end = 0.0 if steps[0].cue else steps[0].seconds
    end = starts[-1] if steps[-1].value == END and not steps[-1].cue else run_seconds(steps)
    return scored_events(
        [step.value for step in steps], starts, [step.cue for step in steps], baseline_end, end
    )


def metrics(runs: Sequence[Sequence[Event]], minutes: Sequence[float]) -> Metrics:
    """Return the session's metrics pooled over the runs' scored events; ``minutes`` are the
    run lengths."""
    events = [event for run in runs for event in run]
    rest = [event for event in events if event.rest]
    taps = [event for event in events if not event.rest]
    counts = dict.fromkeys(dict.fromkeys(GROUPS.values()), 0)
    for event in taps:
        counts[GROUPS[event.value]] += 1
    return Metrics(
        rest_after_still=_share(rest, lambda e: e.after_still),
        taps_after_still=_share(taps, lambda e: e.after_still),
        thumb_after_thumb=_share([e for e in taps if e.value == THUMB], lambda e: e.after_thumb),
        other_after_thumb=_share([e for e in taps if e.value != THUMB], lambda e: e.after_thumb),
        rest_position=_mean(e.position for e in rest),
        tap_position=_mean(e.position for e in taps),
        stills=sum(event.value == STILL for event in rest),
        late_rests=sum(event.value is None for event in rest),
        taps=counts,
        minutes=tuple(minutes),
    )


def session(design: RunDesign, seed: int) -> tuple[list[tuple[Step, ...]], Metrics, bool]:
    """Return the drawn runs of ``design`` and ``seed``, their metrics and the app's balance."""
    runs = draw_runs(design, seed)
    found = metrics([run_events(steps) for steps in runs], [run_seconds(s) / 60 for s in runs])
    return runs, found, balanced(design, runs)


def recorded_runs(
    folder: Path, subject: str = RECORDED_SUBJECT
) -> list[tuple[list[int], list[float], list[bool], float, float]]:
    """Return, per recorded run in ``folder`` (``sub-<subject>_*_events.tsv``, in name order),
    the markers, onsets and cue flags of its events, its baseline's end and its final rest's
    onset."""
    found = []
    for path in sorted(folder.glob(f"sub-{subject}_*_events.tsv")):
        with path.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file, delimiter="\t"))
        values = [int(row["value"]) for row in rows]
        starts = [float(row["onset"]) for row in rows]
        cues = [value in CUE_NAMES for value in values]
        base = values.index(BASELINE)
        baseline_end = starts[base] + float(rows[base]["duration"])
        end = next((starts[i] for i, value in enumerate(values) if value == END), starts[-1])
        found.append((values, starts, cues, baseline_end, end))
    return found


def recorded_session(dataset: Path = DATASET) -> tuple[list[list[Event]], Metrics, bool]:
    """Return the scored events and metrics of sub-01's recorded orders and the app's balance
    under the design they were drawn from."""
    runs = recorded_runs(dataset / f"sub-{RECORDED_SUBJECT}" / "nirs")
    events = [scored_events(*run) for run in runs]
    minutes = [(starts[-1] - starts[0]) / 60 for _, starts, _, _, _ in runs]
    steps = [
        [Step(value, 0.0, cue) for value, cue in zip(values, cues, strict=True)]
        for values, _, cues, _, _ in runs
    ]
    return events, metrics(events, minutes), balanced(_design(dataset, RECORDED_DESIGN), steps)


def _better(found: tuple[float, int] | None, size: float, seed: int) -> bool:
    return found is None or (size, seed) < found


def _chunk_best(
    args: tuple[RunDesign, int, int],
) -> tuple[tuple[float, int] | None, int, tuple[float, int] | None]:
    """Return the best (absolute Δ_rest, seed) in ``[first, last)`` passing every filter, how
    many seeds passed, and the best with only the app's balance asked."""
    design, first, last = args
    best: tuple[float, int] | None = None
    free: tuple[float, int] | None = None
    passed = 0
    for seed in range(first, last):
        runs = draw_runs(design, seed)
        found = metrics([run_events(steps) for steps in runs], [0.0])
        size = round(abs(found.delta_rest), 12)
        ok = found.acceptable()
        if not (ok or _better(free, size, seed)) or not balanced(design, runs):
            continue
        if _better(free, size, seed):
            free = (size, seed)
        if ok:
            passed += 1
            if _better(best, size, seed):
                best = (size, seed)
    return best, passed, free


def search(
    base: RunDesign, stills: Iterable[int] = STILLS, seeds: int = SEEDS, jobs: int = JOBS
) -> dict[int, Best]:
    """Return, per number of stills, the outcome over ``seeds`` seeds from 0."""
    results = {}
    with ProcessPoolExecutor(jobs) as pool:
        for n in stills:
            design = candidate(base, n)
            parts = [(design, a, min(a + CHUNK, seeds)) for a in range(0, seeds, CHUNK)]
            best: tuple[float, int] | None = None
            free: tuple[float, int] | None = None
            passed = 0
            for part_best, count, part_free in pool.map(_chunk_best, parts):
                passed += count
                if part_best is not None and _better(best, *part_best):
                    best = part_best
                if part_free is not None and _better(free, *part_free):
                    free = part_free
            results[n] = Best(
                None if best is None else best[1], passed, None if free is None else free[1]
            )
    return results


def run_table(runs: Sequence[Sequence[Step]]) -> str:
    """Return the Markdown table of each run's cues with the rest after each in s, and the run
    lengths."""
    columns = []
    for steps in runs:
        cells = []
        for i, step in enumerate(steps):
            if step.cue:
                after = steps[i + 1] if i + 1 < len(steps) else None
                rest = f" {after.seconds:g}" if after is not None and after.value == REST else ""
                cells.append(f"{CUE_NAMES[step.value]}{rest}")
        columns.append(cells)
    lines = [
        "| Trial | " + " | ".join(f"Run {i}" for i in range(1, len(runs) + 1)) + " |",
        "|---" * (len(runs) + 1) + "|",
    ]
    for row in range(max(len(cells) for cells in columns)):
        cells = [column[row] if row < len(column) else "" for column in columns]
        lines.append(f"| {row + 1} | " + " | ".join(cells) + " |")
    lengths = " | ".join(f"{run_seconds(steps) / 60:.1f} min" for steps in runs)
    lines.append(f"| Length | {lengths} |")
    return "\n".join(lines)


def summary(runs: Sequence[Sequence[Event]], found: Metrics, is_balanced: bool) -> str:
    """Return the summary tables: per class its count, the shares preceded by a still and by a
    thumb and its mean position; then the deltas, the counts and the app's balance."""
    events = [event for run in runs for event in run]
    rows = (
        ("Rest class", [e for e in events if e.rest]),
        ("– still", [e for e in events if e.value == STILL]),
        ("– late rest", [e for e in events if e.value is None]),
        ("Thumb", [e for e in events if e.value == THUMB]),
        ("Index–middle", [e for e in events if e.value in (4, 5)]),
        ("Ring–little", [e for e in events if e.value in (6, 7)]),
        ("All taps", [e for e in events if not e.rest]),
    )
    lines = [
        "| Scored events | n | Preceded by a still | Preceded by a thumb | Mean position |",
        "|---|---|---|---|---|",
    ]
    for name, group in rows:
        lines.append(
            f"| {name} | {len(group)} | {_share(group, lambda e: e.after_still):.1%} | "
            f"{_share(group, lambda e: e.after_thumb):.1%} | "
            f"{_mean(e.position for e in group):.3f} |"
        )
    taps = ", ".join(f"{count} {group}" for group, count in found.taps.items())
    minutes = ", ".join(f"{m:.1f}" for m in found.minutes)
    lines += [
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Δ_rest (rest class − taps, preceded by a still) | {_pp(found.delta_rest)} |",
        f"| Δ_thumb (thumbs − other taps, preceded by a thumb) | {_pp(found.delta_thumb)} |",
        f"| Mean position, rest class / taps | {found.rest_position:.3f} / "
        f"{found.tap_position:.3f} |",
        f"| Scored | {found.stills} stills, {found.late_rests} late rests, "
        f"{sum(found.taps.values())} taps ({taps}) |",
        f"| Run lengths | {minutes} min (mean {_mean(found.minutes):.1f}) |",
        f"| App's balance (every ordered pair occurs) | {'yes' if is_balanced else 'no'} |",
    ]
    return "\n".join(lines)


def _design(dataset: Path, name: str) -> RunDesign:
    design = load_designs(dataset).design(name)
    if design is None:
        raise SystemExit(f"error: {dataset} has no design {name!r}")
    return design


def _share(events: Sequence[Event], test: Callable[[Event], bool]) -> float:
    return sum(1 for event in events if test(event)) / len(events) if events else float("nan")


def _pp(share: float) -> str:
    return f"{share * 100:+.2f} pp"


def _mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def _print_search(base: RunDesign, results: dict[int, Best]) -> None:
    print(
        "| Stills | Seed | Δ_rest | Δ_thumb | Mean run | Seeds passing "
        "| Balance only: seed, Δ_rest, Δ_thumb |"
    )
    print("|---|---|---|---|---|---|---|")
    for n, best in results.items():
        design = candidate(base, n)
        free = ""
        if best.unfiltered_seed is not None:
            _, other, _ = session(design, best.unfiltered_seed)
            free = f"{best.unfiltered_seed}, {_pp(other.delta_rest)}, {_pp(other.delta_thumb)}"
        if best.seed is None:
            print(f"| {n} | none | | | | 0 | {free} |")
            continue
        _, found, _ = session(design, best.seed)
        print(
            f"| {n} | {best.seed} | {_pp(found.delta_rest)} | {_pp(found.delta_thumb)} | "
            f"{_mean(found.minutes):.1f} min | {best.passed} | {free} |"
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Print one design's tables, run the search, or print sub-01's recorded metrics."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stills", type=int, help="still repetitions (default: the design's)")
    parser.add_argument("--seed", type=int, help="the seed to print")
    parser.add_argument("--search", action="store_true", help="search the seeds")
    parser.add_argument("--from", dest="first", type=int, default=STILLS.start)
    parser.add_argument("--to", dest="last", type=int, default=STILLS.stop - 1)
    parser.add_argument("--seeds", type=int, default=SEEDS, help="seeds per number of stills")
    parser.add_argument("--jobs", type=int, default=JOBS)
    parser.add_argument("--recorded", action="store_true", help="sub-01's recorded orders")
    args = parser.parse_args(argv)
    base = _design(DATASET, DESIGN)
    if args.recorded:
        events, found, is_balanced = recorded_session()
        print(f"sub-{RECORDED_SUBJECT}'s recorded orders (design {RECORDED_DESIGN!r})\n")
        print(summary(events, found, is_balanced))
        return 0
    if args.search:
        started = time.perf_counter()
        results = search(base, range(args.first, args.last + 1), args.seeds, args.jobs)
        _print_search(base, results)
        print(f"\n{args.seeds} seeds per number, {time.perf_counter() - started:.0f} s")
        return 0
    if args.seed is None:
        parser.error("give --stills and --seed, --search or --recorded")
    stills = dict(base.conditions)[STILL] if args.stills is None else args.stills
    design = candidate(base, stills)
    runs, found, is_balanced = session(design, args.seed)
    print(f"Design {design.name!r}, {stills} stills, seed {args.seed}\n")
    print(json.dumps(design.to_dict(), indent=2, ensure_ascii=False))
    print()
    print(run_table(runs))
    print()
    print(summary([run_events(steps) for steps in runs], found, is_balanced))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
