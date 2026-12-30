"""Task 3 as a method the editor can open: one column, eight channels, eight volumes.

The same work as t03_one_column.py. Column 1 moves 20 to 90 uL from PlateRear
into PlateFront, column 2 moves the same volumes the other way round with a
second set of tips, so sixteen tip positions are used. Each channel row of the
aspirate and the dispense carries its own volume, which is what a scientist
would type into the step's table.
"""
from __future__ import annotations

import sys
from pathlib import Path

import hslgen
import hslnative
import venusrun

LIQUID = "HighVolume_Water_DispenseJet_Empty"
VOLUMES = ["20", "30", "40", "50", "60", "70", "80", "90"]
ALL8 = "11111111"


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T03_Native", hslgen.LAYOUT)
    m.step("Initialize")
    for volumes in (VOLUMES, list(reversed(VOLUMES))):
        m.step("TipPickUp",
               {"1SequenceObject": "ML_STAR.Tips1000_1", "1SequenceName": "ML_STAR.Tips1000_1",
                "1ChannelPattern": ALL8},
               {"ML_STAR.Tips1000_1": "SequenceObject"},
               sequences_by_var={"tipPickupSequence": "ML_STAR.Tips1000_1"})
        m.step("Aspirate",
               {"1SequenceObject": "ML_STAR.PlateRear", "1SequenceName": "ML_STAR.PlateRear",
                "1ChannelPattern": ALL8, "1LiquidName": LIQUID},
               {"ML_STAR.PlateRear": "SequenceObject"}, volumes=volumes,
               sequences_by_var={"aspirateSequence": "ML_STAR.PlateRear"})
        m.step("Dispense",
               {"1SequenceObject": "ML_STAR.PlateFront", "1SequenceName": "ML_STAR.PlateFront",
                "1ChannelPattern": ALL8, "1LiquidName": LIQUID},
               {"ML_STAR.PlateFront": "SequenceObject"}, volumes=volumes,
               sequences_by_var={"dispenseSequence": "ML_STAR.PlateFront"})
        m.step("TipEject",
               {"1SequenceObject": "ML_STAR.Waste", "1SequenceName": "ML_STAR.Waste",
                "1ChannelPattern": ALL8},
               {"ML_STAR.Waste": "SequenceObject"},
               sequences_by_var={"tipEjectSequence": "ML_STAR.Waste"})
    return m


if __name__ == "__main__":
    path = build().write(hslgen.METHOD_DIR / "T03_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        print(venusrun.summarise(venusrun.run(path, label="T03_Native")))
