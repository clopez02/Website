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
  because fire-and-forget is sometimes deliberate. It is not always: Cyrus
  confirmed on 2026-12-30 that the NGS methods here **really did have
  awaiting errors**. A note means look, not ignore.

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

#: Cyrus's rewritten convention, 2026-12-30. Every vacuum submethod sets its
#: status to ``active`` on entry and back to ``idle`` on completion, and the
#: driver waits for a slot's status to be ``idle`` before it processes that
#: slot again. The point is that a slot waits only for **itself**: the other
#: slots can be aspirated and dispensed meanwhile, and work is held up only
#: when the slot that is next to be processed is still vacuuming.
ACTIVE = "active"
IDLE = "idle"

#: The profiles are named uniformly so the driver can build the name rather
#: than branch on it: ``Standard_Vac0`` .. ``Standard_Vac4``,
#: ``pulse1min_Vac0`` .. ``pulse1min_Vac4``.
VACUUM_PROFILE_FAMILIES = ("Standard_Vac", "pulse1min_Vac")


def vacuum_profile(family: str, slot: int) -> str:
    """``Standard_Vac2`` and the like, built rather than looked up.

    Uniform names are what let one driver loop over four slots. Slots are
    numbered from 0.
    """
    if family not in VACUUM_PROFILE_FAMILIES:
        raise ValueError(f"unknown vacuum profile family {family!r}")
    if not 0 <= slot <= 4:
        raise ValueError(f"slot {slot} is outside 0-4")
    return f"{family}{slot}"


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

    I first softened this to a note on the reasoning that the eight methods
    tripping it were Cyrus's production methods and therefore right.
    **That reasoning was wrong**, and he said so on 2026-12-30: the NGS
    methods really did have awaiting errors. He has since rewritten them
    around a uniform status convention (see :data:`ACTIVE` and
    :data:`IDLE`).

    It stays a note rather than a problem because fire-and-forget is
    *sometimes* deliberate -- ``Background Autofill`` is meant to keep
    running -- and the method alone cannot tell which. A note means look,
    not ignore. The standing instruction from the start of this work
    applies: **do not treat the existing methods as correct**.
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
