"""Does MM4's Aspirate honour a ROW offset as well as a column one?

Everything about pooling turns on this. A 96-channel head puts channel
(i, j) over well (i, j); a destination that is ONE well can be reached
by exactly one channel. Pooling six wells from four different rows
into that one well is only possible if the head can be offset in the
row direction too, so that a single channel can visit each source in
turn and come back to the same destination.

Lesson 05 found `columnOffset` by binding a variable in the Aspirate
dialog and diffing the saved file, and noted the dialog's top line is
**Plate | Column | Row**. The Row half was never tested. The log
prints `column/row offset (c, r)` and the robot's X/Y coordinates for
every transfer, so the probe can check both what MM4 was told and
where the head actually went.

Wells are 9 mm apart, so a row offset of 7 should move Y by 63 mm.

    python examples/probe_offset.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import commands as C          # noqa: E402
from met import Method        # noqa: E402
from vistring import vi_string  # noqa: E402

METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")
TEMPLATE = "NGS Multiple Column Types_GN.met"
NAME = "AGENT Probe Offset.met"
SOURCE, TIPS = "Buffer_01", "TipsBuff_01"

#: (column offset, row offset, what it should reach from channel A01)
CASES = [(0, 0, "A01"), (6, 0, "A07"), (4, 1, "B05"),
         (5, 2, "C06"), (1, 7, "H02"), (3, 7, "H04")]


def build(template: Method) -> Method:
    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    # One channel only. A01 is the single channel that can reach a
    # destination well A01 with no offset at all, so it is the one that
    # every pick has to be made with.
    one = vi_string({"A01": 10.0})
    steps = [
        C.comment("AGENT probe: does rowOffset move the head?"),
        C.assign(TIPS, "Probe_Tips"),
        C.assign(SOURCE, "Probe_Src"),
        C.assign(one, "Probe_VI"),
        C.load_tips("Probe_Tips"),
    ]
    for col, row, well in CASES:
        steps.append(C.comment(f"AGENT offset col={col} row={row} "
                               f"expect channel A01 over {well}"))
        steps.append(C.aspirate("Probe_Src", vi_variable="Probe_VI",
                                column_offset=col, row_offset=row))
    steps.append(C.eject_tips("Probe_Tips"))
    steps.append(C.comment("AGENT probe done"))
    m.steps = steps
    for s in m.steps:
        s.ensure_vid()
    return m


if __name__ == "__main__":
    method = build(Method.read(str(METHODS / TEMPLATE)))
    method.write(str(METHODS / NAME))
    print(NAME, len(method.steps), "steps")
    for col, row, well in CASES:
        print(f"   col={col} row={row} -> {well}")
