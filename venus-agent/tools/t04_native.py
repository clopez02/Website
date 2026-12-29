"""Task 4 as a method the editor can open: twelve columns written once, in a loop.

The body is one tip pickup, one aspirate, one dispense and one tip eject; the
loop runs it twelve times, and automatic sequence counting walks the plates a
column at a time. The waste holds sixteen positions, so the loop puts it back
to the first one each pass. The editor draws the body indented under its own
End Loop, which is the whole point: a scientist reads four steps, not
forty-eight.
"""
from __future__ import annotations

import sys

import hslgen
import hslnative
import venusrun

LIQUID = "HighVolume_Water_DispenseJet_Empty"
VOLUME = "50"
COLUMNS = "12"
ALL8 = "11111111"


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T04_Native", hslgen.LAYOUT)
    m.step("Initialize")
    m.variable("intColumn")
    with m.loop("intColumn", COLUMNS):
        m.set_position("Waste", "1")
        m.step("TipPickUp",
               {"1SequenceObject": "ML_STAR.Tips1000_1", "1SequenceName": "ML_STAR.Tips1000_1",
                "1ChannelPattern": ALL8},
               {"ML_STAR.Tips1000_1": "SequenceObject"},
               sequences_by_var={"tipPickupSequence": "ML_STAR.Tips1000_1"})
        m.step("Aspirate",
               {"1SequenceObject": "ML_STAR.PlateRear", "1SequenceName": "ML_STAR.PlateRear",
                "1ChannelPattern": ALL8, "1LiquidName": LIQUID},
               {"ML_STAR.PlateRear": "SequenceObject"}, volume=VOLUME,
               sequences_by_var={"aspirateSequence": "ML_STAR.PlateRear"})
        m.step("Dispense",
               {"1SequenceObject": "ML_STAR.PlateFront", "1SequenceName": "ML_STAR.PlateFront",
                "1ChannelPattern": ALL8, "1LiquidName": LIQUID},
               {"ML_STAR.PlateFront": "SequenceObject"}, volume=VOLUME,
               sequences_by_var={"dispenseSequence": "ML_STAR.PlateFront"})
        m.step("TipEject",
               {"1SequenceObject": "ML_STAR.Waste", "1SequenceName": "ML_STAR.Waste",
                "1ChannelPattern": ALL8},
               {"ML_STAR.Waste": "SequenceObject"},
               sequences_by_var={"tipEjectSequence": "ML_STAR.Waste"})
    return m


if __name__ == "__main__":
    path = build().write(hslgen.METHOD_DIR / "T04_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        print(venusrun.summarise(venusrun.run(path, label="T04_Native")))
