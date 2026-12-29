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

_STARTED = re.compile(r"Process '(?P<method>[^']+)' MethodStarted")
_COMPLETED = re.compile(r"Process '(?P<method>[^']+)' MethodCompleted(?P<tail>.*)")
_STEP = re.compile(
    r"Process '(?P<method>[^']+)'\[(?P<index>\d+)\] '(?P<command>[^']+)' "
    r"(?P<event>CommandStarted|CommandCompleted|CommandFailed)(?P<tail>.*)"
)
_SUMMARY = re.compile(r"(?P<done>\d+) of (?P<total>\d+) method\(s\) completed successfully")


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
            current.failure = done.group("tail").strip(" ,")
            continue

        summary = _SUMMARY.search(line)
        if summary:
            current.completed_methods = int(summary.group("done"))
            current.total_methods = int(summary.group("total"))
            current = None

    return runs


def last_run(output_dir: str = DEFAULT_OUTPUT, method: str | None = None) -> Run:
    """The most recent run, optionally of one named method."""
    runs = parse(open(newest_log(output_dir), encoding="utf-8", errors="replace").read())
    if method:
        runs = [r for r in runs if r.method == method]
    if not runs:
        raise LookupError(f"no run of {method!r} in the newest log" if method else "no runs")
    return runs[-1]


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
    for text in args.comment:
        if text not in run.comments():
            problems.append(f"no Comment step wrote {text!r}; it wrote {run.comments()}")
    if args.steps is not None and len(run.started_steps) != args.steps:
        problems.append(f"expected {args.steps} step starts, saw {len(run.started_steps)}")

    print(f"run of {run.method!r}: {len(run.started_steps)} step start(s), "
          f"summary {run.completed_methods}/{run.total_methods}")
    for line in problems:
        print("  FAIL", line)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
