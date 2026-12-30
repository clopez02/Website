"""Task 5 as a method the editor can open: a whole plate from a sample count.

No channel-pattern arithmetic. The method cuts each sequence to the sample
count and lets the channel use be "all sequence positions", so the last column
uses only the channels it has wells for, and VENUS works that out itself. The
loop runs samples/8 times, which a for loop rounds up, so 20 samples is three
passes of 8, 8 and 4.

`samples` is a global, so the runner sets it before the start and one method
file serves any count.
"""
from __future__ import annotations

import sys

import hslgen
import hslnative
import venusrun

LIQUID = "HighVolume_Water_DispenseJet_Empty"
VOLUME = "50"
ALL_POSITIONS = {"3Optimizing channel use": "1"}


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T05_Native", hslgen.LAYOUT)
    m.decls.append("variable samples;")
    with m.if_then("samples <= 0"):
        m.variable("samples", "96")
    m.variable("intColumn")
    m.variable("columns", "(samples + 7) / 8")  # HSL divides integers, so this rounds up
    for seq in ("PlateRear", "PlateFront", "Tips1000_1"):
        m.set_count(seq, "samples")
    m.step("Initialize")
    with m.loop("intColumn", "columns"):
        m.set_position("Waste", "1")
        m.step("TipPickUp",
               {"1SequenceObject": "ML_STAR.Tips1000_1", "1SequenceName": "ML_STAR.Tips1000_1",
                **ALL_POSITIONS},
               {"ML_STAR.Tips1000_1": "SequenceObject"},
               sequences_by_var={"tipPickupSequence": "ML_STAR.Tips1000_1"})
        m.step("Aspirate",
               {"1SequenceObject": "ML_STAR.PlateRear", "1SequenceName": "ML_STAR.PlateRear",
                "1LiquidName": LIQUID, **ALL_POSITIONS},
               {"ML_STAR.PlateRear": "SequenceObject"}, volume=VOLUME,
               sequences_by_var={"aspirateSequence": "ML_STAR.PlateRear"})
        m.step("Dispense",
               {"1SequenceObject": "ML_STAR.PlateFront", "1SequenceName": "ML_STAR.PlateFront",
                "1LiquidName": LIQUID, **ALL_POSITIONS},
               {"ML_STAR.PlateFront": "SequenceObject"}, volume=VOLUME,
               sequences_by_var={"dispenseSequence": "ML_STAR.PlateFront"})
        m.step("TipEject",
               {"1SequenceObject": "ML_STAR.Waste", "1SequenceName": "ML_STAR.Waste",
                **ALL_POSITIONS},
               {"ML_STAR.Waste": "SequenceObject"},
               sequences_by_var={"tipEjectSequence": "ML_STAR.Waste"})
    return m


if __name__ == "__main__":
    path = build().write(hslgen.METHOD_DIR / "T05_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        for samples in (8, 20, 96):
            rec = venusrun.run(path, inputs={"samples": samples}, label=f"T05_Native_s{samples}")
            passes = [t for t in rec["trace"] if t["status"] == "complete" and "Aspirate" in t["step"]]
            wells = sum(d.count("uL") for d in (t["details"] for t in passes))
            print(f"{samples:3d} samples: {rec['state']}, {len(passes)} passes, {wells} wells")
