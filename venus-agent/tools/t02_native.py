"""Task 2 again, this time as a method a scientist can open in the editor.

The same transfer as t02_one_channel.py: one channel, 50 uL from PlateRear A1
to PlateFront A1. The point is the form, not the pipetting.
"""
from __future__ import annotations

import sys
from pathlib import Path

import hslnative
import hslgen
import venusrun

LIQUID = "HighVolume_Water_DispenseJet_Empty"
VOLUME = "50"


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T02_Native", hslgen.LAYOUT)
    m.step("Initialize")
    m.step("TipPickUp",
           {"1SequenceObject": "ML_STAR.Tips1000_1", "1SequenceName": "ML_STAR.Tips1000_1",
            "1ChannelPattern": hslnative.CHANNELS},
           {"ML_STAR.Tips1000_1": "SequenceObject"},
           sequences_by_var={"tipPickupSequence": "ML_STAR.Tips1000_1"})
    m.step("Aspirate",
           {"1SequenceObject": "ML_STAR.PlateRear", "1SequenceName": "ML_STAR.PlateRear",
            "1ChannelPattern": hslnative.CHANNELS, "1LiquidName": LIQUID},
           {"ML_STAR.PlateRear": "SequenceObject"}, volume=VOLUME,
           sequences_by_var={"aspirateSequence": "ML_STAR.PlateRear"})
    m.step("Dispense",
           {"1SequenceObject": "ML_STAR.PlateFront", "1SequenceName": "ML_STAR.PlateFront",
            "1ChannelPattern": hslnative.CHANNELS, "1LiquidName": LIQUID},
           {"ML_STAR.PlateFront": "SequenceObject"}, volume=VOLUME,
           sequences_by_var={"dispenseSequence": "ML_STAR.PlateFront"})
    m.step("TipEject",
           {"1SequenceObject": "ML_STAR.Waste", "1SequenceName": "ML_STAR.Waste",
            "1ChannelPattern": hslnative.CHANNELS},
           {"ML_STAR.Waste": "SequenceObject"},
           sequences_by_var={"tipEjectSequence": "ML_STAR.Waste"})
    return m


def write(out_dir: Path) -> Path:
    import shutil
    m = build()
    out_dir.mkdir(parents=True, exist_ok=True)
    hsl = out_dir / f"{m.name}.hsl"
    sys.path.insert(0, str(hslnative.HAM / "PyBridge"))
    from venus_bridge.hsl_sign import sign_bytes
    hsl.write_bytes(sign_bytes(m.hsl().encode("cp1252"), "//"))
    (out_dir / f"{m.name}.stp").write_bytes(m.stp())
    (out_dir / f"{m.name}.med").write_bytes(m.med())
    src = hslnative.HAM / "Methods" / "VenusAgent" / "T01_Native" / "Demo_Movements.sub"
    sub = (src.read_bytes().split(b"// $$author=")[0])
    (out_dir / f"{m.name}.sub").write_bytes(sign_bytes(sub, "//"))
    (out_dir / f"{m.name}.res").write_bytes(sign_bytes(b"", "//"))
    return hsl


if __name__ == "__main__":
    path = write(hslgen.METHOD_DIR / "T02_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        rec = venusrun.run(path, label="T02_Native")
        print(venusrun.summarise(rec))
