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

Three parts, in this order: positive offsets on an aspirate, a
positive offset on a DISPENSE (which the two-load fallback needs),
and last the negative row offsets. Last because MM4 stops at the
first error, and putting the uncertain case in front of the certain
ones throws away the certain answers.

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
SOURCE, DEST, TIPS = "Buffer_01", "Elution_01", "TipsBuff_01"

ROWS = "ABCDEFGH"


def rc(well: str) -> tuple[int, int]:
    return ROWS.index(well[0]), int(well[1:]) - 1


def offsets(channel: str, well: str) -> tuple[int, int]:
    """(columnOffset, rowOffset) putting ``channel`` over ``well``."""
    cr, cc = rc(channel)
    wr, wc = rc(well)
    return wc - cc, wr - cr


#: Part 1: one channel walked around the plate. Every offset positive.
POSITIVE = [("A01", w) for w in
            ("A01", "A07", "B05", "C06", "H02", "H04")]

#: Part 2: a POSITIVE row offset on a DISPENSE, which is what the
#: two-load fallback needs and what part 3 does not cover. Channels
#: A/B/C dispensing at row offset +1 land on B1/C1/D1.
DISPENSE_CASES = [("A01", "B01"), ("B01", "C01"), ("C01", "D01")]

#: Part 3: the cherry-pick handoff, which needs NEGATIVE row offsets.
#: For six tips to share one dispense into A1..F1 they must sit on
#: channels A01..F01, and then each aspiration's row offset is
#: (source row - destination row). Three of the six are negative:
#: A7 -> B1, B5 -> C1 and C6 -> D1 all pick from a row ABOVE the row
#: their tip dispenses into. If MM4 refuses a negative offset, the
#: shared dispense is impossible and the method needs six of them.
NEGATIVE = [("A01", "A01"), ("B01", "A07"), ("C01", "B05"),
            ("D01", "C06"), ("E01", "H02"), ("F01", "H04")]


def build(template: Method) -> Method:
    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    steps = [
        C.comment("AGENT probe: does rowOffset move the head, "
                  "and does it take a negative?"),
        C.assign(TIPS, "Probe_Tips"),
        C.assign(SOURCE, "Probe_Src"),
        C.load_tips("Probe_Tips"),
    ]
    # Part 1: positive offsets on an aspirate.
    for channel, well in POSITIVE:
        col, row = offsets(channel, well)
        steps.append(C.comment(f"AGENT positive ch={channel} col={col} "
                               f"row={row} expect over {well}"))
        steps.append(C.assign(vi_string({channel: 10.0}), "Probe_VI"))
        steps.append(C.aspirate("Probe_Src", vi_variable="Probe_VI",
                                column_offset=col, row_offset=row))

    # Part 2: a positive offset on a DISPENSE. Put the liquid back.
    steps.append(C.assign(DEST, "Probe_Dst"))
    for channel, well in DISPENSE_CASES:
        col, row = offsets(channel, well)
        steps.append(C.comment(f"AGENT dispense ch={channel} col={col} "
                               f"row={row} expect over {well}"))
        steps.append(C.assign(vi_string({channel: 10.0}), "Probe_VI"))
        steps.append(C.dispense("Probe_Dst", vi_variable="Probe_VI",
                                column_offset=col, row_offset=row))

    # Part 3 LAST, because it is the one that may fail: MM4 stops at the
    # first error, so an uncertain case in front of a certain one throws
    # away the certain answer.
    for channel, well in NEGATIVE:
        col, row = offsets(channel, well)
        steps.append(C.comment(f"AGENT negative ch={channel} col={col} "
                               f"row={row} expect over {well}"))
        steps.append(C.assign(vi_string({channel: 10.0}), "Probe_VI"))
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
    for label, cases in (("asp +", POSITIVE), ("disp +", DISPENSE_CASES),
                         ("asp -", NEGATIVE)):
        for channel, well in cases:
            col, row = offsets(channel, well)
            flag = "  <-- negative" if row < 0 or col < 0 else ""
            print(f"   {label:<7} ch {channel} -> {well}"
                  f"  col={col:>2} row={row:>2}{flag}")
