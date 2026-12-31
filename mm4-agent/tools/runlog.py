"""Read MM4's run log, so a check never depends on anyone's eyes.

MM4 appends every run to ``<workspace>\\Output\\<workspace>_<date>_<time>.log``,
one file per MM4 session.  A run looks like this::

    12/29/2026 12:35:54.3 Process 'X.met' MethodStarted
    12/29/2026 12:35:54.3 Process 'X.met'[0] 'Comment' CommandStarted
    12/29/2026 12:35:54.3 [Comment] AGENT TASK2 MARKER 7f3c91
    12/29/2026 12:35:54.3 Process 'X.met'[0] 'Comment' CommandCompleted
    12/29/2026 12:35:54.3 Process 'X.met' MethodCompleted
    1 of 1 method(s) completed successfully.

Three traps this module exists to avoid, all found on 2026-12-29:

* ``CommandCompleted`` is logged for a step that then fails, so it does not
  mean the step worked.
* ``MethodCompleted`` carries the failure text when a method fails, so it does
  not mean the method worked.  Only ``N of M method(s) completed successfully``
  does.
* A loop logs the same step index again on each pass, so counting lines is not
  counting steps.

Usage::

    python tools/runlog.py --expect-success --contains "MARKER 7f3c91"
    python tools/runlog.py --method "AGENT Task2 One Comment.met" --steps 1

Exits 0 if every assertion holds, 1 if any fails, and says which.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
from dataclasses import dataclass, field

DEFAULT_OUTPUT = r"C:\MethodManager4\Workspaces\LO5042\Output"

# A submethod's lines say "SubProcess", which contains "Process", so the
# top-level pattern has to exclude it. Before task 7 it did not, and a child's
# MethodStarted silently began a new run, cutting the parent's off after three
# steps -- a checker that reported far too little rather than failing.
_STARTED = re.compile(r"(?<!Sub)Process '(?P<method>[^']+)' MethodStarted")
_COMPLETED = re.compile(r"(?<!Sub)Process '(?P<method>[^']+)' MethodCompleted(?P<tail>.*)")
_SUB_STARTED = re.compile(r"SubProcess '(?P<method>[^']+)' MethodStarted")
_SUB_COMPLETED = re.compile(r"SubProcess '(?P<method>[^']+)' MethodCompleted(?P<tail>.*)")
_STEP = re.compile(
    r"Process '(?P<method>[^']+)'\[(?P<index>\d+)\] '(?P<command>[^']+)' "
    r"(?P<event>CommandStarted|CommandCompleted|CommandFailed)(?P<tail>.*)"
)
_SUMMARY = re.compile(r"(?P<done>\d+) of (?P<total>\d+) method\(s\) completed successfully")
# [Lynx.Aspirate(VVP96).VVP96] Aspirate parameters (8): Ch:A01 100.0uL/1.2uL; Ch:B01 ...
_PIPETTE = re.compile(r"(?P<action>Aspirate|Dispense) parameters \((?P<count>\d+)\):(?P<rest>.*)")
_CHANNEL = re.compile(r"Ch:(?P<well>[A-H]\d{2}) (?P<volume>[\d.]+)uL")
# [Lynx.Dispense(VVP96).VVP96] Plate 'Dest_Plate', column/row offset (3, 0), ...
_VISIT = re.compile(
    r"\.(?P<action>Aspirate|Dispense)\(.*?Plate '(?P<plate>[^']*)', "
    r"column/row offset \((?P<column>-?\d+), (?P<row>-?\d+)\)"
)


@dataclass
class StepEvent:
    index: int
    command: str
    event: str
    tail: str = ""


@dataclass
class Run:
    """One method run, from MethodStarted to the summary line."""

    method: str
    lines: list[str] = field(default_factory=list)
    events: list[StepEvent] = field(default_factory=list)
    completed_methods: int | None = None
    total_methods: int | None = None
    failure: str = ""
    submethods: list[str] = field(default_factory=list)
    """Every Run Sub child this run started, in the order they started."""

    @property
    def succeeded(self) -> bool:
        """The only trustworthy verdict: the summary line, and no failed step."""
        return (
            self.completed_methods is not None
            and self.completed_methods == self.total_methods
            and self.total_methods > 0
            and not self.failed_steps
        )

    @property
    def failed_steps(self) -> list[StepEvent]:
        return [e for e in self.events if e.event == "CommandFailed"]

    @property
    def started_steps(self) -> list[StepEvent]:
        """Every start, loops included -- so this counts passes, not steps."""
        return [e for e in self.events if e.event == "CommandStarted"]

    def passes_of(self, index: int) -> int:
        """How many times the step at this index began.  A loop body > 1."""
        return sum(1 for e in self.started_steps if e.index == index)

    def contains(self, text: str) -> bool:
        return any(text in line for line in self.lines)

    def pipetting(self) -> list[tuple[str, dict[str, float]]]:
        """Every aspirate and dispense, as ``(action, {well: microlitres})``.

        MM4 logs only the channels that were on, with the count in
        brackets, so an empty dict means nothing moved and a well that is
        absent did not pipette.  The ``/1.2uL`` after each volume is the
        residual MM4 worked out, not part of what was asked for.
        """
        out: list[tuple[str, dict[str, float]]] = []
        for line in self.lines:
            hit = _PIPETTE.search(line)
            if not hit:
                continue
            channels = {
                m.group("well"): float(m.group("volume"))
                for m in _CHANNEL.finditer(hit.group("rest"))
            }
            if len(channels) != int(hit.group("count")):
                raise ValueError(
                    f"MM4 said {hit.group('count')} channels but named "
                    f"{len(channels)}: {line}"
                )
            out.append((hit.group("action"), channels))
        return out

    def visits(self) -> list[tuple[str, str, int, int]]:
        """Every plate a pipetting step went to: ``(action, plate, column, row)``.

        One entry per pass, in order, so a loop over columns shows up as a
        run of entries whose column changes.  The offsets are zero-based:
        column 0 is the plate's column 1.
        """
        return [
            (m.group("action"), m.group("plate"),
             int(m.group("column")), int(m.group("row")))
            for line in self.lines
            for m in [_VISIT.search(line)] if m
        ]

    def comments(self) -> list[str]:
        """What ``Comment`` steps with OutputLog wrote, in order."""
        out = []
        for line in self.lines:
            hit = re.search(r"\[Comment\] (.*)$", line)
            if hit:
                out.append(hit.group(1).strip())
        return out


def newest_log(output_dir: str = DEFAULT_OUTPUT) -> str:
    found = glob.glob(os.path.join(output_dir, "*.log"))
    if not found:
        raise FileNotFoundError(f"no .log in {output_dir}")
    return max(found, key=os.path.getmtime)


def parse(text: str) -> list[Run]:
    """Every run in one log file, oldest first."""
    runs: list[Run] = []
    current: Run | None = None

    for line in text.splitlines():
        start = _STARTED.search(line)
        if start:
            current = Run(method=start.group("method"), lines=[line])
            runs.append(current)
            continue
        if current is None:
            continue

        current.lines.append(line)

        sub = _SUB_STARTED.search(line)
        if sub:
            # A child's steps are part of the parent's run: with
            # InheritWorktable they even share its deck. Keeping them in one
            # Run is what lets --steps and --dispense-columns cover the tree.
            current.submethods.append(sub.group("method"))
            continue

        sub_done = _SUB_COMPLETED.search(line)
        if sub_done:
            tail = sub_done.group("tail").strip(" ,")
            if tail:
                current.failure = tail
            continue

        step = _STEP.search(line)
        if step:
            current.events.append(
                StepEvent(
                    index=int(step.group("index")),
                    command=step.group("command"),
                    event=step.group("event"),
                    tail=step.group("tail").strip(" ,"),
                )
            )
            continue

        done = _COMPLETED.search(line)
        if done:
            tail = done.group("tail").strip(" ,")
            if tail:
                # Do not let the parent's clean completion erase a child's
                # failure text.
                current.failure = tail
            continue

        summary = _SUMMARY.search(line)
        if summary:
            current.completed_methods = int(summary.group("done"))
            current.total_methods = int(summary.group("total"))
            current = None

    return runs


def whole_run(text: str, method: str) -> Run:
    """One top-level run, with its concurrent submethods folded back in.

    A submethod started **concurrently** is logged as a top-level
    ``Process``, not as a ``SubProcess`` -- the whole 2026-12-30 driver
    log contains no SubProcess line -- and its lines are interleaved
    with the parent's. ``parse`` has no way to tell that from a new
    run, so it starts one, and the parent comes back as dozens of
    fragments of two pipetting lines each. That is how a 48-transfer
    run checked out as a 1-transfer run, with every count wrong and
    nothing saying why.

    So this takes the span instead: from the parent's own
    ``MethodStarted`` to the ``N of M method(s)`` line that ends the
    whole run, and keeps every line in between. The events are filtered
    back to the parent's own steps, and the pipetting is not filtered at
    all -- a vacuum submethod does none, so everything in the span is
    the parent's.
    """
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        hit = _STARTED.search(line)
        if hit and hit.group("method") == method:
            start = i                      # the LAST one, if it ran twice
    if start is None:
        raise LookupError(f"no run of {method!r} in this log")

    span, done, total = [], None, None
    for line in lines[start:]:
        span.append(line)
        summary = _SUMMARY.search(line)
        if summary:
            done = int(summary.group("done"))
            total = int(summary.group("total"))
            break

    events = []
    for line in span:
        hit = _STEP.search(line)
        if hit and hit.group("method") == method and "SubProcess" not in line:
            events.append(StepEvent(int(hit.group("index")),
                                    hit.group("command"), hit.group("event"),
                                    hit.group("tail")))
    return Run(method=method, lines=span, events=events,
               completed_methods=done, total_methods=total,
               submethods=[m.group("method") for line in span
                           for m in [_SUB_STARTED.search(line)] if m])


def last_run(output_dir: str = DEFAULT_OUTPUT, method: str | None = None) -> Run:
    """The most recent run, optionally of one named method."""
    runs = parse(open(newest_log(output_dir), encoding="utf-8", errors="replace").read())
    if method:
        runs = [r for r in runs if r.method == method]
    if not runs:
        raise LookupError(f"no run of {method!r} in the newest log" if method else "no runs")
    return runs[-1]


def _columns(text: str) -> list[int]:
    """``"0-11"``, ``"0*12"`` or ``"0,1,2"`` as a list of column offsets."""
    out: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            lo, _, hi = part.partition("-")
            out.extend(range(int(lo), int(hi) + 1))
        elif "*" in part:
            value, _, times = part.partition("*")
            out.extend([int(value)] * int(times))
        else:
            out.append(int(part))
    return out


def _spec(text: str) -> dict[str, float]:
    """``"A01:100,B01:50"`` as a dict.  Empty text means no channel at all."""
    out: dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        well, _, volume = part.partition(":")
        out[well.strip()] = float(volume)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--output-dir", default=DEFAULT_OUTPUT)
    p.add_argument("--method", help="only look at runs of this method")
    p.add_argument("--expect-success", action="store_true")
    p.add_argument("--expect-failure", action="store_true")
    p.add_argument("--contains", action="append", default=[], metavar="TEXT")
    p.add_argument("--comment", action="append", default=[], metavar="TEXT",
                   help="a Comment step must have written exactly this")
    p.add_argument("--steps", type=int, metavar="N", help="exactly N step starts, loop passes included")
    p.add_argument("--submethod", action="append", default=[], metavar="Submethods\\X.met",
                   help="Run Sub must have started this child, in this order")
    p.add_argument("--aspirate", action="append", default=[], metavar="A01:100,B01:100",
                   help="the nth aspirate moved exactly these volumes and no others")
    p.add_argument("--dispense", action="append", default=[], metavar="A01:100,B01:100")
    p.add_argument("--aspirate-columns", metavar="0-11",
                   help="the columns the aspirates went to, in order; N-M is a range and N*K repeats")
    p.add_argument("--dispense-columns", metavar="0-11")
    args = p.parse_args(argv)

    run = last_run(args.output_dir, args.method)
    problems: list[str] = []

    if args.expect_success and not run.succeeded:
        problems.append(f"expected success; summary {run.completed_methods}/{run.total_methods},"
                        f" failed steps {[e.command for e in run.failed_steps]}, {run.failure}")
    if args.expect_failure and run.succeeded:
        problems.append("expected failure, but the run succeeded")
    for text in args.contains:
        if not run.contains(text):
            problems.append(f"log does not contain {text!r}")
    if args.submethod and run.submethods != args.submethod:
        problems.append(f"expected submethods {args.submethod}, saw {run.submethods}")

    for text in args.comment:
        if text not in run.comments():
            problems.append(f"no Comment step wrote {text!r}; it wrote {run.comments()}")
    if args.steps is not None and len(run.started_steps) != args.steps:
        problems.append(f"expected {args.steps} step starts, saw {len(run.started_steps)}")

    for action, wanted in (("Aspirate", args.aspirate_columns),
                           ("Dispense", args.dispense_columns)):
        if wanted is None:
            continue
        seen = [c for a, _, c, _ in run.visits() if a == action]
        expected = _columns(wanted)
        if seen != expected:
            problems.append(
                f"{action.lower()} columns: expected {expected}, saw {seen}"
            )

    for action, wanted in (("Aspirate", args.aspirate), ("Dispense", args.dispense)):
        seen = [c for a, c in run.pipetting() if a == action]
        if len(wanted) > len(seen):
            problems.append(f"expected {len(wanted)} {action.lower()}(s), saw {len(seen)}")
        for i, spec in enumerate(wanted):
            if i >= len(seen):
                break
            expected = _spec(spec)
            if seen[i] != expected:
                problems.append(
                    f"{action.lower()} {i}: expected {expected}, saw {seen[i]}"
                )

    print(f"run of {run.method!r}: {len(run.started_steps)} step start(s), "
          f"summary {run.completed_methods}/{run.total_methods}")
    for line in problems:
        print("  FAIL", line)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())


#: ``03/20/2026 12:27:33.2`` -- tenths, which ``%f`` accepts.
_STAMP = re.compile(r"^(\d\d/\d\d/\d{4} \d\d:\d\d:\d\d\.\d+)\s")


def at(line: str):
    """The time a log line was written, or None if it carries no stamp.

    Continuation lines of a multi-line message have no stamp, which is
    why this returns None rather than raising: a caller walking the lines
    should skip them, not stop.
    """
    from datetime import datetime
    hit = _STAMP.match(line)
    if not hit:
        return None
    return datetime.strptime(hit.group(1), "%m/%d/%Y %H:%M:%S.%f")


def timeline(run: "Run", pattern: str) -> list[tuple[object, str]]:
    """``(time, line)`` for every stamped line matching a regex, in order.

    What makes a *temporal* claim checkable -- that one thing happened
    while another was still going -- rather than only an ordering one.
    Two steps can be logged in the right order and still be serialised,
    which is exactly the failure the plate-reading task has to rule out.
    """
    rx = re.compile(pattern)
    out = []
    for line in run.lines:
        when = at(line)
        if when is not None and rx.search(line):
            out.append((when, line.rstrip()))
    return out
