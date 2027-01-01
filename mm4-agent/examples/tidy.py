"""Put the head back to an initialised state after a run was stopped.

A run stopped mid-method leaves the instrument however it was: tips on
the head, a station open, a plate off its slot. MM4 remembers, so the
*next* run fails at its first `Load Tips` with

    Command 'Load Tips(VVP96)' can not have an existing tip type

which says nothing about the run that actually caused it.

Cyrus's standing rule is that every method ends with the instrument
initialised. A method that is stopped on purpose -- which the runner
now does when it catches a stale tab -- has no end, so the tidy has to
be a method of its own.

This ejects whatever the head is holding and turns the vacuum off. It
is safe to run when there is nothing to tidy: the eject is behind a
check on the tip type, and switching an output off that is already off
is not an error.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import commands as C          # noqa: E402
from met import Method        # noqa: E402

METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")
TEMPLATE = "NGS Multiple Column Types_GN.met"
#: Where stray tips go. The buffer boxes, not waste: these are the tips
#: the protocol reuses, and a tidy should not throw away a box's worth
#: of them on the strength of a guess about what was held.
TIPS = "TipsBuff_01"
NAME = "AGENT Tidy.met"


def build(template: Method) -> Method:
    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    m.steps = [
        C.comment("AGENT tidy: put the head and the vacuum back"),
        C.assign(TIPS, "Tidy_Tips"),
        C.eject_tips("Tidy_Tips"),
        C.set_output(name=C.VACUUM_PUMP, active=False),
        C.comment("AGENT tidy done: no tips, pump off"),
    ]
    for s in m.steps:
        s.ensure_vid()
    return m


if __name__ == "__main__":
    method = build(Method.read(str(METHODS / TEMPLATE)))
    method.write(str(METHODS / NAME))
    print(NAME, len(method.steps), "steps")
