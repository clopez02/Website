"""Leaving the instrument as you found it.

Cyrus's rule, 2026-12-29, for every agent on every platform:

> always return the instrument to an initialized state -- no plate adapters
> mounted, no tips mounted, if using devices await completion and return
> labware to deck/storage/waste

A method that ends mid-state is not a method that failed. It runs, it
reports success, and it leaves the next run to discover the mess -- which on
this platform is exactly what happened with tips: the simulated head keeps
them between runs, so the *following* method dies with "can not have an
existing tip type" and looks like the broken one.

What this module can check, from the method alone:

- the gripper is empty at the end (``Get Plate`` matched by ``Put Plate``);
- a plate created at run time is removed again;
- whether a concurrently launched submethod is ever awaited -- as a **note**,
  not a verdict, because fire-and-forget is a real pattern here and this
  workspace uses it on purpose.

Tips are checked in :mod:`tipfix`. **Plate adapters are not checked**: no
command in the LO5042 workspace mounts one, so there is nothing here to go
on, and a check invented without evidence would be worse than none.
"""

from __future__ import annotations

from met import Method

GET_PLATE = "Get Plate(Gripper)"
PUT_PLATE = "Put Plate(Gripper)"
NEW_PLATE = "New Plate(Gripper)"
DELETE_PLATE = "Delete Plate(Gripper)"
WAIT_FOR_VARIABLE = "Wait For Variable"
RUN_SUB = "Run Sub"

#: What ``Wait For Variable`` waits for a finished submethod to say.
FINISHED = "Finished"


def gripper_left_holding(method: Method) -> int:
    """How many plates the gripper is still holding at the end.

    Negative would mean more puts than gets, which is its own mistake.
    """
    got = sum(1 for s in method.steps if s.command_name == GET_PLATE)
    put = sum(1 for s in method.steps if s.command_name == PUT_PLATE)
    return got - put


def runtime_plates_left(method: Method) -> int:
    """Plates added to the worktable at run time and never removed.

    ``AGENT Probe Worktable`` showed this works and left nothing behind on
    purpose; a method that forgets changes the worktable for everything
    after it.
    """
    made = sum(1 for s in method.steps if s.command_name == NEW_PLATE)
    gone = sum(1 for s in method.steps if s.command_name == DELETE_PLATE)
    return made - gone


def concurrent_subs(method: Method) -> list[tuple[int, str, str]]:
    """``(step index, filename, status variable)`` for each sub not waited on.

    A ``Run Sub`` with ``WaitForExecution`` False runs alongside the parent.
    The workspace's own way of awaiting it is a ``StatusVariable`` plus a
    later ``Wait For Variable`` matching ``Finished``.
    """
    out = []
    for i, step in enumerate(method.steps):
        if step.command_name != RUN_SUB:
            continue
        if (step.param("WaitForExecution", "True") or "True").lower() != "false":
            continue
        out.append((i, step.param("Filename", "") or "",
                    step.param("StatusVariable", "") or ""))
    return out


def awaited_variables(method: Method, after: int = -1) -> set[str]:
    """Variables a ``Wait For Variable`` step waits on, after step ``after``."""
    names = set()
    for i, step in enumerate(method.steps):
        if i <= after:
            continue
        if step.command_name.startswith(WAIT_FOR_VARIABLE):
            name = step.param("_variableName", "") or ""
            if name:
                names.add(name)
    return names


def concurrency_notes(method: Method) -> list[str]:
    """Concurrent submethods nothing waits for. **Notes, not problems.**

    Every one of the eight methods in this workspace that launches work
    concurrently trips this, and they are not broken: ``Background
    Autofill`` is meant to keep running, and a vacuum charge is started and
    left to get on with it. The note is worth printing because the same
    shape is also what an unfinished method looks like -- but calling it a
    failure would be calling Cyrus's production methods failures, which it
    is not.
    """
    notes = []
    for index, filename, status in concurrent_subs(method):
        shown = filename or "a submethod"
        if not status:
            notes.append(
                f"note: step {index + 1} runs {shown} concurrently with no "
                f"StatusVariable, so nothing can wait for it -- deliberate "
                f"for background work, a gap otherwise")
        elif status not in awaited_variables(method, after=index):
            notes.append(
                f"note: step {index + 1} runs {shown} concurrently and sets "
                f"{status!r}, but nothing afterwards waits for it to be "
                f"{FINISHED!r}")
    return notes


def check_end_state(method: Method) -> list[str]:
    """Ways this method leaves the instrument other than it found it.

    Only the unambiguous ones. Every method in the LO5042 workspace passes
    both, which is the evidence that they are the right things to insist on.
    """
    problems = []

    holding = gripper_left_holding(method)
    if holding > 0:
        problems.append(
            f"the gripper still holds {holding} plate(s) at the end: "
            f"{holding} more {GET_PLATE!r} than {PUT_PLATE!r}")
    elif holding < 0:
        problems.append(
            f"{-holding} more {PUT_PLATE!r} than {GET_PLATE!r}, so the "
            f"method puts down a plate it never picked up")

    left = runtime_plates_left(method)
    if left > 0:
        problems.append(
            f"{left} plate(s) added to the worktable at run time and never "
            f"removed, which changes the worktable for every run after this")

    return problems
