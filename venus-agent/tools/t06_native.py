"""Task 6 as a method the editor can open: the run's numbers come from a menu.

A Custom Dialog step asks for the number of plates, the samples on each and
the volume, before anything moves. Each box is tied to a method variable, so
the rest of the method is written once and the operator decides what it does.
The dialog closes itself after a few seconds, which is what lets the run go
through unattended here; on the bench the operator presses OK.
"""
from __future__ import annotations

import sys

import hslgen
import hslnative
import venusrun

LIQUID = "HighVolume_Water_DispenseJet_Empty"
ALL_POSITIONS = {"3Optimizing channel use": "1"}
TIMEOUT = "5"


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T06_Native", hslgen.LAYOUT)
    m.custom_dialog("Run setup", [
        ("plates", "Number of plates", "1", "0"),
        ("samples", "Samples per plate", "96", "0"),
        ("volume", "Volume per sample (uL)", "50", "1"),
    ], timeout=TIMEOUT)
    # Until the boxes are tied to the variables, and for an operator who leaves
    # one empty, every number has a value the method can run with.
    with m.if_then("plates <= 0"):
        m.variable("plates", "1")
    with m.if_then("samples <= 0"):
        m.variable("samples", "96")
    with m.if_then("volume <= 0"):
        m.variable("volume", "50")
    m.variable("intPlate")
    m.variable("intColumn")
    m.variable("columns", "(samples + 7) / 8")
    m.step("Initialize")
    with m.loop("intPlate", "plates"):
        for seq in ("PlateRear", "PlateFront"):
            m.set_position(seq, "1")
            m.set_count(seq, "samples")
        with m.loop("intColumn", "columns"):
            m.set_position("Waste", "1")
            m.step("TipPickUp",
                   {"1SequenceObject": "ML_STAR.Tips1000_1",
                    "1SequenceName": "ML_STAR.Tips1000_1", **ALL_POSITIONS},
                   {"ML_STAR.Tips1000_1": "SequenceObject"},
                   sequences_by_var={"tipPickupSequence": "ML_STAR.Tips1000_1"})
            m.step("Aspirate",
                   {"1SequenceObject": "ML_STAR.PlateRear",
                    "1SequenceName": "ML_STAR.PlateRear",
                    "1LiquidName": LIQUID, **ALL_POSITIONS},
                   {"ML_STAR.PlateRear": "SequenceObject"}, volume="volume",
                   sequences_by_var={"aspirateSequence": "ML_STAR.PlateRear"})
            m.step("Dispense",
                   {"1SequenceObject": "ML_STAR.PlateFront",
                    "1SequenceName": "ML_STAR.PlateFront",
                    "1LiquidName": LIQUID, **ALL_POSITIONS},
                   {"ML_STAR.PlateFront": "SequenceObject"}, volume="volume",
                   sequences_by_var={"dispenseSequence": "ML_STAR.PlateFront"})
            m.step("TipEject",
                   {"1SequenceObject": "ML_STAR.Waste", "1SequenceName": "ML_STAR.Waste",
                    **ALL_POSITIONS},
                   {"ML_STAR.Waste": "SequenceObject"},
                   sequences_by_var={"tipEjectSequence": "ML_STAR.Waste"})
    return m


if __name__ == "__main__":
    path = build().write(hslgen.METHOD_DIR / "T06_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        rec = venusrun.run(path, label="T06_Native")
        asp = [t for t in rec["trace"] if t["status"] == "complete" and "Aspirate" in t["step"]]
        print(rec["state"], len(asp), "aspirates")
        if asp:
            print(asp[0]["details"][:100])
