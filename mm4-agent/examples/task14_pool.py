"""Task 14: pool six wells into one.

200 uL from A1 and A7, 300 uL from B5 and C6, 100 uL from H2 and H4 of
a 96-well 2.2 mL deep-well plate, combined into ONE well of a second
deep-well plate. 1200 uL in total.

The whole shape of this method follows from one fact about the head.

**A 96-channel head puts channel (i, j) over well (i, j).** One
destination well can therefore be reached by exactly one channel. The
offsets move the head against the plate -- channel (i, j) addresses
well (i + rowOffset, j + columnOffset) -- so a single channel can be
walked to any source, but it always comes back to the same destination.
Six picks into one well is six serial aspirate/dispense pairs by
channel A01. There is no parallel version of this pool.

Channels only cooperate when they can all reach the destination, which
happens for a trough (one vessel under the whole head) or for several
pools at once (one per row, say). Not here: the picks span rows A, B,
C and H, and only A01 can reach destination A01.

    python examples/task14_pool.py
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import commands as C            # noqa: E402
import protocol as P            # noqa: E402
from met import Method          # noqa: E402
from vistring import vi_string  # noqa: E402

METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")
#: Both codes are "VI" in this workspace -- vistring.DISPENSE exists so
#: the intent is readable, not because the string differs.
C_DISPENSE = __import__("vistring").DISPENSE
TEMPLATE = "NGS Multiple Column Types_GN.met"
NAME = "AGENT Task14 Pool.met"

SOURCE_PLATE, DEST_PLATE, TIP_BOX = "Buffer_01", "Elution_01", "TipsBuff_01"
#: Source well -> microlitres, in the order they are picked.
PICKS: list[tuple[str, float]] = [
    ("A01", 200.0), ("A07", 200.0), ("B05", 300.0),
    ("C06", 300.0), ("H02", 100.0), ("H04", 100.0),
]
#: Where the pool lands. A01 because channel A01 reaches it unoffset.
POOL_WELL = "A01"
MIX_CYCLES = 3


def offsets(well: str) -> tuple[int, int]:
    """(columnOffset, rowOffset) that puts channel A01 over ``well``."""
    return int(well[1:]) - 1, "ABCDEFGH".index(well[0])


def build(template: Method) -> tuple[Method, str]:
    picks = dict(PICKS)
    problems = P.check_pool(picks)
    if problems:
        raise SystemExit("refusing to build:\n  " + "\n  ".join(problems))

    volumes = [v for _, v in PICKS]
    heights = P.dispense_heights(volumes)
    total = round(sum(volumes), 1)
    # Mix below the pool volume, as asked: half of it, which keeps the
    # tip inside the liquid through the whole stroke.
    mix = round(total / 2, 1)

    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    steps = [
        C.comment("AGENT Task14 pool (build STAMP)"),
        C.comment(f"AGENT pool {len(PICKS)} picks = {total} uL into "
                  f"{DEST_PLATE} {POOL_WELL}; well holds "
                  f"{P.well_capacity()} uL"),
        C.assign(SOURCE_PLATE, "Pool_Src"),
        C.assign(DEST_PLATE, "Pool_Dst"),
        C.assign(TIP_BOX, "Pool_Tips"),
    ]

    pool_col, pool_row = offsets(POOL_WELL)
    for i, ((well, volume), height) in enumerate(zip(PICKS, heights)):
        col, row = offsets(well)
        passes = P.split_volume(volume)          # one pass each here
        steps.append(C.comment(
            f"AGENT pick {i + 1} {well} {volume} uL in {len(passes)} pass(es),"
            f" dispense at {height} mm"))
        # A new tip for every source well: its own box position, so the
        # method does not depend on MM4 advancing the box for us.
        steps.append(C.load_tips("Pool_Tips", column_offset=i))
        for volume_pass in passes:
            steps.append(C.assign(vi_string({"A01": volume_pass}),
                                  "Pool_AspVI"))
            steps.append(C.assign(vi_string({"A01": volume_pass},
                                            code=C_DISPENSE), "Pool_DispVI"))
            steps.append(C.aspirate("Pool_Src", vi_variable="Pool_AspVI",
                                    column_offset=col, row_offset=row))
            # Above the pool, never in it -- the height was worked out
            # from what is already in the well.
            steps.append(C.dispense("Pool_Dst", vi_variable="Pool_DispVI",
                                    height=height,
                                    column_offset=pool_col,
                                    row_offset=pool_row))
        if i < len(PICKS) - 1:
            steps.append(C.eject_tips("Pool_Tips", column_offset=i))

    # Mix with the last pick's tip, before ejecting it. The mix DOES go
    # into the liquid -- that is the point of it -- so it is the one
    # place the clearance rule is deliberately not applied.
    steps.append(C.comment(
        f"AGENT mix the pool {MIX_CYCLES} x {mix} uL (pool is {total} uL)"))
    for _ in range(MIX_CYCLES):
        steps.append(C.assign(vi_string({"A01": mix}), "Pool_MixAsp"))
        steps.append(C.assign(vi_string({"A01": mix}, code=C_DISPENSE),
                              "Pool_MixDisp"))
        steps.append(C.aspirate("Pool_Dst", vi_variable="Pool_MixAsp",
                                height=2, column_offset=pool_col,
                                row_offset=pool_row))
        steps.append(C.dispense("Pool_Dst", vi_variable="Pool_MixDisp",
                                height=2, column_offset=pool_col,
                                row_offset=pool_row))
    steps.append(C.eject_tips("Pool_Tips", column_offset=len(PICKS) - 1))
    steps.append(C.comment("AGENT pool done: no tips, pool mixed"))

    m.steps = steps
    for s in m.steps:
        s.ensure_vid()
    stamp = hashlib.sha1(
        "|".join(f"{s.command_name}:{sorted(s.parameters)}"
                 for s in m.steps).encode()).hexdigest()[:8]
    kind = m.steps[0].parameters["Comment"][0]
    m.steps[0].parameters["Comment"] = (
        kind, f"AGENT Task14 pool build {stamp}")
    return m, stamp


if __name__ == "__main__":
    method, stamp = build(Method.read(str(METHODS / TEMPLATE)))
    method.write(str(METHODS / NAME))
    (METHODS / NAME).with_suffix(".stamp").write_text(stamp, encoding="utf-8")
    total = round(sum(v for _, v in PICKS), 1)
    print(f"{NAME} {len(method.steps)} steps build {stamp}")
    print(f"   {len(PICKS)} picks, {total} uL into {DEST_PLATE} {POOL_WELL}")
    print(f"   well capacity {P.well_capacity()} uL, pool stands "
          f"{P.pool_height(total)} mm in {P.WELL_DEPTH} mm")
    for (well, volume), h in zip(PICKS, P.dispense_heights(
            [v for _, v in PICKS])):
        col, row = offsets(well)
        print(f"   {well}  {volume:>5} uL  offset (col {col}, row {row})"
              f"  dispense {h} mm")
